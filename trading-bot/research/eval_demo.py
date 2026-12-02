#!/usr/bin/env python3
"""
eval_demo.py - juge la demo IntradayRange contre le critere PRE-ENREGISTRE.

Critere, fixe dans docs/PREREG_DEMO.md avant le premier trade :

    R = (profit + commission + swap) / (3.00 x 100 x volume)
    REUSSITE  <=>  R moyen > 0  ET  borne basse de l'IC bootstrap 95 % > 0
                   sur au moins 80 trades clotures par TP ou SL.

Les constantes du critere sont CODEES EN DUR, volontairement. Ce script n'offre
aucune option permettant de redefinir ce qui compte comme une reussite : c'est
tout l'interet d'un pre-enregistrement.

Usage
-----
  # MT5 : onglet Historique -> clic droit -> Rapport -> enregistrer en HTML
  python3 eval_demo.py --report ReportHistory.html

  # Ou un CSV avec au minimum les colonnes profit et volume
  python3 eval_demo.py --report deals.csv
"""

from __future__ import annotations

import argparse
import io
import re
import sys
from typing import List, Optional

import numpy as np
import pandas as pd

# --- Constantes du critere pre-enregistre. NE PAS MODIFIER. ---------------
TARGET_PRICE = 3.00     # objectif en unites de prix (InpTargetPrice)
CONTRACT_SIZE = 100.0   # XAUUSD : 1 lot = 100 oz
MIN_TRADES = 80
CI_LEVEL = 95
# --------------------------------------------------------------------------

EXPECTED = {   # valeurs du backtest, pour les controles de coherence du §5
    "trades_par_jour": 2.0,
    "reussite_pct": 61.2,
    "duree_mediane_min": 7.0,
    "spread_moyen": 0.16,
}


def _norm(c: str) -> str:
    c = str(c).strip().lower()
    c = re.sub(r"[^a-z]", "", c)
    return c


ALIASES = {
    "profit": {"profit", "profitloss", "pl", "resultat", "benefice"},
    "commission": {"commission", "commissions", "fee", "fees", "frais"},
    "swap": {"swap", "swaps", "financement"},
    "volume": {"volume", "lots", "size", "lot"},
    "comment": {"comment", "commentaire", "comments"},
    "symbol": {"symbol", "symbole"},
    "time": {"time", "opentime", "closetime", "heure", "date", "datetime"},
    "direction": {"direction", "entry", "sens"},
    "type": {"type"},
}


def map_columns(df: pd.DataFrame) -> dict:
    found = {}
    for col in df.columns:
        n = _norm(col)
        for key, names in ALIASES.items():
            if n in names and key not in found:
                found[key] = col
    return found


def load_tables(path: str) -> List[pd.DataFrame]:
    """Charge un rapport MT5 (HTML) ou un CSV, et renvoie les tableaux trouves."""
    raw = io.open(path, "rb").read()

    # Detection d'encodage par le BOM, et non par essai-erreur : un fichier
    # UTF-8 se decode "avec succes" en UTF-16 s'il a une longueur paire, en
    # produisant du charabia dans lequel aucun tableau n'est trouve.
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        enc = "utf-16"
    elif raw[:200].count(b"\x00") > 20:      # UTF-16 sans BOM
        enc = "utf-16-le" if raw[1:2] == b"\x00" else "utf-16-be"
    elif raw[:3] == b"\xef\xbb\xbf":
        enc = "utf-8-sig"
    else:
        enc = "utf-8"
    text_head = raw[:4096].decode(enc, errors="replace").lower()

    if "<html" in text_head or "<table" in text_head or path.lower().endswith((".html", ".htm")):
        text = raw.decode(enc, errors="replace")
        try:
            # flavor="lxml" explicitement : sans ca, pandas peut retomber sur
            # html5lib, qui n'est pas forcement installe, et echouer alors que
            # lxml aurait suffi.
            return pd.read_html(io.StringIO(text), flavor="lxml")
        except Exception as e:
            print(f"ERREUR: impossible de lire les tableaux HTML ({type(e).__name__}: {e})",
                  file=sys.stderr)
            return []

    for sep in ("\t", ";", ","):
        try:
            df = pd.read_csv(path, sep=sep, encoding="utf-8-sig", engine="python")
            if df.shape[1] >= 3:
                return [df]
        except Exception:
            continue
    return []


def extract_deals(tables: List[pd.DataFrame], symbol: Optional[str],
                  comment_prefix: str) -> pd.DataFrame:
    """Retient les lignes de cloture exploitables, et dit ce qui a ete retenu."""
    best = None
    for t in tables:
        # Un rapport MT5 met souvent les vrais en-tetes dans la premiere ligne.
        for cand in (t, t.rename(columns=t.iloc[0]).iloc[1:] if len(t) > 1 else t):
            cols = map_columns(cand)
            if "profit" not in cols or "volume" not in cols:
                continue
            sub = cand.copy()
            sub.columns = [str(c) for c in sub.columns]
            num = {}
            for k in ("profit", "commission", "swap", "volume"):
                if k in cols:
                    num[k] = pd.to_numeric(
                        sub[cols[k]].astype(str).str.replace(r"[\s ]", "", regex=True)
                                   .str.replace(",", ".", regex=False),
                        errors="coerce")
                else:
                    num[k] = pd.Series(0.0, index=sub.index)
            out = pd.DataFrame(num)
            for k in ("comment", "symbol", "time", "direction", "type"):
                out[k] = sub[cols[k]].astype(str) if k in cols else ""
            out = out.dropna(subset=["profit", "volume"])
            out = out[out["volume"] > 0]
            if best is None or len(out) > len(best):
                best = out
    if best is None:
        return pd.DataFrame()

    d = best
    if symbol:
        m = d["symbol"].str.upper().str.contains(symbol.upper(), na=False)
        if m.any():
            d = d[m]
        else:
            print(f"ATTENTION: aucune ligne pour le symbole {symbol}, filtre ignore.")
    if comment_prefix:
        m = d["comment"].str.contains(comment_prefix, case=False, na=False)
        if m.any():
            d = d[m]
    return d


def classify_exit(comment: str) -> str:
    c = comment.lower()
    if re.search(r"\btp\b|take.?profit", c):
        return "objectif"
    if re.search(r"\bsl\b|stop.?loss", c):
        return "stop"
    if "so:" in c or "margin" in c:
        return "appel_de_marge"
    return "autre"


def bootstrap_ci(x: np.ndarray, level: int = CI_LEVEL, n: int = 20000,
                 seed: int = 12345) -> tuple:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    means = x[idx].mean(axis=1)
    lo = (100 - level) / 2
    return float(np.percentile(means, lo)), float(np.percentile(means, 100 - lo))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", required=True, help="Rapport MT5 (HTML) ou CSV des deals")
    ap.add_argument("--symbol", default="XAU", help="Filtre de symbole (defaut XAU)")
    ap.add_argument("--comment", default="", help="Filtre de commentaire, ex: IR-")
    ap.add_argument("--all-exits", action="store_true",
                    help="Inclure les sorties au temps et a la mise a plat. "
                         "HORS CRITERE : rapporte seulement a titre indicatif.")
    args = ap.parse_args()

    tables = load_tables(args.report)
    if not tables:
        print("ERREUR: aucun tableau exploitable dans ce fichier.", file=sys.stderr)
        print("Depuis MT5 : onglet Historique -> clic droit -> Rapport -> HTML.", file=sys.stderr)
        return 2

    d = extract_deals(tables, args.symbol, args.comment)
    if d.empty:
        print("ERREUR: aucune ligne de cloture trouvee.", file=sys.stderr)
        print(f"({len(tables)} tableau(x) lu(s). Verifie le symbole et le filtre de commentaire.)",
              file=sys.stderr)
        return 2

    d = d.copy()
    d["motif"] = d["comment"].map(classify_exit)
    d["pnl"] = d["profit"] + d["commission"] + d["swap"]
    d["R"] = d["pnl"] / (TARGET_PRICE * CONTRACT_SIZE * d["volume"])

    print("=" * 70)
    print("EVALUATION DE LA DEMO - critere pre-enregistre (docs/PREREG_DEMO.md)")
    print("=" * 70)
    print(f"\nLignes de cloture retenues : {len(d)}")
    print("\nRepartition par motif de sortie")
    print("-" * 31)
    for motif, sub in d.groupby("motif"):
        print(f"  {motif:<16} {len(sub):>5}   PnL {sub['pnl'].sum():>10.2f}   "
              f"R moyen {sub['R'].mean():>+7.3f}")

    core = d if args.all_exits else d[d["motif"].isin(["objectif", "stop"])]
    label = "toutes sorties (HORS CRITERE)" if args.all_exits else "sorties TP/SL (critere)"

    if core.empty:
        print("\nAucun trade cloture par TP ou SL. Le critere ne peut pas etre evalue.")
        print("Si les commentaires de cloture ne portent pas 'tp'/'sl', relance avec")
        print("--all-exits pour un apercu, en sachant que ce n'est PAS le critere.")
        return 1

    R = core["R"].to_numpy(float)
    n = len(R)
    mean = float(R.mean())
    lo, hi = bootstrap_ci(R)
    win = 100.0 * float((core["pnl"] > 0).mean())

    print(f"\nMesure principale - {label}")
    print("-" * (20 + len(label)))
    print(f"  Trades                     {n:>10}")
    print(f"  Taux de reussite           {win:>9.1f} %")
    print(f"  R moyen                    {mean:>+10.3f}")
    print(f"  IC bootstrap {CI_LEVEL} %         [{lo:>+.3f} ; {hi:>+.3f}]")
    print(f"  PnL cumule                 {core['pnl'].sum():>+10.2f}")

    print("\nControles de coherence avec le backtest (§5, sans critere)")
    print("-" * 57)
    print(f"  {'mesure':<24}{'demo':>12}{'attendu':>12}")
    print(f"  {'taux de reussite %':<24}{win:>12.1f}{EXPECTED['reussite_pct']:>12.1f}")
    if "time" in core.columns and core["time"].str.len().max() > 4:
        try:
            t = pd.to_datetime(core["time"], errors="coerce", dayfirst=False)
            days = t.dt.normalize().nunique()
            if days:
                print(f"  {'trades par jour':<24}{n/days:>12.2f}"
                      f"{EXPECTED['trades_par_jour']:>12.2f}")
        except Exception:
            pass

    print("\n" + "=" * 70)
    ok_n = n >= MIN_TRADES
    ok_mean = mean > 0
    ok_ci = lo > 0
    print(f"  au moins {MIN_TRADES} trades        : {'oui' if ok_n else 'NON'} ({n})")
    print(f"  R moyen > 0                : {'oui' if ok_mean else 'NON'} ({mean:+.3f})")
    print(f"  borne basse IC95 > 0       : {'oui' if ok_ci else 'NON'} ({lo:+.3f})")
    verdict = ok_n and ok_mean and ok_ci and not args.all_exits
    print()
    if args.all_exits:
        print("  INDICATIF SEULEMENT - --all-exits sort du perimetre du critere.")
    elif verdict:
        print("  >>> REUSSITE : le critere pre-enregistre est franchi.")
        print("  Suite prevue au §7 : NE PAS monter le volume tout de suite.")
        print("  Prolonger 2 mois pour atteindre ~160 trades.")
    else:
        print("  >>> ECHEC : le critere pre-enregistre n'est pas franchi.")
        if not ok_n:
            print("  Il manque des trades : continuer, ce n'est pas encore un verdict.")
        else:
            print("  Suite prevue au §7 : les 10 ans de donnees avaient raison.")
            print("  Ce n'est pas un echec du projet - c'est le projet qui a fonctionne,")
            print("  en evitant de mettre de l'argent reel sur une regle sans avantage.")
    print("=" * 70)
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
