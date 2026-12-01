# Stratégie intraday — spécification

> EA : `mql5/Experts/IntradayRange.mq5`
> Moteur de test : `research/tborb.py`, pilote `research/orb_backtest.py`
> **[HYPOTHÈSE]** = non vérifié. **[MESURÉ]** = chiffre produit par ce projet.

---

## 1. L'arithmétique, avant la stratégie

C'est la partie à comprendre, parce qu'elle gouverne tout le reste et qu'aucun
réglage ne la contourne.

Sur MT5, **un achat se fait à l'ASK mais son TP et son SL se comparent au BID.**
Avec un objectif `T` et un stop `−T`, les barrières vues depuis le bid sont donc
asymétriques : il faut `+T + spread` pour gagner, mais seulement `−(T − spread)`
pour perdre.

Problème de la ruine, sans dérive :

```
P(gain) = (T − spread) / (2 × T)
E[gain] = T × (2p − 1) = − spread
```

**Sur un marché sans avantage, on perd exactement le spread par trade, quel que
soit l'objectif.** Ce n'est pas une opinion : `research/test_orb.py` le vérifie
et le moteur doit le reproduire, sinon il est faux.

### Le tableau qui décide de tout **[MESURÉ]**

Or, volatilité annuelle ~17 %, spread aller-retour 0,60 $ :

| Objectif | % du prix (or à 4000) | Réussite au hasard | **Edge à trouver** | **Durée médiane** |
|---|---|---|---|---|
| 1 $ | 0,025 % | 24 % | 26 pt | 1 min |
| 2 $ | 0,050 % | 37 % | 13 pt | 4 min |
| 3 $ | 0,075 % | 41 % | 9 pt | 8 min |
| **5 $** | 0,125 % | 44 % | **6 pt** | **23 min** |
| 8 $ | 0,200 % | 46 % | 4 pt | 56 min |
| 12 $ | 0,300 % | 47 % | 3 pt | 130 min |

« Edge à trouver » = combien de points de taux de réussite il faut gagner **sur
le hasard** pour simplement couvrir le spread.

Deux lectures importantes :

- **L'edge requis ne dépend que du rapport spread/objectif.** Il est donc
  indépendant du cours de l'or.
- **La durée dépend du cours et de la volatilité.** Les durées ci-dessus
  supposent l'or à 4000 et 17 % de volatilité annuelle — **[HYPOTHÈSE]**, à
  recalculer sur tes données.

### Conséquence : des trades « de quelques minutes » ne sont pas viables

Pour une résolution en 1 à 4 minutes, il faut un objectif de 1 à 2 $, soit
**13 à 26 points d'edge** à trouver. Ça n'arrivera pas. Un objectif de 5 $
demande 6 points, pour une durée médiane de **23 minutes** : c'est le premier
point de la courbe où l'exigence devient discutable plutôt qu'absurde.

### Conséquence : l'objectif se fixe en PRIX, pas en argent

Si tu fixes « 5 € » et que tu passes de 0,01 à 0,1 lot, le mouvement requis se
divise par 10 → tu retombes sur la ligne « 1 $ » et ses 26 points d'edge.

En fixant **« 5 $ d'or »**, l'argent suit la taille sans changer l'arithmétique :

| Volume | Objectif en prix | Objectif en argent | Edge requis |
|---|---|---|---|
| 0,01 lot | 5 $ | ~5 € | 6 pt |
| 0,10 lot | 5 $ | ~50 € | 6 pt |
| 1,00 lot | 5 $ | ~500 € | 6 pt |

L'EA accepte les deux modes (`InpTargetInMoney`), **mais refuse d'entrer** si
l'objectif tombe sous `InpMinTargetSpreadMult × spread` (défaut 6×), et il
journalise alors le taux de réussite qu'il faudrait atteindre.

---

## 2. Ce que la stratégie fait

**Cassure du range d'ouverture de session**, sur XAUUSD.

1. À l'ouverture d'une session (`InpSessionStarts`, **heure du serveur**), on
   mesure le plus haut et le plus bas des `InpRangeMinutes` premières minutes
   (défaut 15).
2. Pendant les `InpBreakoutWindow` minutes suivantes (défaut 120), la première
   clôture M1 qui sort de ce range déclenche une entrée dans le sens de la
   cassure. **Une seule entrée par session et par jour.**
3. Sortie : TP à `+T`, SL à `−T × InpStopMult`, posés côté serveur. Plus deux
   filets : fermeture après `InpMaxHoldMinutes` (défaut 180) et **mise à plat
   obligatoire à `InpFlatAtTime`** (défaut 21:00).

Sessions par défaut : **08:00 et 13:30 heure serveur**, qui visent les
ouvertures de Londres et de New York. **[HYPOTHÈSE]** — l'heure serveur de ton
broker n'est pas forcément l'heure de Londres. L'EA journalise l'heure serveur
à son initialisation : vérifie-la.

### Pourquoi cette entrée plutôt qu'une autre

Honnêtement : **je n'ai pas de base empirique solide pour un avantage à 23
minutes.** La recherche sur le momentum porte sur des horizons de plusieurs
semaines. J'ai retenu la cassure de range d'ouverture parce que c'est, parmi les
approches intraday, celle qui a le moins mauvais dossier — il existe des travaux
publiés sur indices (Zarattini & Aziz, ~2023 ; **je cite de mémoire, et ces
travaux ont été critiqués sur leurs hypothèses de coûts**, donc à vérifier) — et
parce que l'or a une véritable structure de session.

Mais ce que je te livre est un **programme, pas un avantage démontré**. C'est
pourquoi il est entièrement paramétrable et entièrement testable.

### Pourquoi plat chaque soir

Trois problèmes disparaissent d'un coup : **pas de swap** (donc le coût de
portage qui menaçait la stratégie de tendance n'existe plus), **pas de gap de
week-end**, **pas de risque de nuit**. C'est le principal avantage structurel de
l'intraday, et il est réel.

---

## 3. Garde-fous

| Paramètre | Défaut | Effet |
|---|---|---|
| `InpMinTargetSpreadMult` | 6,0 | Refus d'entrée si objectif < 6 × spread |
| `InpMaxSpreadAbs` | 0 (inactif) | Refus si le spread dépasse cette valeur absolue |
| `InpMaxTradesPerDay` | 4 | Plafond de trades quotidien |
| `InpDailyLossStop` | 25,0 | Arrêt de la journée après cette perte cumulée |
| `InpMaxDrawdownStop` | 20,0 % | Arrêt total sous ce recul depuis le pic |
| `InpMaxHoldMinutes` | 180 | Fermeture d'office |
| `InpFlatAtTime` | 21:00 | Mise à plat obligatoire |

L'EA vérifie aussi, avant chaque entrée, que le broker autorise l'ouverture
(`SYMBOL_TRADE_MODE`) et que la dernière cotation a moins de 120 secondes — deux
contrôles qui manquaient à la stratégie de tendance.

Les compteurs journaliers sont **relus depuis l'historique des deals**, pas
gardés en mémoire : l'EA retrouve son état après un redémarrage du terminal.

---

## 4. Ce que ça peut rapporter — à lire avant d'espérer

**[MESURÉ]** 0,01 lot, objectif 5 $, 2 trades/jour, ~250 jours ouvrés
= ~500 trades/an.

Avec un taux de réussite de 53 % (soit 3 points au-dessus du seuil de
rentabilité de 50 %) : espérance ≈ 5 $ × (2×0,53 − 1) = **0,30 $ par trade**,
soit ~150 $ par an. Sur un compte de 100 000 €, c'est **0,15 % par an**.

**Cette configuration ne gagne pas d'argent, et ce n'est pas son but.** Son but
est de répondre à une question en 2 mois au lieu de 10 : *le taux de réussite
dépasse-t-il le seuil ?* Si oui, on augmente le volume — l'edge en pourcentage
est inchangé, c'est l'argent qui suit. Si non, on a économisé 8 mois.

**Dans cet ordre, jamais l'inverse.** Augmenter le volume avant d'avoir mesuré
l'edge, c'est multiplier une perte inconnue.

---

## 5. Protocole de validation

Le même esprit que [VALIDATION.md](VALIDATION.md) : des tests qui peuvent
**échouer**.

### Étape 1 — Vérifier le moteur

```bash
cd research && python3 test_orb.py
```

**[MESURÉ]** 19/19 vérifications. La plus importante : sur une martingale,
l'espérance mesurée vaut **−0,39 ± 0,05** pour une théorie à **−0,30**, et le
taux de réussite **46,1 %** contre 47,0 % théoriques. L'écart va dans le sens
pessimiste, par construction : quand une bougie contient à la fois le TP et le
SL, le moteur compte une perte (`ambiguous_bar_is_loss`). Sans données tick, on
ne peut pas savoir lequel a été touché en premier, et supposer le pire est la
seule hypothèse honnête.

### Étape 2 — Exporter tes données M1

MT5 → Ctrl+U → XAUUSD → onglet **Barres** → période **M1** → plage la plus
longue → **Exporter les barres** → `research/data/XAUUSD_M1.csv`.

Relève aussi, par clic droit sur le symbole → *Spécification* : la **taille de
contrat** (`--contract-size`, typiquement 100 sur XAUUSD) et le **spread
typique**. Une taille de contrat fausse rend tous les montants faux.

### Étape 3 — L'arithmétique sur TES chiffres

```bash
python3 orb_backtest.py --csv data/XAUUSD_M1.csv --target-scan
```

**C'est l'étape qui décide si le projet a un sens.** Le tableau donne, pour
chaque objectif, l'edge requis et le taux de réussite **mesuré**.

Critère : un objectif n'est viable que si la réussite mesurée dépasse
`50 − edge requis`, **avec une marge**. Et méfie-toi d'une ligne isolée qui
brille : sur une martingale pure, ce balayage a produit une ligne à +0,075 par
trade uniquement par hasard. Cherche une **zone** d'objectifs qui marchent.

### Étape 4 — Les sessions

```bash
python3 orb_backtest.py --csv data/XAUUSD_M1.csv --session-scan
```

**Piège à surapprentissage, à manier avec méfiance** : 24 heures testées, donc
24 chances de trouver un bon résultat par hasard. Ne retiens une heure que si
elle correspond à une ouverture de marché réelle **et** que ses voisines sont
décentes aussi.

### Étape 5 — Hors échantillon

Coupe tes données en deux. Règle l'objectif et les sessions sur la **première**
moitié uniquement, puis mesure sur la seconde, sans rien retoucher. Si le
résultat s'effondre, l'avantage n'existait pas.

### Étape 6 — Démo

Attacher à un graphique **XAUUSD M1**. Vérifier dans le journal *Experts* :
l'heure serveur, l'objectif converti en devise du compte, le rapport
objectif/spread et l'edge annoncé.

**Durée minimale : 2 mois** (~100 trades). À comparer au backtest sur la même
période, et c'est ça le vrai but de la démo :

| Mesure | Ce qu'un écart signifie |
|---|---|
| Spread moyen réel vs backtest | Une démo affiche souvent des spreads plus serrés que le réel. Si le réel est 2× pire, l'edge requis double. |
| Taux de réussite | En dessous du seuil `50 − edge`, la stratégie ne marche pas. C'est la mesure qui tranche. |
| Nombre de trades/jour | Très inférieur à 2 → un filtre bloque (spread, cotation périmée). Lis le journal. |
| Slippage à l'entrée | Supérieur au backtest → le modèle de coûts est optimiste. |

**Attention particulière au compte démo** : les démos affichent souvent des
spreads plus serrés et une exécution plus favorable que le réel. Comme toute
l'arithmétique dépend du rapport objectif/spread, un spread réel deux fois plus
large double l'edge requis. Un bon résultat en démo doit être reconfirmé sur un
compte réel en volume minimum avant toute montée en taille.
