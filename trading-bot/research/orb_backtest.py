#!/usr/bin/env python3
"""
orb_backtest.py - pilote du backtest intraday (cassure de range d'ouverture).

Exemples
--------
  # Sur tes donnees M1 exportees de MT5
  python3 orb_backtest.py --csv data/XAUUSD_M1.csv

  # LA question a trancher : quel objectif, face a TON spread ?
  python3 orb_backtest.py --csv data/XAUUSD_M1.csv --target-scan

  # Quelles sessions marchent sur ton instrument ?
  python3 orb_backtest.py --csv data/XAUUSD_M1.csv --session-scan

Export des donnees : MT5 -> Ctrl+U -> XAUUSD -> onglet Barres -> periode M1
-> plage la plus longue -> Exporter les barres.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys

import numpy as np
import pandas as pd

import tbdata as td
import tborb as tb

LABELS = {
    "nb_trades": "Nombre de trades",
    "trades_par_jour": "Trades par jour",
    "pnl_total": "PnL total",
    "pnl_moyen_par_trade": "PnL moyen par trade",
    "taux_reussite_pct": "Taux de reussite %",
    "profit_factor": "Profit factor",
    "duree_moyenne_min": "Duree moyenne (min)",
    "max_drawdown_money": "Drawdown max (devise)",
}


def show(m, title):
    print(f"\n{title}")
    print("-" * len(title))
    for k, lab in LABELS.items():
        if k in m:
            print(f"  {lab:<26} {m[k]:>12.2f}")


def seuil_edge(target, spread):
    """Taux de reussite au hasard, et points d'edge a trouver."""
    if target <= 0:
        return float("nan"), float("nan")
    p = 100.0 * (target - spread) / (2.0 * target)
    return p, 50.0 - p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True, help="CSV M1 exporte de MT5")
    ap.add_argument("--sessions", default="08:00,13:30",
                    help="Debuts de session, heure SERVEUR (defaut 08:00,13:30)")
    ap.add_argument("--range-minutes", type=int, default=15)
    ap.add_argument("--breakout-window", type=int, default=120)
    ap.add_argument("--flat-at", default="21:00")
    ap.add_argument("--target", type=float, default=5.0,
                    help="Objectif en unites de prix (5.0 = 5 $ d'or)")
    ap.add_argument("--stop-mult", type=float, default=1.0)
    ap.add_argument("--max-hold", type=int, default=180)
    ap.add_argument("--lots", type=float, default=0.01)
    ap.add_argument("--contract-size", type=float, default=100.0,
                    help="Valeur d'1.0 de prix pour 1 lot (XAUUSD: 100). "
                         "A RELEVER dans MT5 > Specification du symbole.")
    ap.add_argument("--spread", type=float, default=0.30,
                    help="Spread en unites de prix si absent du CSV")
    ap.add_argument("--max-trades-day", type=int, default=4)
    ap.add_argument("--daily-loss-stop", type=float, default=25.0)
    ap.add_argument("--min-target-spread-mult", type=float, default=6.0)
    ap.add_argument("--equity", type=float, default=100_000.0)
    ap.add_argument("--target-scan", action="store_true")
    ap.add_argument("--session-scan", action="store_true")
    ap.add_argument("--trades-out")
    args = ap.parse_args()

    df = td.load_mt5_csv(args.csv)
    step = pd.Series(df.index).diff().dropna().median()
    mins = step.total_seconds() / 60 if step is not None else float("nan")
    print(f"Donnees : {len(df):,} bougies de ~{mins:.0f} min, "
          f"{df.index[0]} -> {df.index[-1]}")
    if mins > 6:
        print("ATTENTION: cette strategie a besoin de bougies M1 (ou M5 au plus).")
        print("           Avec des bougies plus longues, le range d'ouverture et")
        print("           la detection des TP/SL perdent leur sens.")

    has_sp = "spread" in df.columns and df["spread"].notna().any()
    sp_med = float(df["spread"].median()) if has_sp else args.spread
    print(f"Spread   : {'median du CSV' if has_sp else 'fixe (--spread)'} = {sp_med:.5f}")

    p_hasard, edge = seuil_edge(args.target, sp_med)
    print(f"\nArithmetique de ton reglage")
    print("-" * 27)
    print(f"  Objectif                     {args.target:.2f} en prix = "
          f"{args.target * args.contract_size * args.lots:.2f} en devise du compte")
    print(f"  Objectif / spread            {args.target / sp_med:.1f} x")
    print(f"  Taux de reussite au hasard   {p_hasard:.1f} %")
    print(f"  Edge a trouver               {edge:.1f} points de taux de reussite")
    if args.target < args.min_target_spread_mult * sp_med:
        print(f"  => SOUS LE SEUIL de {args.min_target_spread_mult:.0f}x : l'EA refusera d'entrer.")

    base = dict(session_starts=tuple(s.strip() for s in args.sessions.split(",")),
                range_minutes=args.range_minutes, breakout_window=args.breakout_window,
                flat_at=args.flat_at, stop_mult=args.stop_mult,
                max_hold_minutes=args.max_hold, lots=args.lots,
                max_trades_per_day=args.max_trades_day,
                daily_loss_stop=args.daily_loss_stop,
                min_target_spread_mult=args.min_target_spread_mult)

    def run(**over):
        p = tb.OrbParams(**{**base, "target_price": args.target, **over})
        return tb.OrbBacktest(df, p, args.contract_size, args.spread, args.equity).run()

    if args.target_scan:
        print("\nBalayage de l'objectif")
        print("-" * 22)
        print(f"  {'objectif':>9} {'x spread':>9} {'edge req.':>10} {'trades':>8} "
              f"{'reussite':>9} {'duree min':>10} {'PnL total':>11} {'PnL/trade':>10}")
        for t in (2, 3, 5, 8, 12, 20):
            bt = run(target_price=float(t), min_target_spread_mult=0.0)
            m = tb.orb_metrics(bt)
            _, e = seuil_edge(t, sp_med)
            print(f"  {t:>9.1f} {t/sp_med:>9.1f} {e:>9.1f}pt {m.get('nb_trades',0):>8.0f} "
                  f"{m.get('taux_reussite_pct',0):>8.1f}% {m.get('duree_moyenne_min',0):>10.0f} "
                  f"{m.get('pnl_total',0):>11.2f} {m.get('pnl_moyen_par_trade',0):>10.3f}")
        print()
        print("  COMMENT LIRE : compare la colonne 'reussite' a l'edge requis.")
        print("  Un objectif n'est viable que si le taux de reussite MESURE depasse")
        print("  (50 - edge requis). Sinon tu paies le spread sans le couvrir.")
        print("  Et mefie-toi d'une seule ligne qui brille : cherche une zone")
        print("  d'objectifs qui marchent, pas le maximum de la colonne PnL.")
        return 0

    if args.session_scan:
        print("\nBalayage des sessions (une seule session active a la fois)")
        print("-" * 56)
        print(f"  {'session':>9} {'trades':>8} {'reussite':>9} {'duree min':>10} "
              f"{'PnL total':>11} {'PnL/trade':>10}")
        for h in range(0, 24):
            s = f"{h:02d}:00"
            bt = run(session_starts=(s,))
            m = tb.orb_metrics(bt)
            if m.get("nb_trades", 0) < 5:
                continue
            print(f"  {s:>9} {m['nb_trades']:>8.0f} {m.get('taux_reussite_pct',0):>8.1f}% "
                  f"{m.get('duree_moyenne_min',0):>10.0f} {m.get('pnl_total',0):>11.2f} "
                  f"{m.get('pnl_moyen_par_trade',0):>10.3f}")
        print()
        print("  ATTENTION : 24 sessions testees, donc 24 chances de trouver un")
        print("  resultat flatteur par hasard. Ne retiens une heure que si elle")
        print("  correspond a une ouverture de marche reelle (Londres, New York)")
        print("  ET que ses voisines sont decentes aussi. Choisir la meilleure")
        print("  case de ce tableau, c'est du surapprentissage.")
        return 0

    bt = run()
    show(tb.orb_metrics(bt), "Resultat")
    if bt.rejections:
        print("\nEntrees refusees")
        print("-" * 16)
        for k, v in sorted(bt.rejections.items(), key=lambda kv: -kv[1]):
            print(f"  {k:<34} {v:>7}")

    tf = tb.orb_trades_frame(bt)
    if not tf.empty:
        print("\nPar session")
        print("-" * 11)
        print(tf.groupby("session").agg(
            n=("pnl", "size"), pnl=("pnl", "sum"),
            reussite_pct=("pnl", lambda x: 100.0 * (x > 0).mean()),
            minutes=("minutes", "mean")).round(2).to_string())
        print("\nPar motif de sortie")
        print("-" * 19)
        print(tf.groupby("motif").agg(
            n=("pnl", "size"), pnl=("pnl", "sum"),
            minutes=("minutes", "mean")).round(2).to_string())
        print("\nPar sens")
        print("-" * 8)
        print(tf.groupby("sens").agg(
            n=("pnl", "size"), pnl=("pnl", "sum"),
            reussite_pct=("pnl", lambda x: 100.0 * (x > 0).mean())).round(2).to_string())
        if args.trades_out:
            tf.to_csv(args.trades_out, index=False)
            print(f"\nTrades ecrits dans {args.trades_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
