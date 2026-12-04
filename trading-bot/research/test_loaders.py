"""
Validation des chargeurs de donnees longues (Kaggle, HistData) et du script
de preparation.

Pourquoi ces tests : les gros jeux de donnees arrivent une fois, souvent apres
un long telechargement. Un chargeur qui echoue a ce moment-la coute une journee.
Les formats testes ici sont ceux des scripts kload.py / hload.py de l'archive.

Lancer :  python3 test_loaders.py
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import traceback
from typing import List

import numpy as np
import pandas as pd

import tbdata as td

RESULTS: List[tuple] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(cond), detail))
    print(f"  [{'PASS' if cond else 'ECHEC'}] {name}" + (f"  -- {detail}" if detail else ""))


def synth(n: int, seed: int = 0, price: float = 1800.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    inc = rng.normal(0, 0.0004, size=n)
    c = price * np.exp(np.cumsum(inc))
    o = np.concatenate([[price], c[:-1]])
    hi = np.maximum(o, c) * (1 + rng.random(n) * 2e-4)
    lo = np.minimum(o, c) * (1 - rng.random(n) * 2e-4)
    idx = pd.date_range("2015-01-05 00:00", periods=n, freq="1min")
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c}, index=idx)


def write_kaggle(df: pd.DataFrame, path: str, sep: str = ";") -> None:
    """Format Kaggle : Date;Open;High;Low;Close;Volume, date '%Y.%m.%d %H:%M'."""
    lines = [sep.join(["Date", "Open", "High", "Low", "Close", "Volume"])]
    for ts, r in df.iterrows():
        lines.append(sep.join([f"{ts:%Y.%m.%d %H:%M}", f"{r.open:.2f}", f"{r.high:.2f}",
                               f"{r.low:.2f}", f"{r.close:.2f}", "100"]))
    io.open(path, "w").write("\n".join(lines) + "\n")


def write_histdata(df: pd.DataFrame, path: str) -> None:
    """Format HistData MT : sans en-tete, date,heure,o,h,l,c,volume."""
    lines = [f"{ts:%Y.%m.%d},{ts:%H:%M},{r.open:.2f},{r.high:.2f},{r.low:.2f},"
             f"{r.close:.2f},0" for ts, r in df.iterrows()]
    io.open(path, "w").write("\n".join(lines) + "\n")


def test_kaggle() -> None:
    print("\n1. Chargeur Kaggle")
    src = synth(3000, 1)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "XAU_1m_data.csv")
        write_kaggle(src, p)
        got = td.load_kaggle_csv(p)
        check("nombre de bougies conserve", len(got) == len(src), f"{len(got)} / {len(src)}")
        check("premier horodatage identique", got.index[0] == src.index[0],
              f"{got.index[0]} vs {src.index[0]}")
        check("dernier horodatage identique", got.index[-1] == src.index[-1])
        check("prix identiques a l'arrondi pres",
              bool(np.allclose(got["close"].to_numpy(), src["close"].round(2).to_numpy())),
              f"ecart max {np.abs(got['close'].to_numpy()-src['close'].round(2).to_numpy()).max():.4f}")
        check("colonnes normalisees",
              list(got.columns) == ["open", "high", "low", "close"], str(list(got.columns)))

        # separateur virgule (les revisions Kaggle changent)
        p2 = os.path.join(d, "comma.csv")
        write_kaggle(src, p2, sep=",")
        got2 = td.load_kaggle_csv(p2)
        check("separateur virgule reconnu aussi", len(got2) == len(src), f"{len(got2)}")

        # gzip
        p3 = os.path.join(d, "z.csv.gz")
        got.to_csv(p3, compression="gzip", float_format="%.2f")
        got3 = td.load_kaggle_csv(p3)
        check("fichier .gz lu", len(got3) == len(got), f"{len(got3)} / {len(got)}")

        # fichier incoherent : doit etre REFUSE, pas accepte en silence
        bad = src.copy()
        bad.iloc[500, bad.columns.get_loc("high")] = bad["low"].iloc[500] - 10.0
        p4 = os.path.join(d, "bad.csv")
        write_kaggle(bad, p4)
        try:
            td.load_kaggle_csv(p4)
            check("bougie incoherente refusee", False, "acceptee en silence")
        except ValueError as e:
            check("bougie incoherente refusee", "incoherente" in str(e), str(e)[:60])

        # dates illisibles : message clair
        p5 = os.path.join(d, "nodate.csv")
        io.open(p5, "w").write("Foo;Open;High;Low;Close\n1;2;3;4;5\n")
        try:
            td.load_kaggle_csv(p5)
            check("absence de colonne date signalee", False, "pas d'erreur")
        except ValueError as e:
            check("absence de colonne date signalee", "date" in str(e).lower(), str(e)[:60])


def test_histdata() -> None:
    print("\n2. Chargeur HistData")
    src = synth(2000, 2)
    with tempfile.TemporaryDirectory() as d:
        a, b = src.iloc[:1000], src.iloc[1000:]
        write_histdata(a, os.path.join(d, "DAT_MT_XAUUSD_M1_201501.csv"))
        write_histdata(b, os.path.join(d, "DAT_MT_XAUUSD_M1_201502.csv"))
        got = td.load_histdata_glob(os.path.join(d, "DAT_MT_XAUUSD_M1_*.csv"))
        check("les deux fichiers concatenes", len(got) == len(src), f"{len(got)} / {len(src)}")
        check("index trie", bool(got.index.is_monotonic_increasing))
        check("aucun doublon", bool(not got.index.has_duplicates))
        try:
            td.load_histdata_glob(os.path.join(d, "ZZZ_*.csv"))
            check("motif sans fichier signale", False)
        except FileNotFoundError:
            check("motif sans fichier signale", True)


def test_report() -> None:
    print("\n3. Rapport de qualite : detecte-t-il un trou ?")
    src = synth(9000, 3)
    # 4000 minutes retirees = 66 h, donc au-dela du seuil de 36 h
    troue = pd.concat([src.iloc[:2000], src.iloc[6000:]])
    r = td.data_report(troue, "test")
    check("un trou de 66 h est compte comme > 36 h",
          "trous > 36 h       : 1" in r,
          [l for l in r.splitlines() if "36 h" in l][0].strip())
    check("ce trou est aussi compte comme > 4 h",
          "trous > 4 h        : 1" in r,
          [l for l in r.splitlines() if "> 4 h" in l][0].strip())
    r2 = td.data_report(src, "test")
    check("aucun trou signale sur des donnees continues",
          "trous > 36 h       : 0" in r2,
          [l for l in r2.splitlines() if "36 h" in l][0].strip())


def test_prepare_script() -> None:
    print("\n4. Script prepare_data.py de bout en bout")
    src = pd.concat([synth(2000, 4),
                     synth(2000, 5).set_index(pd.date_range("2016-01-05", periods=2000,
                                                            freq="1min"))])
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "XAU_1m_data.csv")
        write_kaggle(src, p)
        out = os.path.join(d, "prepared")
        here = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([sys.executable, os.path.join(here, "prepare_data.py"),
                            "--kaggle", p, "--out-dir", out],
                           capture_output=True, text=True, cwd=here, timeout=300)
        check("le script se termine sans erreur", r.returncode == 0,
              (r.stderr or "")[-160:])
        files = sorted(os.listdir(out)) if os.path.isdir(out) else []
        check("un fichier par annee", len(files) == 2, str(files))
        if files:
            back = td.load_kaggle_csv(os.path.join(out, files[0]))
            check("le fichier produit est relisible", len(back) > 0, f"{len(back)} bougies")
            check("aller-retour sans perte de bougie",
                  len(back) == len(src[src.index.year == 2015]),
                  f"{len(back)} / {len(src[src.index.year==2015])}")
        # mode report-only n'ecrit rien
        out2 = os.path.join(d, "rien")
        r2 = subprocess.run([sys.executable, os.path.join(here, "prepare_data.py"),
                             "--kaggle", p, "--out-dir", out2, "--report-only"],
                            capture_output=True, text=True, cwd=here, timeout=300)
        check("--report-only n'ecrit rien",
              r2.returncode == 0 and not os.path.isdir(out2))


def test_cost_model() -> None:
    print("\n5. Modele de cout proportionnel + fixe (comparable a SPEC.md)")
    import classics as cl
    idx = pd.date_range("2015-01-01", periods=6, freq="5min")
    df = pd.DataFrame({"open": [1000.0] * 6, "high": [1000.0] * 6,
                       "low": [1000.0] * 6, "close": [1000.0] * 6}, index=idx)
    d = pd.Series([0, 1, 1, -1, 0, 0], index=idx, dtype=float)
    tr = cl.extract_trades(df, d, cost_mode="model", cost_bp=1.0, cost_abs=0.10)
    check("un trade extrait", len(tr) >= 1, f"{len(tr)}")
    if tr:
        # 1 pb de 1000 = 0,10 $ ; plus 0,10 $ fixe => 0,20 $ au total
        check("cout = 1 pb + 0,10 $ = 0,20 $ sur un prix de 1000",
              abs(tr[0].spread - 0.20) < 1e-9, f"{tr[0].spread:.4f}")
        # prix plat, donc le net vaut exactement moins le cout, soit -2 pb
        check("prix plat => net = -2 pb", abs(tr[0].net_bp + 2.0) < 1e-9,
              f"{tr[0].net_bp:.4f} bp")
    df4 = df.copy()
    for c in ("open", "high", "low", "close"):
        df4[c] = 4000.0
    tr4 = cl.extract_trades(df4, d, cost_mode="model", cost_bp=1.0, cost_abs=0.10)
    if tr4:
        # a 4000 : 1 pb = 0,40 $, plus 0,10 => 0,50 $, soit 1,25 pb
        check("le cout relatif baisse quand le prix monte (1,25 pb a 4000)",
              abs(tr4[0].net_bp + 1.25) < 1e-9, f"{tr4[0].net_bp:.4f} bp")


def main() -> int:
    print("=" * 72)
    print("VALIDATION DES CHARGEURS DE DONNEES LONGUES")
    print("=" * 72)
    for fn in (test_kaggle, test_histdata, test_report, test_prepare_script, test_cost_model):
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
