"""
classics.py - test des 5 strategies classiques sur XAUUSD.

Regles figees dans docs/PREREG_CLASSIQUES.md, commit 06423b7, AVANT tout calcul.
Ce module ne fait qu'appliquer ces regles : il n'en invente aucune et n'offre
aucune variante qui permettrait de chercher la version flatteuse.

DISCIPLINE ANTI-LOOK-AHEAD
--------------------------
Les indicateurs d'une bougie i n'utilisent que les bougies <= i. La position
voulue est decidee a la CLOTURE de i, et prise a l'OUVERTURE de i+1. Une
position ouverte a l'ouverture de i+1 et fermee a l'ouverture de j+1 n'a donc
jamais utilise un prix inconnu au moment de la decision.

COUT
----
Un spread par position (achat a l'ask, revente au bid), preleve au prix
d'entree. Sur une martingale, l'esperance par trade doit donc valoir exactement
moins le spread : c'est ce que test_classics.py verifie.
"""

from __future__ import annotations

import dataclasses
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Resampling
# ---------------------------------------------------------------------------

TIMEFRAMES = {"M5": "5min", "M15": "15min", "H1": "1h"}


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Agrege des bougies M1 vers une unite de temps superieure."""
    if tf not in TIMEFRAMES:
        raise ValueError(f"unite de temps inconnue : {tf!r} (connues : {list(TIMEFRAMES)})")
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    if "spread" in df.columns:
        agg["spread"] = "median"
    out = df.resample(TIMEFRAMES[tf]).agg(agg).dropna(subset=["open", "high", "low", "close"])
    return out


# ---------------------------------------------------------------------------
# Indicateurs
# ---------------------------------------------------------------------------


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    out = s.ewm(span=n, adjust=False).mean()
    out.iloc[: n - 1] = np.nan     # pas de valeur avant d'avoir vu n bougies
    return out


def rsi_wilder(s: pd.Series, n: int = 14) -> pd.Series:
    """RSI au lissage de Wilder.

    Wilder initialise par une moyenne simple des n premieres variations ;
    ewm(alpha=1/n, adjust=False) en est l'equivalent apres convergence. L'ecart
    ne porte que sur les premieres bougies, qui sont de toute facon ecartees.
    """
    d = s.diff()
    gain = d.clip(lower=0.0)
    loss = (-d).clip(lower=0.0)
    ag = gain.ewm(alpha=1.0 / n, adjust=False).mean()
    al = loss.ewm(alpha=1.0 / n, adjust=False).mean()
    rs = ag / al.replace(0.0, np.nan)
    out = 100.0 - 100.0 / (1.0 + rs)
    out[al == 0.0] = 100.0
    out[(ag == 0.0) & (al > 0.0)] = 0.0
    out.iloc[: n] = np.nan
    return out


# ---------------------------------------------------------------------------
# Les 5 strategies : chacune renvoie la position VOULUE decidee a la cloture
# ---------------------------------------------------------------------------


def s1_golden_cross(df: pd.DataFrame) -> pd.Series:
    """SMA50 au-dessus de SMA200 -> achat, en dessous -> vente. Toujours en position.

    « Croisement a la hausse puis on garde jusqu'au croisement a la baisse »
    equivaut exactement a « acheteur tant que SMA50 > SMA200 ».
    """
    f, s = sma(df["close"], 50), sma(df["close"], 200)
    d = pd.Series(np.nan, index=df.index)
    d[f > s] = 1.0
    d[f < s] = -1.0
    return d


def s2_ema_crossover(df: pd.DataFrame) -> pd.Series:
    """EMA12 / EMA26 (convention MACD). Toujours en position."""
    f, s = ema(df["close"], 12), ema(df["close"], 26)
    d = pd.Series(np.nan, index=df.index)
    d[f > s] = 1.0
    d[f < s] = -1.0
    return d


def s3_ema200_bounce(df: pd.DataFrame) -> pd.Series:
    """Rebond sur l'EMA200. Une position a la fois, sortie quand la cloture
    traverse l'EMA contre la position."""
    e = ema(df["close"], 200).to_numpy()
    lo, hi, c = df["low"].to_numpy(), df["high"].to_numpy(), df["close"].to_numpy()
    n = len(df)
    out = np.zeros(n)
    pos = 0.0
    for i in range(n):
        if np.isnan(e[i]):
            out[i] = 0.0
            continue
        if pos > 0 and c[i] < e[i]:
            pos = 0.0
        elif pos < 0 and c[i] > e[i]:
            pos = 0.0
        if pos == 0.0:
            if lo[i] <= e[i] and c[i] > e[i]:
                pos = 1.0
            elif hi[i] >= e[i] and c[i] < e[i]:
                pos = -1.0
        out[i] = pos
    return pd.Series(out, index=df.index)


def s4_breakout20(df: pd.DataFrame) -> pd.Series:
    """Cloture au-dela du plus haut/bas des 20 bougies precedentes.
    Toujours en position, on retourne a chaque cassure opposee."""
    hh = df["high"].rolling(20, min_periods=20).max().shift(1)
    ll = df["low"].rolling(20, min_periods=20).min().shift(1)
    sig = pd.Series(np.nan, index=df.index)
    sig[df["close"] > hh] = 1.0
    sig[df["close"] < ll] = -1.0
    return sig.ffill()


def s5_rsi_30_70(df: pd.DataFrame) -> pd.Series:
    """RSI(14) franchit 30 a la baisse -> achat ; 70 a la hausse -> vente.
    Sortie quand le RSI retraverse 50."""
    r = rsi_wilder(df["close"], 14).to_numpy()
    n = len(r)
    out = np.zeros(n)
    pos = 0.0
    for i in range(1, n):
        if np.isnan(r[i]) or np.isnan(r[i - 1]):
            out[i] = 0.0
            continue
        if pos > 0 and r[i - 1] <= 50.0 < r[i]:
            pos = 0.0
        elif pos < 0 and r[i - 1] >= 50.0 > r[i]:
            pos = 0.0
        if pos == 0.0:
            if r[i - 1] >= 30.0 > r[i]:
                pos = 1.0
            elif r[i - 1] <= 70.0 < r[i]:
                pos = -1.0
        out[i] = pos
    return pd.Series(out, index=df.index)


STRATEGIES: Dict[str, Tuple[str, Callable[[pd.DataFrame], pd.Series]]] = {
    "S1": ("Golden Cross (SMA 50/200)", s1_golden_cross),
    "S2": ("EMA Crossover (12/26)", s2_ema_crossover),
    "S3": ("200 EMA Bounce", s3_ema200_bounce),
    "S4": ("20-Candle Breakout", s4_breakout20),
    "S5": ("RSI 30/70 (Wilder 14)", s5_rsi_30_70),
}


# ---------------------------------------------------------------------------
# Extraction des trades
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class CTrade:
    direction: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float
    exit_price: float
    spread: float      # cout total de l'aller-retour, en unites de prix
    bars: int

    @property
    def gross_bp(self) -> float:
        return 1e4 * self.direction * (self.exit_price - self.entry_price) / self.entry_price

    @property
    def net_bp(self) -> float:
        return 1e4 * (self.direction * (self.exit_price - self.entry_price)
                      - self.spread) / self.entry_price


def extract_trades(df: pd.DataFrame, desired: pd.Series,
                   spread_mult: float = 1.0,
                   default_spread: float = 0.16,
                   cost_mode: str = "spread",
                   cost_bp: float = 1.0,
                   cost_abs: float = 0.10) -> List[CTrade]:
    """Transforme une suite de positions voulues en trades executes.

    La position voulue a la cloture de i est prise a l'OUVERTURE de i+1 ; la
    sortie se fait a l'ouverture de j+1, ou j est la premiere bougie dont la
    position voulue differe. Aucun prix futur n'est utilise pour decider.

    Deux modeles de cout :
      cost_mode="spread" : utilise la colonne spread du CSV (export MT5).
      cost_mode="model"  : cout_bp points de base du prix + cout_abs en devise.
                           C'est le modele de SPEC.md (1 pb + 0,10 $), le seul
                           possible sur Kaggle et HistData, qui ne fournissent
                           PAS de spread. Sa partie proportionnelle est
                           indispensable : un cout fixe en dollars pese deux
                           fois plus lourd sur un or a 1 100 $ (2015) que sur un
                           or a 4 000 $ (2026).
    """
    if cost_mode not in ("spread", "model"):
        raise ValueError(f"cost_mode inconnu : {cost_mode!r}")

    d = desired.fillna(0.0).to_numpy()
    o = df["open"].to_numpy(float)
    if cost_mode == "model":
        sp = (cost_bp / 1e4) * o + cost_abs
    else:
        sp = (df["spread"].to_numpy(float) if "spread" in df.columns
              else np.full(len(df), default_spread))
        sp = np.where(np.isnan(sp), default_spread, sp)
    sp = sp * spread_mult
    idx = df.index
    n = len(df)

    trades: List[CTrade] = []
    i = 0
    while i < n - 1:
        v = d[i]
        if v == 0.0:
            i += 1
            continue
        if i > 0 and d[i - 1] == v:      # deja en position, pas une nouvelle entree
            i += 1
            continue
        j = i + 1
        while j < n and d[j] == v:
            j += 1
        # entree a l'ouverture de i+1, sortie a l'ouverture de j+1 (ou la derniere)
        e_i = i + 1
        x_i = min(j + 1, n - 1)
        if e_i >= n or x_i <= e_i:
            i = j
            continue
        trades.append(CTrade(int(v), idx[e_i], idx[x_i], float(o[e_i]), float(o[x_i]),
                             float(sp[e_i]), x_i - e_i))
        i = j
    return trades


# ---------------------------------------------------------------------------
# Statistiques
# ---------------------------------------------------------------------------


def bootstrap_ci(x: np.ndarray, level: float, n: int = 20000, seed: int = 20261204):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    m = x[idx].mean(axis=1)
    a = (100.0 - level) / 2.0
    return float(np.percentile(m, a)), float(np.percentile(m, 100.0 - a))


def summarize(trades: List[CTrade], level_corrected: float = 99.67) -> dict:
    if not trades:
        return {"n": 0}
    net = np.array([t.net_bp for t in trades])
    gross = np.array([t.gross_bp for t in trades])
    longs = np.array([t.net_bp for t in trades if t.direction > 0])
    shorts = np.array([t.net_bp for t in trades if t.direction < 0])

    lo95, hi95 = bootstrap_ci(net, 95.0)
    loB, hiB = bootstrap_ci(net, level_corrected)
    return {
        "n": len(trades),
        "net_bp": float(net.mean()),
        "gross_bp": float(gross.mean()),
        "ci95": (lo95, hi95),
        "ciB": (loB, hiB),
        "win_pct": 100.0 * float((net > 0).mean()),
        "n_long": len(longs),
        "n_short": len(shorts),
        "net_long": float(longs.mean()) if len(longs) else float("nan"),
        "net_short": float(shorts.mean()) if len(shorts) else float("nan"),
        "bars": float(np.mean([t.bars for t in trades])),
        "total_net_pct": float(np.sum(net) / 100.0),   # bp -> % (composition ignoree)
    }
