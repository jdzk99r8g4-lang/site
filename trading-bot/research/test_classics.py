"""
Validation du moteur des 5 strategies classiques (classics.py).

LE TEST QUI COMPTE : sur une martingale, chacune des 5 strategies doit avoir
une esperance par trade egale a MOINS LE SPREAD. Aucun indicateur ne peut
extraire du rendement d'un prix sans memoire ; si le moteur affiche mieux, il
est faux. Ce projet a deja trouve deux biais de ce type (docs/FINDINGS.md).

Lancer :  python3 test_classics.py
"""

from __future__ import annotations

import sys
import traceback
from typing import List

import numpy as np
import pandas as pd

import classics as cl

RESULTS: List[tuple] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(cond), detail))
    print(f"  [{'PASS' if cond else 'ECHEC'}] {name}" + (f"  -- {detail}" if detail else ""))


def walk(n: int, seed: int, price: float = 4000.0, annual_vol: float = 0.29,
         spread: float = 0.16, bar_min: int = 5, substeps: int = 32) -> pd.DataFrame:
    """Martingale en prix, bougies de bar_min minutes."""
    rng = np.random.default_rng(seed)
    sig = (annual_vol / np.sqrt(365 * 24 * 60 / bar_min)) / np.sqrt(substeps)
    inc = rng.normal(-0.5 * sig * sig, sig, size=n * substeps)
    path = price * np.exp(np.cumsum(inc))
    g = path.reshape(n, substeps)
    o = np.concatenate([[price], g[:-1, -1]])
    c = g[:, -1]
    return pd.DataFrame({
        "open": o,
        "high": np.maximum(g.max(1), np.maximum(o, c)),
        "low": np.minimum(g.min(1), np.minimum(o, c)),
        "close": c,
        "spread": np.full(n, spread),
    }, index=pd.date_range("2025-01-06", periods=n, freq=f"{bar_min}min"))


# ---------------------------------------------------------------------------


def test_trade_extraction() -> None:
    """Verification a la main de l'extraction : entree a i+1, sortie a j+1."""
    print("\n1. Extraction des trades (verifiable a la main)")
    idx = pd.date_range("2025-01-01", periods=8, freq="5min")
    df = pd.DataFrame({
        "open":  [10, 11, 12, 13, 14, 15, 16, 17],
        "high":  [10, 11, 12, 13, 14, 15, 16, 17],
        "low":   [10, 11, 12, 13, 14, 15, 16, 17],
        "close": [10, 11, 12, 13, 14, 15, 16, 17],
        "spread": [0.0] * 8,
    }, index=idx, dtype=float)
    # position voulue decidee a la cloture de chaque bougie
    d = pd.Series([0, 1, 1, 1, -1, -1, 0, 0], index=idx, dtype=float)
    tr = cl.extract_trades(df, d)

    check("2 trades extraits", len(tr) == 2, f"{len(tr)}")
    if len(tr) == 2:
        a, b = tr
        # voulu long a partir de la bougie 1 -> entree a l'ouverture de 2 (prix 12)
        # voulu change a la bougie 4 -> sortie a l'ouverture de 5 (prix 15)
        check("achat : entree a open[2]=12", a.direction == 1 and a.entry_price == 12.0,
              f"sens={a.direction} prix={a.entry_price}")
        check("achat : sortie a open[5]=15", a.exit_price == 15.0, f"{a.exit_price}")
        check("achat : +3 sur 12 = +2500 bp", abs(a.net_bp - 1e4 * 3 / 12) < 1e-9,
              f"{a.net_bp:.1f} bp")
        # voulu short a partir de la bougie 4 -> entree a open[5]=15
        # voulu change a la bougie 6 -> sortie a open[7]=17
        check("vente : entree a open[5]=15", b.direction == -1 and b.entry_price == 15.0,
              f"sens={b.direction} prix={b.entry_price}")
        check("vente : sortie a open[7]=17", b.exit_price == 17.0, f"{b.exit_price}")
        check("vente : -2 sur 15 = -1333 bp", abs(b.net_bp + 1e4 * 2 / 15) < 1e-9,
              f"{b.net_bp:.1f} bp")

    # le spread doit retirer exactement spread/prix
    df2 = df.copy(); df2["spread"] = 1.2
    t2 = cl.extract_trades(df2, d)
    check("le spread retire exactement spread/prix",
          abs((tr[0].net_bp - t2[0].net_bp) - 1e4 * 1.2 / 12) < 1e-9,
          f"ecart {tr[0].net_bp - t2[0].net_bp:.2f} bp")


def test_indicators() -> None:
    print("\n2. Indicateurs")
    s = pd.Series([1.0] * 5 + [2.0] * 5)
    check("SMA(5) de 5 uns puis 5 deux : derniere = 2.0",
          abs(cl.sma(s, 5).iloc[-1] - 2.0) < 1e-12)
    check("SMA(5) indefinie avant 5 bougies", bool(np.isnan(cl.sma(s, 5).iloc[3])))
    check("EMA(5) indefinie avant 5 bougies", bool(np.isnan(cl.ema(s, 5).iloc[3])))

    up = pd.Series(np.arange(1, 101, dtype=float))
    dn = pd.Series(np.arange(100, 0, -1, dtype=float))
    alt = pd.Series([100.0 + (1 if i % 2 else -1) for i in range(100)])
    r_up, r_dn, r_alt = (cl.rsi_wilder(x, 14).iloc[-1] for x in (up, dn, alt))
    print(f"       RSI hausse monotone={r_up:.1f}  baisse monotone={r_dn:.1f}  alternance={r_alt:.1f}")
    check("RSI d'une hausse monotone = 100", abs(r_up - 100.0) < 1e-6, f"{r_up:.3f}")
    check("RSI d'une baisse monotone = 0", abs(r_dn - 0.0) < 1e-6, f"{r_dn:.3f}")
    check("RSI d'une alternance proche de 50", abs(r_alt - 50.0) < 5.0, f"{r_alt:.1f}")
    rs = cl.rsi_wilder(walk(2000, 1)["close"], 14).dropna()
    check("RSI toujours dans [0 ; 100]", bool((rs >= 0).all() and (rs <= 100).all()),
          f"min {rs.min():.1f} max {rs.max():.1f}")


def test_martingale() -> None:
    """Esperance = -spread, pour les 5 strategies. Le test decisif."""
    print("\n3. Esperance sur martingale : doit valoir -spread pour les 5")
    SPREAD = 0.16
    for key, (name, fn) in cl.STRATEGIES.items():
        nets, prices = [], []
        for sd in range(10):
            df = walk(9000, 100 + sd, spread=SPREAD)
            tr = cl.extract_trades(df, fn(df))
            nets += [t.net_bp for t in tr]
            prices += [t.entry_price for t in tr]
        if len(nets) < 30:
            check(f"{key} : assez de trades", False, f"{len(nets)}")
            continue
        a = np.array(nets)
        se = a.std(ddof=1) / np.sqrt(len(a))
        attendu = -1e4 * SPREAD / float(np.mean(prices))
        ok = abs(a.mean() - attendu) < 3 * se
        print(f"       {key} {name[:26]:<26} n={len(a):>5}  "
              f"net={a.mean():>+7.3f} bp  attendu={attendu:>+6.3f}  3se={3*se:.3f}")
        check(f"{key} : esperance = -spread (a 3 ecarts-types)", ok,
              f"ecart {abs(a.mean()-attendu):.3f} bp pour 3se={3*se:.3f}")


def test_no_lookahead() -> None:
    print("\n4. Absence de look-ahead (troncature de l'historique)")
    full = walk(9000, 42)
    cut = full.iloc[:6000]
    bound = cut.index[-1]
    for key, (name, fn) in cl.STRATEGIES.items():
        a = [t for t in cl.extract_trades(full, fn(full)) if t.exit_time < bound]
        b = [t for t in cl.extract_trades(cut, fn(cut)) if t.exit_time < bound]
        same = (len(a) == len(b)
                and all(abs(x.entry_price - y.entry_price) < 1e-9 for x, y in zip(a, b))
                and all(abs(x.exit_price - y.exit_price) < 1e-9 for x, y in zip(a, b)))
        check(f"{key} : passe inchange apres troncature", same,
              f"complet={len(a)} tronque={len(b)}")


def test_always_in() -> None:
    print("\n5. S1, S2 et S4 restent toujours en position")
    df = walk(9000, 7)
    for key in ("S1", "S2", "S4"):
        d = cl.STRATEGIES[key][1](df).fillna(0.0)
        active = d[d.ne(0.0).cummax()]          # apres la premiere prise de position
        zeros = int((active == 0.0).sum())
        check(f"{key} : aucun retour a plat une fois engage", zeros == 0, f"{zeros} bougies a plat")
    d3 = cl.STRATEGIES["S3"][1](df)
    d5 = cl.STRATEGIES["S5"][1](df)
    check("S3 et S5 passent bien a plat (une position a la fois)",
          (d3 == 0).any() and (d5 == 0).any(),
          f"S3 {int((d3==0).sum())} bougies a plat, S5 {int((d5==0).sum())}")


def test_resample() -> None:
    print("\n6. Resampling")
    m1 = walk(2000, 3, bar_min=1)
    for tf, n_exp in (("M5", 5), ("M15", 15), ("H1", 60)):
        r = cl.resample(m1, tf)
        check(f"{tf} : nombre de bougies coherent",
              abs(len(r) - len(m1) / n_exp) <= 2, f"{len(r)} pour {len(m1)/n_exp:.0f} attendues")
    r = cl.resample(m1, "M5")
    ok = ((r["high"] >= r[["open", "close"]].max(axis=1) - 1e-9).all()
          and (r["low"] <= r[["open", "close"]].min(axis=1) + 1e-9).all())
    check("M5 : OHLC coherent apres agregation", bool(ok))


def main() -> int:
    print("=" * 74)
    print("VALIDATION DU MOTEUR DES 5 STRATEGIES CLASSIQUES")
    print("=" * 74)
    for fn in (test_trade_extraction, test_indicators, test_martingale,
               test_no_lookahead, test_always_in, test_resample):
        try:
            fn()
        except Exception:
            print(f"\n  EXCEPTION dans {fn.__name__}:")
            traceback.print_exc()
            RESULTS.append((fn.__name__, False, "exception"))
    ok = sum(1 for _, c, _ in RESULTS if c)
    print("\n" + "=" * 74)
    print(f"RESULTAT : {ok}/{len(RESULTS)} verifications passees")
    bad = [(n, d) for n, c, d in RESULTS if not c]
    if bad:
        print("\nEchecs :")
        for n, d in bad:
            print(f"  - {n}  {d}")
    print("=" * 74)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
