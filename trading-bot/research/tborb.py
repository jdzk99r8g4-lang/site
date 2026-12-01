"""
tborb - moteur de backtest pour la strategie intraday (cassure de range
d'ouverture de session), repliquant la logique de IntradayRange.mq5.

Pourquoi un moteur separe de tbcore : la strategie intraday sort sur un
OBJECTIF DE GAIN fixe, pas sur un stop ATR suiveur. Tordre le moteur de
tendance pour couvrir les deux aurait ete plus risque que d'en ecrire un
dedie, court et verifiable.

ARITHMETIQUE QUE CE MODULE DOIT REPRODUIRE
------------------------------------------
Sur MT5, un achat se fait a l'ASK mais son TP et son SL se comparent au BID.
Avec un objectif T et un stop -T, les barrieres vues depuis le bid sont donc
asymetriques : +T+spread pour gagner, -(T-spread) pour perdre.

Probleme de la ruine sans derive :   P(gain) = (T - spread) / (2 x T)
Esperance par trade :                E = T x (2p - 1) = -spread

Autrement dit, sur un marche sans avantage, on perd EXACTEMENT le spread par
trade, quel que soit l'objectif. C'est ce que test_orb.py verifie, et c'est ce
qui rend ce moteur falsifiable : s'il affiche mieux que -spread sur une
martingale, il est faux.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd


@dataclasses.dataclass
class OrbParams:
    """Memes noms que les inputs de IntradayRange.mq5."""

    session_starts: Tuple[str, ...] = ("08:00", "13:30")
    range_minutes: int = 15
    breakout_window: int = 120      # minutes apres le range pour accepter une cassure
    flat_at: str = "21:00"

    target_price: float = 5.0       # objectif en unites de prix
    stop_mult: float = 1.0          # stop = mult x objectif
    max_hold_minutes: int = 180

    min_target_spread_mult: float = 6.0
    lots: float = 0.01
    max_trades_per_day: int = 4
    daily_loss_stop: float = 25.0   # devise du compte ; 0 = inactif

    # Quand une bougie contient A LA FOIS le TP et le SL, on ne sait pas lequel
    # a ete touche en premier. On suppose le SL : c'est l'hypothese pessimiste,
    # et la seule honnete sans donnees tick.
    ambiguous_bar_is_loss: bool = True


@dataclasses.dataclass
class OrbTrade:
    session: str
    direction: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float
    exit_price: float
    lots: float
    pnl: float
    reason: str

    @property
    def hold_minutes(self) -> float:
        return (self.exit_time - self.entry_time).total_seconds() / 60.0


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


class OrbBacktest:
    """Backtest mono-instrument de la cassure de range d'ouverture.

    `df` : bougies M1 ou M5, colonnes open/high/low/close et optionnellement
    spread (en unites de prix). Les horodatages sont ceux du broker, donc les
    heures de session sont de l'heure SERVEUR, comme dans l'EA.

    `money_per_price_unit` : valeur, en devise du compte, d'une unite de prix
    pour 1 lot (taille de contrat). Sur XAUUSD c'est typiquement 100.
    """

    def __init__(
        self,
        df: pd.DataFrame,
        params: OrbParams,
        money_per_price_unit: float = 100.0,
        default_spread: float = 0.30,
        initial_equity: float = 100_000.0,
    ):
        self.df = df
        self.p = params
        self.mppu = money_per_price_unit
        self.default_spread = default_spread
        self.initial_equity = initial_equity

        self.trades: List[OrbTrade] = []
        self.equity = initial_equity
        self.rejections: Dict[str, int] = {}

        self._minute = df.index.hour * 60 + df.index.minute
        self._day = df.index.normalize()

    def _reject(self, key: str) -> None:
        self.rejections[key] = self.rejections.get(key, 0) + 1

    def _spread_at(self, i: int) -> float:
        if "spread" in self.df.columns:
            v = self.df["spread"].iloc[i]
            if not pd.isna(v):
                return float(v)
        return self.default_spread

    def run(self) -> "OrbBacktest":
        p = self.p
        df = self.df
        o = df["open"].to_numpy(float)
        h = df["high"].to_numpy(float)
        lo = df["low"].to_numpy(float)
        c = df["close"].to_numpy(float)
        minute = np.asarray(self._minute)
        day = self._day
        n = len(df)

        flat_min = _hhmm(p.flat_at)
        sessions = [(s, _hhmm(s)) for s in p.session_starts]

        # Ranges precalcules, une fois pour toutes.
        #
        # Correction de performance : calculer le range DANS la boucle
        # principale rendait le backtest quadratique (un masque sur toute la
        # serie a chaque bougie). Sur un an de bougies M1, soit ~370 000
        # barres, c'etait inutilisable. Ici c'est O(n) au total.
        ranges: Dict[Tuple[pd.Timestamp, str], Tuple[float, float]] = {}
        for name, start in sessions:
            mask = (minute >= start) & (minute < start + p.range_minutes)
            if not mask.any():
                continue
            sub = df.loc[mask]
            grp = sub.groupby(sub.index.normalize())
            hi_s = grp["high"].max()
            lo_s = grp["low"].min()
            for dd in hi_s.index:
                ranges[(dd, name)] = (float(hi_s.loc[dd]), float(lo_s.loc[dd]))

        i = 0
        cur_day = None
        trades_today = 0
        pnl_today = 0.0
        traded_session: set = set()

        while i < n - 1:
            d = day[i]
            if d != cur_day:
                cur_day = d
                trades_today = 0
                pnl_today = 0.0
                traded_session = set()

            m = minute[i]

            if m >= flat_min:
                i += 1
                continue
            if trades_today >= p.max_trades_per_day:
                i += 1
                continue
            if p.daily_loss_stop > 0 and pnl_today <= -p.daily_loss_stop:
                self._reject("stop_perte_journaliere")
                i += 1
                continue

            fired = False
            for name, start in sessions:
                if name in traded_session:
                    continue
                range_end = start + p.range_minutes
                if m < range_end or m > range_end + p.breakout_window:
                    continue

                # --- Range de la session, lu dans la table precalculee
                rng = ranges.get((d, name))
                if rng is None:
                    continue
                r_hi, r_lo = rng
                if not (r_hi > r_lo):
                    continue

                sp = self._spread_at(i)
                # Cassure detectee sur la CLOTURE de la bougie i ; entree a
                # l'ouverture de i+1. Meme discipline que le moteur de tendance.
                direction = 0
                if c[i] > r_hi:
                    direction = 1
                elif c[i] < r_lo:
                    direction = -1
                if direction == 0:
                    continue

                T = p.target_price
                if sp > 0 and T < p.min_target_spread_mult * sp:
                    self._reject("objectif_trop_petit_vs_spread")
                    traded_session.add(name)
                    continue

                tr, j = self._simulate(i + 1, direction, T, sp, name, o, h, lo,
                                       minute, day, d, flat_min)
                if tr is not None:
                    self.trades.append(tr)
                    self.equity += tr.pnl
                    pnl_today += tr.pnl
                    trades_today += 1
                    traded_session.add(name)
                    i = j
                    fired = True
                    break

            if not fired:
                i += 1

        return self

    def _simulate(self, start_idx, direction, T, sp, session,
                  o, h, lo, minute, day, d, flat_min):
        """Deroule une position depuis l'ouverture de la bougie start_idx.

        Barrieres exprimees dans la serie fournie (traitee comme le BID, ce que
        MT5 exporte) : voir l'arithmetique en tete de module.
        """
        p = self.p
        n = len(o)
        if start_idx >= n:
            return None, start_idx

        entry_bid_ref = o[start_idx]
        stop_dist = T * p.stop_mult

        if direction > 0:
            entry = entry_bid_ref + sp              # achat a l'ask
            up_barrier = entry_bid_ref + sp + T     # bid doit monter de T + spread
            dn_barrier = entry_bid_ref + sp - stop_dist
        else:
            entry = entry_bid_ref                   # vente au bid
            dn_barrier = entry_bid_ref - sp - T     # bid doit baisser de T + spread
            up_barrier = entry_bid_ref - sp + stop_dist

        entry_time = self.df.index[start_idx]

        for j in range(start_idx, n):
            if day[j] != d:
                break
            held = (self.df.index[j] - entry_time).total_seconds() / 60.0

            hit_up = h[j] >= up_barrier
            hit_dn = lo[j] <= dn_barrier

            if hit_up and hit_dn:
                # Bougie ambigue : hypothese pessimiste.
                win = not p.ambiguous_bar_is_loss
            elif hit_up:
                win = direction > 0
            elif hit_dn:
                win = direction < 0
            else:
                if held >= p.max_hold_minutes or minute[j] >= flat_min:
                    exit_px = self.df["close"].iloc[j]
                    exit_px = exit_px - sp if direction < 0 else exit_px
                    pnl = (exit_px - entry) * direction * p.lots * self.mppu
                    why = "delai_max" if held >= p.max_hold_minutes else "mise_a_plat"
                    return OrbTrade(session, direction, entry_time, self.df.index[j],
                                    entry, float(exit_px), p.lots, pnl, why), j
                continue

            gain = T if win else -stop_dist
            pnl = gain * p.lots * self.mppu
            exit_px = entry + gain * direction
            return OrbTrade(session, direction, entry_time, self.df.index[j],
                            entry, float(exit_px), p.lots, pnl,
                            "objectif" if win else "stop"), j

        # Fin de journee atteinte sans resolution
        j = min(n - 1, start_idx)
        exit_px = self.df["close"].iloc[j]
        pnl = (exit_px - entry) * direction * p.lots * self.mppu
        return OrbTrade(session, direction, entry_time, self.df.index[j],
                        entry, float(exit_px), p.lots, pnl, "fin_de_journee"), j


def orb_metrics(bt: OrbBacktest) -> Dict[str, float]:
    tr = bt.trades
    out: Dict[str, float] = {"nb_trades": float(len(tr))}
    if not tr:
        return out

    pnls = np.array([t.pnl for t in tr])
    wins = pnls > 0
    days = len(set(t.entry_time.normalize() for t in tr))

    out["pnl_total"] = float(pnls.sum())
    out["pnl_moyen_par_trade"] = float(pnls.mean())
    out["taux_reussite_pct"] = 100.0 * float(wins.mean())
    out["trades_par_jour"] = len(tr) / max(days, 1)
    out["duree_moyenne_min"] = float(np.mean([t.hold_minutes for t in tr]))
    gl = -pnls[~wins].sum()
    out["profit_factor"] = float(pnls[wins].sum() / gl) if gl > 1e-12 else float("inf")

    eq = bt.initial_equity + np.cumsum(pnls)
    peak = np.maximum.accumulate(eq)
    out["max_drawdown_money"] = float((eq - peak).min())
    return out


def orb_trades_frame(bt: OrbBacktest) -> pd.DataFrame:
    if not bt.trades:
        return pd.DataFrame()
    return pd.DataFrame([{
        "session": t.session,
        "sens": "LONG" if t.direction > 0 else "SHORT",
        "entree": t.entry_time,
        "sortie": t.exit_time,
        "prix_entree": t.entry_price,
        "prix_sortie": t.exit_price,
        "pnl": t.pnl,
        "minutes": t.hold_minutes,
        "motif": t.reason,
    } for t in bt.trades])
