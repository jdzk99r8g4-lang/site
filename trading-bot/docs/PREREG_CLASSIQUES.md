# Pré-enregistrement — 5 stratégies classiques sur XAUUSD

**Rédigé le 2026-12-04, avant tout calcul.** Rien ci-dessous ne sera modifié
après avoir vu un résultat.

Avec 5 stratégies et 3 unités de temps, j'ai 15 occasions de trouver du positif
par hasard. Si je fixe les règles après avoir regardé, je trouverai
nécessairement « la bonne variante » — et elle ne vaudra rien. D'où ce document.

---

## 1. Données

`data/xau_m1.csv` : export MT5 XAUUSD M1, serveur MetaQuotes-Demo,
**99 939 bougies du 18/08/2026 au 02/12/2026** (77 jours de cotation),
colonne spread incluse (médiane 0,16 $).

**Limite majeure, à garder en tête pour toute la suite : l'or a perdu 16,4 % sur
la période.** C'est un marché fortement directionnel. Toute stratégie à biais
vendeur paraîtra bonne sans avoir aucun mérite. C'est pourquoi le §5 impose la
décomposition achat/vente et la comparaison aux deux références triviales.

Unités de temps testées : **M5, M15, H1**. Pas de M1 (le coût domine), pas de
H4 ni de journalier (moins de 420 bougies, donc une moyenne 200 périodes
consommerait la moitié de l'échantillon).

---

## 2. Les 5 règles, figées

Signal évalué à la **clôture** de la bougie. Entrée et sortie à l'**ouverture de
la bougie suivante**. Aucune règle ne regarde la bougie en cours.

### S1 — Golden Cross
SMA(50) et SMA(200). Croisement de la 50 au-dessus de la 200 → **achat**.
Croisement en dessous (Death Cross) → **vente**. Toujours en position, on
retourne à chaque croisement.

### S2 — EMA Crossover
EMA(12) et EMA(26) (convention MACD). Croisement de la 12 au-dessus de la 26 →
**achat**, en dessous → **vente**. Toujours en position.

### S3 — 200 EMA Bounce
EMA(200). **Achat** si la bougie touche l'EMA par le haut (bas ≤ EMA) et
clôture au-dessus. **Vente** si elle touche par le bas (haut ≥ EMA) et clôture
en dessous. Sortie quand une clôture traverse l'EMA(200) contre la position.
Une position à la fois.

### S4 — 20-Candle Breakout
**Achat** si la clôture dépasse le plus haut des 20 bougies précédentes
(bougie courante exclue). **Vente** si elle casse le plus bas des 20
précédentes. Toujours en position, on retourne à chaque cassure opposée.

### S5 — RSI 30/70
RSI(14), lissage de Wilder. **Achat** quand le RSI franchit 30 à la baisse
(survente). **Vente** quand il franchit 70 à la hausse (surachat). Sortie quand
le RSI retraverse **50**. Une position à la fois.

---

## 3. Coûts

Spread réel du CSV, appliqué **une fois par position** : achat à l'ask, revente
au bid. Pas de commission modélisée (compte à spread tout compris).

Résultat net d'une position, en points de base du prix d'entrée :

```
net_bp = 10 000 x [ sens x (prix_sortie - prix_entree) - spread ] / prix_entree
```

Variante de stress rapportée en plus : spread doublé.

---

## 4. Critère de réussite

Mesure principale : **net_bp moyen par trade**.

**Réussite = net_bp moyen > 0 ET borne basse de l'IC bootstrap > 0**, avec un
intervalle corrigé de Bonferroni pour 15 tests : α = 0,05 / 15 = 0,00333, donc
**IC bilatéral à 99,67 %**.

L'IC à 95 % non corrigé est aussi rapporté, pour que l'effet de la correction
soit visible. Un résultat significatif à 95 % mais pas à 99,67 % n'est **pas**
une réussite : c'est ce qu'on attend d'une des 15 tentatives.

Un test avec moins de **30 trades** est rapporté sans verdict.

---

## 5. Contrôles obligatoires

Rapportés pour chaque test, quel que soit le résultat :

1. **Décomposition achat / vente.** Si tout le résultat vient des ventes, c'est
   la baisse de 16,4 % de l'or, pas la stratégie.
2. **Les deux références triviales** : acheter-et-garder = **−16,4 %**,
   vendre-et-garder = **+16,4 %**. Une stratégie qui rend moins que
   vendre-et-garder n'a rien ajouté à un pari directionnel chanceux.
3. **Résultat brut, sans frais.** S'il est nul avant frais, le problème n'est
   pas le coût mais l'absence de signal.
4. **Nombre de trades et durée moyenne de détention.**

---

## 6. Ma prédiction, enregistrée

**J'attends que les 15 tests échouent au critère.** Deux raisons :

1. Ce sont les cinq règles les plus connues du trading retail. Elles sont dans
   chaque livre et chaque plateforme depuis des décennies. Une inefficience
   aussi publique ne survit pas.
2. La campagne sur 10 ans de ce projet (`SPEC.md`) a déjà testé quatre autres
   familles d'idées. Les quatre ont échoué, et **même sans frais** elles
   valaient zéro.

Je m'attends aussi à voir **certains tests positifs sans être significatifs**,
surtout du côté vendeur, à cause de la baisse de 16,4 %. C'est précisément ce
que les contrôles du §5 servent à démasquer.

Si un test franchit le critère corrigé de Bonferroni, je ne le déclarerai pas
pour autant exploitable : 3,5 mois d'un seul régime de marché ne valident rien.
Ce serait une hypothèse à tester sur les 10 ans de données Kaggle, qui ne sont
pas dans l'archive.
