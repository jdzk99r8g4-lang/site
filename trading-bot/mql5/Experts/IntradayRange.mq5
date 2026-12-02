//+------------------------------------------------------------------+
//|                                                IntradayRange.mq5 |
//|                                                                  |
//|  Scalping intraday sur cassure de range d'ouverture de session.  |
//|  Concu pour XAUUSD, 2 a 5 trades par jour, sortie sur objectif   |
//|  de gain. Toujours plat le soir : ni swap, ni gap de week-end.   |
//|                                                                  |
//|  Specification et arithmetique : docs/INTRADAY.md                |
//|                                                                  |
//|  ARITHMETIQUE QUI GOUVERNE TOUT CE FICHIER (mesure du projet) :  |
//|  avec un objectif T et un stop -T, le spread rend les barrieres  |
//|  asymetriques, car le TP et le SL se comparent au BID alors que  |
//|  l'achat se fait a l'ASK. Taux de reussite au hasard :           |
//|        P(gain) = (T - spread) / (2 x T)                          |
//|  Il faut donc battre le hasard de (50% - P) points juste pour    |
//|  couvrir le spread :                                             |
//|        T = 1 x spread  ->  0%  de reussite : impossible          |
//|        T = 3 x spread  ->  33% : 17 points a trouver             |
//|        T = 8 x spread  ->  44% :  6 points a trouver             |
//|        T = 20 x spread ->  48% :  2 points a trouver             |
//|  D'ou InpMinTargetSpreadMult : sous ce rapport, l'EA refuse.     |
//+------------------------------------------------------------------+
#property copyright "Bot de trading - scalping intraday"
#property version   "1.00"
#property description "Cassure de range d'ouverture de session, objectif de gain, plat le soir."
#property description "Concu pour XAUUSD. A tester en DEMO. Lire docs/INTRADAY.md."

#include <Trade\Trade.mqh>

//--- Instrument -------------------------------------------------------
input group "=== Instrument ==="
input string  InpSymbol          = "";      // Symbole (vide = celui du graphique)

//--- Sessions ---------------------------------------------------------
input group "=== Sessions (HEURE DU SERVEUR, pas la tienne) ==="
input string  InpSessionStarts   = "08:00,13:30"; // Debuts de session a surveiller
input int     InpRangeMinutes    = 15;      // Duree du range a mesurer apres l'ouverture
input int     InpBreakoutWindow  = 120;     // Minutes apres le range pour accepter une cassure
input string  InpFlatAtTime      = "21:00"; // Tout fermer a cette heure (plat le soir)

//--- Objectif et stop -------------------------------------------------
input group "=== Objectif et stop ==="
// Defauts REGLES SUR DONNEES REELLES (export MT5 XAUUSD M1, aout-dec 2026,
// 99 939 bougies, spread median mesure 0,16 $). Voir docs/INTRADAY.md section 6.
//
// Le mode PRIX est le defaut : il est invariant a la taille de position, alors
// qu'un objectif en argent retrecit le mouvement requis quand le volume monte,
// et detruit le rapport objectif/spread.
//
// Objectif 3,00 $ : choisi au CENTRE de la zone positive mesuree (2 $ a 8 $),
// pas sur son maximum. Prendre le maximum d'un balayage, c'est choisir le
// bruit le plus flatteur. A 3 $, la detention mediane mesuree est de 7 min.
input bool    InpTargetInMoney   = false;   // true: objectif en devise du compte ; false: en prix
input double  InpTargetMoney     = 3.0;     // Objectif par trade (devise du compte)
input double  InpTargetPrice     = 3.0;     // Objectif par trade (unites de prix)
input double  InpStopMult        = 1.0;     // Stop = mult x objectif (1.0 = symetrique)
input int     InpMaxHoldMinutes  = 90;      // Fermeture d'office passe ce delai

//--- Garde-fous de cout -----------------------------------------------
input group "=== Garde-fous de cout ==="
input double  InpMinTargetSpreadMult = 6.0; // Refus si objectif < mult x spread
// Mesure sur l'export reel : spread median 0,16 $, p90 0,29 $, p99 0,46 $,
// max 2,61 $. Un plafond a 0,60 $ laisse donc passer plus de 99% des bougies
// tout en bloquant les pics, ou le rapport objectif/spread s'effondre.
input double  InpMaxSpreadAbs        = 0.60; // Refus si spread > cette valeur (0 = inactif)

//--- Taille et limites ------------------------------------------------
input group "=== Taille et limites ==="
input double  InpLots            = 0.01;    // Volume fixe par trade
input int     InpMaxTradesPerDay = 4;       // Nombre max de trades par jour
input double  InpDailyLossStop   = 25.0;    // Arret de la journee apres cette perte cumulee
input double  InpMaxDrawdownStop = 20.0;    // Arret total sous ce recul depuis le pic (%)

//--- Execution --------------------------------------------------------
input group "=== Execution ==="
input ulong   InpMagic           = 20261201; // Magic number (isole cet EA)
input ulong   InpSlippagePoints  = 30;       // Deviation max (points)
input bool    InpVerbose         = true;     // Journalisation detaillee

//+------------------------------------------------------------------+
//| Etat                                                             |
//+------------------------------------------------------------------+
struct Session
{
   int      start_minute;   // minutes depuis minuit, heure serveur
   datetime traded_day;     // jour ou cette session a deja produit un trade
};

string    g_symbol = "";
int       g_digits = 0;
double    g_point  = 0.0;
Session   g_sessions[];
int       g_nsessions = 0;
int       g_flat_minute = 0;

CTrade    g_trade;

// Compteurs journaliers
datetime  g_day          = 0;
int        g_trades_today = 0;
double    g_pnl_today     = 0.0;
double    g_day_start_eq  = 0.0;

string    g_gvPeak = "";
bool      g_halted = false;

//+------------------------------------------------------------------+
//| Utilitaires                                                      |
//+------------------------------------------------------------------+
void Log(const string m)       { if(InpVerbose) Print(m); }
void LogAlways(const string m) { Print(m); }

//--- "HH:MM" -> minutes depuis minuit ; -1 si invalide
int ParseHHMM(const string s)
{
   string parts[];
   if(StringSplit(s, StringGetCharacter(":", 0), parts) != 2) return -1;
   string h = parts[0], m = parts[1];
   StringTrimLeft(h); StringTrimRight(h);
   StringTrimLeft(m); StringTrimRight(m);
   int hh = (int)StringToInteger(h), mm = (int)StringToInteger(m);
   if(hh < 0 || hh > 23 || mm < 0 || mm > 59) return -1;
   return hh * 60 + mm;
}

int ServerMinuteOfDay(const datetime t)
{
   MqlDateTime dt;
   TimeToStruct(t, dt);
   return dt.hour * 60 + dt.min;
}

datetime DayStamp(const datetime t)
{
   MqlDateTime dt;
   TimeToStruct(t, dt);
   dt.hour = 0; dt.min = 0; dt.sec = 0;
   return StructToTime(dt);
}

//--- Valeur, en devise du compte, d'une unite de prix pour InpLots
double MoneyPerPriceUnit()
{
   double tickSize = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tickSize <= 0.0) tickSize = g_point;
   if(tickSize <= 0.0) return 0.0;

   double tickVal = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_VALUE_LOSS);
   if(tickVal <= 0.0) tickVal = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickVal <= 0.0) return 0.0;

   return (tickVal / tickSize) * InpLots;
}

//--- Distance de prix correspondant a l'objectif demande
double TargetPriceDistance()
{
   if(!InpTargetInMoney) return InpTargetPrice;
   double mppu = MoneyPerPriceUnit();
   if(mppu <= 0.0) return 0.0;
   return InpTargetMoney / mppu;
}

//+------------------------------------------------------------------+
//| Initialisation                                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   g_symbol = (StringLen(InpSymbol) > 0) ? InpSymbol : _Symbol;
   if(!SymbolSelect(g_symbol, true))
   {
      LogAlways("ERREUR: symbole introuvable chez le broker : " + g_symbol);
      return INIT_FAILED;
   }
   g_digits = (int)SymbolInfoInteger(g_symbol, SYMBOL_DIGITS);
   g_point  = SymbolInfoDouble(g_symbol, SYMBOL_POINT);

   if(InpLots <= 0.0)
   {
      LogAlways("ERREUR: InpLots doit etre > 0.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpRangeMinutes < 1 || InpBreakoutWindow < 1)
   {
      LogAlways("ERREUR: InpRangeMinutes et InpBreakoutWindow doivent etre >= 1.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpStopMult <= 0.0)
   {
      LogAlways("ERREUR: InpStopMult doit etre > 0.");
      return INIT_PARAMETERS_INCORRECT;
   }

   // --- Volume autorise par le broker
   double vmin = SymbolInfoDouble(g_symbol, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(g_symbol, SYMBOL_VOLUME_MAX);
   if(InpLots < vmin - 1e-12 || InpLots > vmax + 1e-12)
   {
      LogAlways(StringFormat("ERREUR: InpLots=%.4f hors des bornes du broker [%.4f ; %.4f].",
                             InpLots, vmin, vmax));
      return INIT_PARAMETERS_INCORRECT;
   }

   // --- Sessions
   string starts[];
   int n = StringSplit(InpSessionStarts, StringGetCharacter(",", 0), starts);
   if(n <= 0)
   {
      LogAlways("ERREUR: InpSessionStarts est vide.");
      return INIT_PARAMETERS_INCORRECT;
   }
   ArrayResize(g_sessions, n);
   g_nsessions = 0;
   for(int i = 0; i < n; i++)
   {
      int m = ParseHHMM(starts[i]);
      if(m < 0)
      {
         LogAlways("ERREUR: heure de session invalide (format attendu HH:MM) : " + starts[i]);
         return INIT_PARAMETERS_INCORRECT;
      }
      Session s;
      s.start_minute = m;
      s.traded_day   = 0;
      g_sessions[g_nsessions] = s;
      g_nsessions++;
   }
   ArrayResize(g_sessions, g_nsessions);

   g_flat_minute = ParseHHMM(InpFlatAtTime);
   if(g_flat_minute < 0)
   {
      LogAlways("ERREUR: InpFlatAtTime invalide (format attendu HH:MM) : " + InpFlatAtTime);
      return INIT_PARAMETERS_INCORRECT;
   }

   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(InpSlippagePoints);

   g_gvPeak = "IR_" + IntegerToString((long)InpMagic) + "_peakEq";
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   if(!GlobalVariableCheck(g_gvPeak)) GlobalVariableSet(g_gvPeak, eq);

   EventSetTimer(5);

   // --- Rapport d'initialisation : rendre l'arithmetique VISIBLE
   double tgt  = TargetPriceDistance();
   double mppu = MoneyPerPriceUnit();
   double spread = SymbolInfoDouble(g_symbol, SYMBOL_ASK) - SymbolInfoDouble(g_symbol, SYMBOL_BID);

   LogAlways("=== IntradayRange initialise ===");
   LogAlways("Symbole                 : " + g_symbol);
   LogAlways("Volume par trade        : " + DoubleToString(InpLots, 2) + " lot");
   LogAlways("Objectif                : " + DoubleToString(tgt, g_digits) + " en prix  = "
             + DoubleToString(tgt * mppu, 2) + " " + AccountInfoString(ACCOUNT_CURRENCY));
   LogAlways("Stop                    : " + DoubleToString(tgt * InpStopMult, g_digits) + " en prix  = "
             + DoubleToString(tgt * InpStopMult * mppu, 2) + " " + AccountInfoString(ACCOUNT_CURRENCY));
   if(spread > 0.0 && tgt > 0.0)
   {
      double ratio = tgt / spread;
      double p_hasard = 100.0 * (tgt - spread) / (2.0 * tgt);
      LogAlways("Spread actuel           : " + DoubleToString(spread, g_digits)
                + "  => objectif = " + DoubleToString(ratio, 1) + " x spread");
      LogAlways("Taux de reussite au hasard : " + DoubleToString(p_hasard, 1)
                + "%  => il faut battre le hasard de " + DoubleToString(50.0 - p_hasard, 1)
                + " points pour seulement couvrir le spread.");
      if(ratio < InpMinTargetSpreadMult)
         LogAlways("ATTENTION: rapport objectif/spread sous le seuil InpMinTargetSpreadMult ("
                   + DoubleToString(InpMinTargetSpreadMult, 1)
                   + "). L'EA refusera d'entrer tant que ce sera le cas.");
   }
   string sess = "";
   for(int i = 0; i < g_nsessions; i++)
      sess += StringFormat("%02d:%02d ", g_sessions[i].start_minute / 60, g_sessions[i].start_minute % 60);
   LogAlways("Sessions (heure serveur): " + sess + " | range " + IntegerToString(InpRangeMinutes)
             + " min | plat a " + InpFlatAtTime);
   LogAlways("Heure serveur actuelle  : " + TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES));
   LogAlways("Si cette heure ne correspond pas a ce que tu crois, les sessions sont decalees.");

   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) { EventKillTimer(); }
void OnTick()  { Process(); }
void OnTimer() { Process(); }

//+------------------------------------------------------------------+
//| Position de cet EA                                               |
//+------------------------------------------------------------------+
bool FindOwnPosition(ulong &ticket)
{
   ticket = 0;
   int total = PositionsTotal();
   for(int i = 0; i < total; i++)
   {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(!PositionSelectByTicket(t)) continue;
      if((ulong)PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != g_symbol) continue;
      ticket = t;
      return true;
   }
   return false;
}

//--- PnL realise aujourd'hui par cet EA, depuis l'historique des deals
double RealizedPnLToday()
{
   datetime from = DayStamp(TimeCurrent());
   if(!HistorySelect(from, TimeCurrent() + 60)) return 0.0;

   double sum = 0.0;
   int deals = HistoryDealsTotal();
   for(int i = 0; i < deals; i++)
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      if((ulong)HistoryDealGetInteger(d, DEAL_MAGIC) != InpMagic) continue;
      if(HistoryDealGetString(d, DEAL_SYMBOL) != g_symbol) continue;
      long entry = HistoryDealGetInteger(d, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_INOUT) continue;
      sum += HistoryDealGetDouble(d, DEAL_PROFIT)
           + HistoryDealGetDouble(d, DEAL_SWAP)
           + HistoryDealGetDouble(d, DEAL_COMMISSION);
   }
   return sum;
}

//--- Nombre de trades ouverts aujourd'hui par cet EA
int TradesOpenedToday()
{
   datetime from = DayStamp(TimeCurrent());
   if(!HistorySelect(from, TimeCurrent() + 60)) return 0;

   int count = 0;
   int deals = HistoryDealsTotal();
   for(int i = 0; i < deals; i++)
   {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      if((ulong)HistoryDealGetInteger(d, DEAL_MAGIC) != InpMagic) continue;
      if(HistoryDealGetString(d, DEAL_SYMBOL) != g_symbol) continue;
      if(HistoryDealGetInteger(d, DEAL_ENTRY) != DEAL_ENTRY_IN) continue;
      count++;
   }
   return count;
}

//+------------------------------------------------------------------+
//| Bascule de journee                                               |
//+------------------------------------------------------------------+
void RollDay()
{
   datetime today = DayStamp(TimeCurrent());
   if(today == g_day) return;

   g_day          = today;
   g_day_start_eq = AccountInfoDouble(ACCOUNT_EQUITY);
   // On relit l'historique plutot que de se fier a un compteur en memoire :
   // l'EA retrouve ainsi son etat apres un redemarrage du terminal.
   g_trades_today = TradesOpenedToday();
   g_pnl_today    = RealizedPnLToday();
   Log("Nouvelle journee. Trades deja ouverts aujourd'hui : "
       + IntegerToString(g_trades_today) + ", PnL realise : " + DoubleToString(g_pnl_today, 2));
}

//+------------------------------------------------------------------+
//| Range d'une session : extremes des bougies M1 de la fenetre      |
//+------------------------------------------------------------------+
bool SessionRange(const int start_minute, double &hi, double &lo)
{
   hi = 0.0; lo = 0.0;

   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   dt.hour = start_minute / 60;
   dt.min  = start_minute % 60;
   dt.sec  = 0;
   datetime from = StructToTime(dt);
   datetime to   = from + InpRangeMinutes * 60 - 1;

   double highs[], lows[];
   int gh = CopyHigh(g_symbol, PERIOD_M1, from, to, highs);
   int gl = CopyLow(g_symbol, PERIOD_M1, from, to, lows);
   if(gh <= 0 || gl <= 0 || gh != gl) return false;

   int ih = ArrayMaximum(highs);
   int il = ArrayMinimum(lows);
   if(ih < 0 || il < 0) return false;

   hi = highs[ih];
   lo = lows[il];
   return (hi > lo);
}

//+------------------------------------------------------------------+
//| Gestion de la position ouverte                                   |
//+------------------------------------------------------------------+
void ManagePosition(const ulong ticket)
{
   if(!PositionSelectByTicket(ticket)) return;

   datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
   int held = (int)((TimeCurrent() - opened) / 60);
   int now  = ServerMinuteOfDay(TimeCurrent());

   string why = "";
   if(held >= InpMaxHoldMinutes)
      why = "delai max atteint (" + IntegerToString(held) + " min)";
   else if(now >= g_flat_minute)
      why = "heure de mise a plat (" + InpFlatAtTime + ")";

   if(StringLen(why) == 0) return;

   g_trade.SetTypeFillingBySymbol(g_symbol);
   if(g_trade.PositionClose(ticket, InpSlippagePoints))
      LogAlways("Fermeture : " + why);
   else
      LogAlways("ECHEC fermeture (" + why + "), retcode="
                + IntegerToString((int)g_trade.ResultRetcode()));
}

//+------------------------------------------------------------------+
//| Tentative d'entree sur cassure de range                          |
//+------------------------------------------------------------------+
void TryBreakout(const int idx)
{
   int now = ServerMinuteOfDay(TimeCurrent());
   int rangeEnd = g_sessions[idx].start_minute + InpRangeMinutes;

   // Fenetre valide : le range est fini, la fenetre de cassure court encore,
   // et on reste avant l'heure de mise a plat.
   if(now < rangeEnd) return;
   if(now > rangeEnd + InpBreakoutWindow) return;
   if(now >= g_flat_minute) return;
   if(g_sessions[idx].traded_day == g_day) return;   // une seule entree par session

   double hi, lo;
   if(!SessionRange(g_sessions[idx].start_minute, hi, lo)) return;

   double ask = SymbolInfoDouble(g_symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(g_symbol, SYMBOL_BID);
   if(ask <= 0.0 || bid <= 0.0) return;
   double spread = ask - bid;

   int dir = 0;
   if(bid > hi) dir = 1;
   else if(ask < lo) dir = -1;
   if(dir == 0) return;

   // --- Garde-fous de cout. C'est ici que vit l'arithmetique de l'en-tete.
   double tgt = TargetPriceDistance();
   if(tgt <= 0.0)
   {
      LogAlways("Entree refusee : objectif en prix indeterminable (valeur du tick indisponible).");
      return;
   }
   if(InpMaxSpreadAbs > 0.0 && spread > InpMaxSpreadAbs)
   {
      Log("Entree refusee : spread " + DoubleToString(spread, g_digits)
          + " > InpMaxSpreadAbs " + DoubleToString(InpMaxSpreadAbs, g_digits));
      return;
   }
   if(spread > 0.0 && tgt < InpMinTargetSpreadMult * spread)
   {
      double p = 100.0 * (tgt - spread) / (2.0 * tgt);
      LogAlways("Entree REFUSEE : objectif " + DoubleToString(tgt, g_digits)
                + " = " + DoubleToString(tgt / spread, 1) + " x le spread, sous le seuil de "
                + DoubleToString(InpMinTargetSpreadMult, 1) + ". Au hasard le taux de reussite "
                + "serait de " + DoubleToString(p, 1) + "%, il faudrait battre le hasard de "
                + DoubleToString(50.0 - p, 1) + " points. Augmente l'objectif ou le volume.");
      return;
   }

   // --- Niveaux. Le TP et le SL se comparent au BID pour un achat, a l'ASK
   //     pour une vente : on les place par rapport au prix d'entree, et c'est
   //     le spread qui cree l'asymetrie decrite en en-tete.
   double entry = (dir == 1) ? ask : bid;
   double stopDist = tgt * InpStopMult;

   double tp = (dir == 1) ? entry + tgt      : entry - tgt;
   double sl = (dir == 1) ? entry - stopDist : entry + stopDist;

   long   stopsLvl = SymbolInfoInteger(g_symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double minDist  = (double)stopsLvl * g_point;
   if(stopDist < minDist || tgt < minDist)
   {
      LogAlways("Entree refusee : objectif ou stop sous la distance minimale du broker ("
                + DoubleToString(minDist, g_digits) + ").");
      return;
   }

   tp = NormalizeDouble(tp, g_digits);
   sl = NormalizeDouble(sl, g_digits);

   // --- Marge
   double margin = 0.0;
   ENUM_ORDER_TYPE ot = (dir == 1) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(OrderCalcMargin(ot, g_symbol, InpLots, entry, margin))
   {
      if(margin > AccountInfoDouble(ACCOUNT_MARGIN_FREE) * 0.5)
      {
         LogAlways("Entree refusee : marge requise " + DoubleToString(margin, 2)
                   + " > 50% de la marge libre.");
         return;
      }
   }

   g_trade.SetTypeFillingBySymbol(g_symbol);
   string cmt = StringFormat("IR-%02d%02d-%s", g_sessions[idx].start_minute / 60,
                             g_sessions[idx].start_minute % 60, (dir == 1 ? "L" : "S"));

   bool ok = (dir == 1)
           ? g_trade.Buy(InpLots, g_symbol, 0.0, sl, tp, cmt)
           : g_trade.Sell(InpLots, g_symbol, 0.0, sl, tp, cmt);

   if(ok)
   {
      g_sessions[idx].traded_day = g_day;
      g_trades_today++;
      double mppu = MoneyPerPriceUnit();
      LogAlways("ENTREE " + (dir == 1 ? "LONG" : "SHORT")
                + " session " + StringFormat("%02d:%02d", g_sessions[idx].start_minute / 60,
                                             g_sessions[idx].start_minute % 60)
                + " | range " + DoubleToString(lo, g_digits) + "-" + DoubleToString(hi, g_digits)
                + " | entree " + DoubleToString(entry, g_digits)
                + " | TP " + DoubleToString(tp, g_digits) + " (" + DoubleToString(tgt * mppu, 2) + ")"
                + " | SL " + DoubleToString(sl, g_digits) + " (" + DoubleToString(stopDist * mppu, 2) + ")"
                + " | spread " + DoubleToString(spread, g_digits));
   }
   else
   {
      LogAlways("ECHEC entree " + (dir == 1 ? "LONG" : "SHORT") + ", retcode="
                + IntegerToString((int)g_trade.ResultRetcode())
                + " (" + g_trade.ResultRetcodeDescription() + ")");
   }
}

//+------------------------------------------------------------------+
//| Boucle principale                                                |
//+------------------------------------------------------------------+
void Process()
{
   RollDay();

   // --- Le symbole est-il negociable, et la cotation est-elle fraiche ?
   long tradeMode = SymbolInfoInteger(g_symbol, SYMBOL_TRADE_MODE);

   ulong ticket = 0;
   bool hasPos = FindOwnPosition(ticket);

   if(hasPos)
   {
      ManagePosition(ticket);
      return;
   }

   // --- Pic d'equity et coupe-circuit de drawdown
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double peak = GlobalVariableCheck(g_gvPeak) ? GlobalVariableGet(g_gvPeak) : eq;
   if(eq > peak) { peak = eq; GlobalVariableSet(g_gvPeak, peak); }
   if(peak > 0.0 && 100.0 * (peak - eq) / peak >= InpMaxDrawdownStop)
   {
      if(!g_halted)
      {
         g_halted = true;
         LogAlways("ARRET DES ENTREES : drawdown de "
                   + DoubleToString(100.0 * (peak - eq) / peak, 2) + "% depuis le pic.");
      }
      return;
   }

   if(tradeMode != SYMBOL_TRADE_FULL)
   {
      Log("Pas d'entree : le broker n'autorise pas l'ouverture sur " + g_symbol
          + " en ce moment (SYMBOL_TRADE_MODE=" + IntegerToString((int)tradeMode) + ").");
      return;
   }

   MqlTick tick;
   if(!SymbolInfoTick(g_symbol, tick)) return;
   if(TimeCurrent() - tick.time > 120)
   {
      Log("Pas d'entree : derniere cotation vieille de "
          + IntegerToString((int)(TimeCurrent() - tick.time)) + " s, marche probablement ferme.");
      return;
   }

   // --- Limites journalieres
   g_pnl_today = RealizedPnLToday();
   if(InpDailyLossStop > 0.0 && g_pnl_today <= -InpDailyLossStop)
   {
      Log("Pas d'entree : perte du jour " + DoubleToString(g_pnl_today, 2)
          + " au-dela de la limite " + DoubleToString(InpDailyLossStop, 2) + ".");
      return;
   }
   if(g_trades_today >= InpMaxTradesPerDay)
   {
      Log("Pas d'entree : " + IntegerToString(g_trades_today) + " trades deja pris aujourd'hui.");
      return;
   }

   for(int i = 0; i < g_nsessions; i++)
      TryBreakout(i);
}
//+------------------------------------------------------------------+
