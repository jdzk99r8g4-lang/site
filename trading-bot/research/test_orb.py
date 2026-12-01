"""
Tests de validation du moteur intraday (tborb).

LE TEST QUI COMPTE : sur un marche sans avantage (martingale), l'esperance par
trade doit valoir EXACTEMENT moins le spread, et le taux de reussite doit
valoir (T - spread) / (2T). Ces deux valeurs sortent du probleme de la ruine
sans derive ; aucun reglage ne les change. Si le moteur affiche mieux, il est
faux - et c'est ce genre de faux avantage qui a deja ete trouve et corrige
deux fois dans ce projet (voir docs/FINDINGS.md).

Lancer :  python3 test_orb.py
"""

from __future__ import annotations

import sys
import traceback
from typing import List

import numpy as np
import pandas as pd

import tborb as tb

RESULTS: List[tuple] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(cond), detail))
    print(f"  [{'PASS' if cond else 'ECHEC'}] {name}" + (f"  -- {detail}" if detail else ""))


def minute_bars(n_days: int, seed: int, price: float = 4000.0,
                annual_vol: float = 0.17, spread: float = 0.30,
                substeps: int = 16) -> pd.DataFrame:
    """Bougies M1 d'un prix martingale, sur n_days jours ouvres de 24 h.

    substeps >= 16 : avec trop peu de pas intra-bougie, les high/low
    sous-estiment l'amplitude reelle et des stops sont MANQUES, ce qui fait
    apparaitre un faux avantage (docs/FINDINGS.md section 3).
    """
    rng = np.random.default_rng(seed)
    n = n_days * 24 * 60
    sig_min = annual_vol / np.sqrt(365 * 24 * 60)
    s = sig_min / np.sqrt(substeps)
    inc = rng.normal(-0.5 * s * s, s, size=n * substeps)   # martingale en prix
    path = price * np.exp(np.cumsum(inc))
    g = path.reshape(n, substeps)
    o = np.concatenate([[price], g[:-1, -1]])
    c = g[:, -1]
    idx = pd.date_range("2025-01-06", periods=n, freq="1min")  # un lundi
    return pd.DataFrame({
        "open": o,
        "high": np.maximum(g.max(1), np.maximum(o, c)),
        "low": np.minimum(g.min(1), np.minimum(o, c)),
        "close": c,
        "spread": np.full(n, spread),
    }, index=idx)


# Beaucoup de sessions pour accumuler des trades vite : le test porte sur
# l'arithmetique des barrieres, pas sur l'heure des sessions.
MANY = tuple(f"{h:02d}:00" for h in range(1, 23))


def test_martingale_expectancy() -> None:
    print("\n1. Esperance sur martingale : doit valoir exactement -spread")
    SPREAD, T, LOTS, MPPU = 0.30, 5.0, 0.01, 100.0
    p = tb.OrbParams(session_starts=MANY, range_minutes=15, breakout_window=40,
                     target_price=T, stop_mult=1.0, flat_at="23:30",
                     max_trades_per_day=99, daily_loss_stop=0.0,
                     max_hold_minutes=600)

    pnls, wins, resolved = [], 0, 0
    for sd in range(12):
        df = minute_bars(40, sd, spread=SPREAD)
        bt = tb.OrbBacktest(df, p, money_per_price_unit=MPPU,
                            default_spread=SPREAD).run()
        for t in bt.trades:
            if t.reason not in ("objectif", "stop"):
                continue           # sorties au temps : hors du calcul theorique
            resolved += 1
            pnls.append(t.pnl)
            if t.pnl > 0:
                wins += 1

    pnls = np.array(pnls)
    n = len(pnls)
    se = pnls.std() / np.sqrt(n)
    attendu = -SPREAD * LOTS * MPPU
    p_theo = (T - SPREAD) / (2.0 * T)
    p_obs = wins / n

    print(f"       trades resolus par TP/SL : {n}")
    print(f"       esperance observee : {pnls.mean():+.4f} +/- {se:.4f}  "
          f"attendue : {attendu:+.4f}")
    print(f"       taux de reussite   : {p_obs:.1%}   theorique : {p_theo:.1%}")

    check("assez de trades pour conclure", n >= 400, f"{n} trades")
    check("esperance = -spread (a 3 ecarts-types)",
          abs(pnls.mean() - attendu) < 3 * se,
          f"ecart {abs(pnls.mean()-attendu):.4f} pour 3se={3*se:.4f}")
    se_p = np.sqrt(p_theo * (1 - p_theo) / n)
    check("taux de reussite = (T-spread)/2T (a 3 ecarts-types)",
          abs(p_obs - p_theo) < 3 * se_p,
          f"observe {p_obs:.3f} vs theorique {p_theo:.3f} (3se={3*se_p:.3f})")


def test_pnl_exact() -> None:
    print("\n2. Le PnL d'un TP et d'un SL est exact")
    T, LOTS, MPPU = 5.0, 0.01, 100.0
    p = tb.OrbParams(session_starts=MANY, target_price=T, stop_mult=1.0,
                     flat_at="23:30", max_trades_per_day=99, daily_loss_stop=0.0,
                     max_hold_minutes=600)
    df = minute_bars(30, 99, spread=0.30)
    bt = tb.OrbBacktest(df, p, money_per_price_unit=MPPU, default_spread=0.30).run()

    g = [t for t in bt.trades if t.reason == "objectif"]
    b = [t for t in bt.trades if t.reason == "stop"]
    check("des TP et des SL ont ete touches", len(g) > 5 and len(b) > 5,
          f"{len(g)} TP, {len(b)} SL")
    if g:
        check("un gain vaut exactement T x lots x valeur",
              all(abs(t.pnl - T * LOTS * MPPU) < 1e-9 for t in g),
              f"attendu {T*LOTS*MPPU:.2f}, observe {g[0].pnl:.2f}")
    if b:
        check("une perte vaut exactement -T x lots x valeur",
              all(abs(t.pnl + T * LOTS * MPPU) < 1e-9 for t in b),
              f"attendu {-T*LOTS*MPPU:.2f}, observe {b[0].pnl:.2f}")


def test_no_lookahead() -> None:
    print("\n3. Absence de look-ahead")
    p = tb.OrbParams(session_starts=MANY, target_price=5.0, flat_at="23:30",
                     max_trades_per_day=99, daily_loss_stop=0.0)
    full = minute_bars(40, 5)
    cut = full.iloc[: int(len(full) * 0.6)]
    bound = cut.index[-1]

    a = tb.OrbBacktest(full, p, 100.0, 0.30).run()
    b = tb.OrbBacktest(cut, p, 100.0, 0.30).run()

    fa = [t for t in a.trades if t.exit_time < bound]
    fb = [t for t in b.trades if t.exit_time < bound and t.reason != "fin_de_journee"]
    check("assez de trades a comparer", len(fb) >= 20, f"{len(fb)}")
    check("meme nombre de trades avant la troncature", len(fa) == len(fb),
          f"complet={len(fa)} tronque={len(fb)}")
    if len(fa) == len(fb) and fa:
        check("entrees identiques",
              all(abs(x.entry_price - y.entry_price) < 1e-9 for x, y in zip(fa, fb)))
        check("sorties identiques",
              all(abs(x.exit_price - y.exit_price) < 1e-9 for x, y in zip(fa, fb)))


def test_guards() -> None:
    print("\n4. Garde-fous")
    df = minute_bars(25, 7, spread=0.30)

    # Objectif trop petit face au spread : tout doit etre refuse.
    p_small = tb.OrbParams(session_starts=MANY, target_price=1.0,
                           min_target_spread_mult=6.0, flat_at="23:30",
                           max_trades_per_day=99, daily_loss_stop=0.0)
    bt = tb.OrbBacktest(df, p_small, 100.0, 0.30).run()
    check("objectif de 1.0 avec spread 0.30 (3,3x) : tout refuse",
          len(bt.trades) == 0, f"{len(bt.trades)} trades")
    check("refus journalise",
          bt.rejections.get("objectif_trop_petit_vs_spread", 0) > 0,
          f"{bt.rejections.get('objectif_trop_petit_vs_spread', 0)} refus")

    # Plafond de trades par jour
    p_cap = tb.OrbParams(session_starts=MANY, target_price=5.0,
                         max_trades_per_day=2, flat_at="23:30", daily_loss_stop=0.0)
    bt2 = tb.OrbBacktest(df, p_cap, 100.0, 0.30).run()
    tf = tb.orb_trades_frame(bt2)
    if not tf.empty:
        per_day = tf.groupby(tf["entree"].dt.normalize()).size()
        check("jamais plus de 2 trades par jour", int(per_day.max()) <= 2,
              f"max {int(per_day.max())}")

    # Une seule entree par session
    p_sess = tb.OrbParams(session_starts=("08:00", "13:30"), target_price=5.0,
                          flat_at="21:00", max_trades_per_day=99, daily_loss_stop=0.0)
    bt3 = tb.OrbBacktest(df, p_sess, 100.0, 0.30).run()
    tf3 = tb.orb_trades_frame(bt3)
    if not tf3.empty:
        dup = tf3.groupby([tf3["entree"].dt.normalize(), "session"]).size()
        check("une seule entree par session et par jour", int(dup.max()) <= 1,
              f"max {int(dup.max())}")
        check("au plus 2 trades par jour avec 2 sessions",
              int(tf3.groupby(tf3["entree"].dt.normalize()).size().max()) <= 2)


def test_flat_at_close() -> None:
    print("\n5. Toujours plat le soir")
    p = tb.OrbParams(session_starts=("08:00", "13:30"), target_price=5.0,
                     flat_at="21:00", max_hold_minutes=600,
                     max_trades_per_day=99, daily_loss_stop=0.0)
    df = minute_bars(30, 11, spread=0.30)
    bt = tb.OrbBacktest(df, p, 100.0, 0.30).run()
    tf = tb.orb_trades_frame(bt)
    check("des trades ont ete pris", len(tf) > 10, f"{len(tf)}")
    if not tf.empty:
        flat = 21 * 60
        em = tf["entree"].dt.hour * 60 + tf["entree"].dt.minute
        xm = tf["sortie"].dt.hour * 60 + tf["sortie"].dt.minute
        check("aucune entree apres l'heure de mise a plat", bool((em < flat).all()),
              f"derniere entree a {int(em.max())//60:02d}:{int(em.max())%60:02d}")
        check("aucune sortie apres l'heure de mise a plat", bool((xm <= flat).all()),
              f"derniere sortie a {int(xm.max())//60:02d}:{int(xm.max())%60:02d}")
        check("aucune position tenue d'un jour sur l'autre",
              bool((tf["sortie"].dt.normalize() == tf["entree"].dt.normalize()).all()))


def main() -> int:
    print("=" * 72)
    print("VALIDATION DU MOTEUR INTRADAY - IntradayRange / tborb")
    print("=" * 72)
    for fn in (test_martingale_expectancy, test_pnl_exact, test_no_lookahead,
               test_guards, test_flat_at_close):
        try:
            fn()
        except Exception:
            print(f"\n  EXCEPTION dans {fn.__name__}:")
            traceback.print_exc()
            RESULTS.append((fn.__name__, False, "exception"))

    ok = sum(1 for _, c, _ in RESULTS if c)
    print("\n" + "=" * 72)
    print(f"RESULTAT : {ok}/{len(RESULTS)} verifications passees")
    bad = [(n, d) for n, c, d in RESULTS if not c]
    if bad:
        print("\nEchecs :")
        for n, d in bad:
            print(f"  - {n}  {d}")
    print("=" * 72)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
