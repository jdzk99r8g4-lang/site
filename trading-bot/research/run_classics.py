#!/usr/bin/env python3
"""
run_classics.py - execute les 15 tests pre-enregistres (5 strategies x 3 UT).

Regles et critere : docs/PREREG_CLASSIQUES.md, commit 06423b7, ecrit AVANT
tout calcul. Ce script n'offre aucune option permettant de changer les regles
ou le critere.

Usage :  python3 run_classics.py --csv data/xau_m1.csv
"""

from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd

import classics as cl
import tbdata as td

N_TESTS = 15                  # 5 strategies x 3 unites de temps
ALPHA_CORRECTED = 0.05 / N_TESTS
LEVEL_CORRECTED = 100.0 * (1.0 - ALPHA_CORRECTED)   # 99.667 %


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--stress", action="store_true", help="spread double")
    args = ap.parse_args()

    m1 = td.load_mt5_csv(args.csv)
    sp_mult = 2.0 if args.stress else 1.0

    print("=" * 108)
    print("5 STRATEGIES CLASSIQUES SUR XAUUSD - tests pre-enregistres (docs/PREREG_CLASSIQUES.md)")
    print("=" * 108)
    print(f"Donnees      : {len(m1):,} bougies M1, {m1.index[0]} -> {m1.index[-1]}")
    print(f"               {m1.index.normalize().nunique()} jours de cotation")
    bh = 100.0 * (m1['close'].iloc[-1] / m1['close'].iloc[0] - 1.0)
    print(f"Spread median: {m1['spread'].median():.3f} $"
          + ("  (DOUBLE pour le test de stress)" if args.stress else ""))
    print()
    print("REFERENCES TRIVIALES sur la periode")
    print(f"  acheter-et-garder : {bh:+.1f} %")
    print(f"  vendre-et-garder  : {-bh:+.1f} %   <-- toute strategie doit etre jugee contre ca")
    print()
    print(f"Correction de Bonferroni pour {N_TESTS} tests : IC bilateral a {LEVEL_CORRECTED:.2f} %")
    print()

    rows = []
    for tf in ("M5", "M15", "H1"):
        df = cl.resample(m1, tf)
        print("=" * 108)
        print(f"UNITE DE TEMPS {tf}  ({len(df):,} bougies)")
        print("=" * 108)
        print(f"{'':<4}{'strategie':<28}{'n':>5}{'brut bp':>9}{'net bp':>9}"
              f"{'IC95':>20}{'IC99.67':>21}{'gagn.':>7}{'bougies':>9}")
        for key, (name, fn) in cl.STRATEGIES.items():
            tr = cl.extract_trades(df, fn(df), spread_mult=sp_mult)
            s = cl.summarize(tr, LEVEL_CORRECTED)
            if s["n"] == 0:
                print(f"{key:<4}{name:<28}{0:>5}   aucun trade")
                continue
            print(f"{key:<4}{name:<28}{s['n']:>5}{s['gross_bp']:>+9.2f}{s['net_bp']:>+9.2f}"
                  f"   [{s['ci95'][0]:>+7.2f};{s['ci95'][1]:>+7.2f}]"
                  f"   [{s['ciB'][0]:>+7.2f};{s['ciB'][1]:>+7.2f}]"
                  f"{s['win_pct']:>6.1f}%{s['bars']:>9.1f}")
            s.update(tf=tf, key=key, name=name)
            rows.append(s)
        print()

    # ---- decomposition achat / vente
    print("=" * 108)
    print("CONTROLE 1 - decomposition achat / vente")
    print("  L'or a perdu 16,4 % : si tout vient des ventes, c'est la baisse, pas la strategie.")
    print("=" * 108)
    print(f"{'UT':<5}{'strategie':<28}{'n achat':>9}{'net achat':>11}{'n vente':>9}{'net vente':>11}")
    for r in rows:
        print(f"{r['tf']:<5}{r['name']:<28}{r['n_long']:>9}{r['net_long']:>+11.2f}"
              f"{r['n_short']:>9}{r['net_short']:>+11.2f}")
    print()

    # ---- controle 2 : et si on retire la tendance ?
    print("=" * 108)
    print("CONTROLE 2 - les memes tests sur les donnees SANS TENDANCE")
    print("  On retire la derive moyenne du prix (les 16,4 % de baisse) en gardant la")
    print("  forme de chaque bougie. Si les estimations positives disparaissent, elles")
    print("  ne venaient pas d'un avantage mais de la capture de la baisse.")
    print("=" * 108)

    lr = np.log(m1["close"]).diff()
    mu = float(lr.mean())
    adj = np.exp(-mu * np.arange(len(m1)))          # annule exactement la derive
    flat = m1.copy()
    for c in ("open", "high", "low", "close"):
        flat[c] = flat[c] * adj
    print(f"  derive retiree : {100*(np.exp(mu*len(m1))-1):+.1f} % sur la periode")
    print(f"  prix apres retrait : {flat['close'].iloc[0]:.2f} -> {flat['close'].iloc[-1]:.2f}"
          f"  ({100*(flat['close'].iloc[-1]/flat['close'].iloc[0]-1):+.2f} %)")
    print()
    print(f"{'UT':<5}{'strategie':<28}{'net AVEC':>10}{'net SANS':>10}{'ecart':>9}"
          f"{'net achat':>11}{'net vente':>11}")
    for tf in ("M5", "M15", "H1"):
        dff = cl.resample(flat, tf)
        for key, (name, fn) in cl.STRATEGIES.items():
            tr = cl.extract_trades(dff, fn(dff), spread_mult=sp_mult)
            s2 = cl.summarize(tr, LEVEL_CORRECTED)
            ref = next((r for r in rows if r["tf"] == tf and r["key"] == key), None)
            if s2["n"] == 0 or ref is None:
                continue
            print(f"{tf:<5}{name:<28}{ref['net_bp']:>+10.2f}{s2['net_bp']:>+10.2f}"
                  f"{s2['net_bp']-ref['net_bp']:>+9.2f}{s2['net_long']:>+11.2f}"
                  f"{s2['net_short']:>+11.2f}")
    print()

    # ---- verdicts
    print("=" * 108)
    print("VERDICTS selon le critere pre-enregistre")
    print("=" * 108)
    n_pass = n_95 = 0
    for r in rows:
        if r["n"] < 30:
            verdict, mark = "pas de verdict (moins de 30 trades)", " "
        elif r["net_bp"] > 0 and r["ciB"][0] > 0:
            verdict, mark = "REUSSITE (significatif apres Bonferroni)", "*"
            n_pass += 1
        elif r["net_bp"] > 0 and r["ci95"][0] > 0:
            verdict, mark = "echec : significatif a 95 % mais pas apres Bonferroni", "."
            n_95 += 1
        elif r["net_bp"] > 0:
            verdict, mark = "echec : positif mais non significatif", " "
        else:
            verdict, mark = "echec : negatif", " "
        print(f" {mark} {r['tf']:<4}{r['name']:<28}{r['net_bp']:>+8.2f} bp   {verdict}")
    print()
    print(f"Reussites : {n_pass} / {len(rows)}")
    print(f"Positifs significatifs a 95 % mais pas apres correction : {n_95}")
    print()
    if n_pass == 0:
        print("AUCUNE des 5 strategies ne franchit le critere, sur aucune unite de temps.")
    print("Rappel : avec 15 tests a 5 %, on attend environ 0,75 faux positif a 95 %")
    print("non corrige. C'est exactement pourquoi le critere est corrige.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
