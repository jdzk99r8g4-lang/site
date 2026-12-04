#!/usr/bin/env python3
"""
prepare_data.py - a lancer EN LOCAL, sur la grosse archive Kaggle ou HistData.

Pourquoi ce script existe : le jeu Kaggle M1 sur 10 ans pese environ 348 Mo,
ce qui ne passe pas dans un envoi de fichier. Ce script le valide, le normalise
et le decoupe en fichiers annuels compresses, de quelques mega-octets chacun.

Il NE MODIFIE PAS les prix : il ne fait que convertir le format, verifier la
coherence et compresser. Le M1 est conserve par defaut, car les strategies de
session en ont besoin pour le range et la detection des stops.

Exemples
--------
  # Kaggle, decoupe par annee, M1 conserve
  python3 prepare_data.py --kaggle XAU_1m_data.csv --out-dir prepared

  # Idem mais agrege en M5 (5x plus petit) : suffit pour les 5 classiques
  python3 prepare_data.py --kaggle XAU_1m_data.csv --out-dir prepared --resample 5min

  # HistData
  python3 prepare_data.py --histdata "DAT_MT_XAUUSD_M1_*.csv" --out-dir prepared

  # Rapport de qualite seulement, sans rien ecrire
  python3 prepare_data.py --kaggle XAU_1m_data.csv --report-only
"""

from __future__ import annotations

import argparse
import os
import sys

import pandas as pd

import tbdata as td


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--kaggle", metavar="FICHIER.csv")
    src.add_argument("--histdata", metavar="MOTIF")
    src.add_argument("--mt5", metavar="FICHIER.csv")
    ap.add_argument("--out-dir", default="prepared")
    ap.add_argument("--resample", default=None,
                    help="Agreger avant d'ecrire, ex: 5min, 15min, 1h. "
                         "Par defaut on garde le M1.")
    ap.add_argument("--report-only", action="store_true")
    args = ap.parse_args()

    if args.kaggle:
        df, name = td.load_kaggle_csv(args.kaggle), "kaggle"
    elif args.histdata:
        df, name = td.load_histdata_glob(args.histdata), "histdata"
    else:
        df, name = td.load_mt5_csv(args.mt5), "mt5"

    print(td.data_report(df, name))
    print()

    if args.resample:
        agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
        if "spread" in df.columns:
            agg["spread"] = "median"
        before = len(df)
        df = df.resample(args.resample).agg(agg).dropna(subset=["open", "high", "low", "close"])
        print(f"Agregation en {args.resample} : {before:,} -> {len(df):,} bougies")
        print()

    if args.report_only:
        print("--report-only : rien ecrit.")
        return 0

    os.makedirs(args.out_dir, exist_ok=True)
    total = 0
    print(f"{'fichier':<34}{'bougies':>10}{'Mo':>8}")
    for year, sub in df.groupby(df.index.year):
        path = os.path.join(args.out_dir, f"{name}_xauusd_{year}.csv.gz")
        sub.to_csv(path, compression="gzip", float_format="%.2f")
        mb = os.path.getsize(path) / 1e6
        total += mb
        print(f"{os.path.basename(path):<34}{len(sub):>10,}{mb:>8.1f}")
    print(f"{'TOTAL':<34}{len(df):>10,}{total:>8.1f}")
    print()
    print(f"Fichiers ecrits dans {os.path.abspath(args.out_dir)}")
    print("Envoie-les (ils sont relus tels quels par tbdata.load_kaggle_csv,")
    print("qui accepte le .gz). Si le total reste trop gros, relance avec")
    print("--resample 5min : suffisant pour les 5 strategies classiques.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
