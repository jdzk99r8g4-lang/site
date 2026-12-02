# Pré-enregistrement — démo 2 mois, IntradayRange sur XAUUSD

**Rédigé le 2026-12-02, avant le premier trade de la démo.**
**Rien dans ce document ne sera modifié après avoir vu un résultat.**

C'est tout l'intérêt du document : dans deux mois, face à un chiffre, il sera
tentant de redéfinir ce qui compte comme un succès. Ce texte existe pour rendre
ça impossible.

---

## 0. Lancement, pas à pas

**À faire une fois, dans cet ordre.**

1. **Compiler.** MT5 → *Fichier → Ouvrir le dossier de données* → copier
   `mql5/Experts/IntradayRange.mq5` dans `MQL5/Experts/` → F4 (MetaEditor) →
   ouvrir le fichier → **F7**. S'il y a des erreurs, elles sont à corriger
   avant tout : ce code n'a jamais été compilé.
2. **Ouvrir un graphique XAUUSD en M1.**
3. **Télécharger l'historique** : Ctrl+U → XAUUSD → onglet Barres → M1, pour
   que le range de session soit calculable dès le premier jour.
4. **Glisser l'EA sur le graphique.** Onglet *Commun* : cocher *Autoriser le
   trading algorithmique*. Onglet *Paramètres* : **ne rien changer**, les
   défauts sont ceux du §2.
5. **Activer le bouton *Algo Trading*** dans la barre d'outils.
6. **Lire le journal *Experts*.** L'EA affiche à l'initialisation :
   - l'heure du serveur — **vérifie-la** : si elle ne correspond pas à ce que
     tu crois, les sessions 08:00 et 13:30 ne visent pas Londres et New York ;
   - l'objectif converti en devise du compte ;
   - le rapport objectif/spread et l'edge qu'il faudrait atteindre.
   Si une de ces lignes manque, l'EA n'a pas démarré.
7. **Noter la date et le capital de départ** ici : ______________________
8. **Laisser tourner.** MT5 doit rester allumé : un EA s'arrête quand le
   terminal se ferme.

### Au bout de 2 mois

```bash
# MT5 : onglet Historique -> clic droit -> Rapport -> enregistrer en HTML
cd research
python3 eval_demo.py --report ~/Downloads/ReportHistory.html
```

Le script dit **REUSSITE** ou **ECHEC**, et distingue « pas encore assez de
trades » d'un vrai échec. Formats acceptés : rapport HTML MT5 (UTF-16 ou UTF-8)
et CSV des deals.

---

## 1. Hypothèse testée

La cassure du range d'ouverture de session sur XAUUSD produit une espérance
**positive après frais réels**.

### Pourquoi ce test est nécessaire

Deux éléments de preuve se contredisent :

| Source | Trades | R moyen | Lecture |
|---|---|---|---|
| Campagne 10 ans (`SPEC.md`) sur la même famille | 2 371 | **+0,002** | aucun avantage, **même sans frais** |
| Mon backtest, export MT5 août–déc. 2026 | 152 | **+0,224** | avantage apparent, test placebo franchi |

Les 152 trades tombent dans la même fenêtre récente où la campagne 10 ans
observait aussi du positif (40 à 110 trades), et jamais sur les 10 années
précédentes. La démo départage « changement de régime » et « fenêtre chanceuse ».

### Ce que j'attends, honnêtement

**Prédiction enregistrée : la démo échouera au critère.** Au vu de 2 371 trades
à +0,002 R, le résultat le plus probable est un R moyen autour de **−0,05**
(aucun avantage, on paie le coût). Je l'écris maintenant pour ne pas pouvoir
prétendre ensuite l'avoir prévu dans un sens ou dans l'autre.

---

## 2. Dispositif, figé

EA `IntradayRange.mq5` v1.00, réglages par défaut du commit `68d4052`, **sans
aucune modification pendant les deux mois** :

| Paramètre | Valeur |
|---|---|
| Symbole | XAUUSD (graphique M1) |
| `InpSessionStarts` | `08:00,13:30` (heure serveur) |
| `InpRangeMinutes` | 15 |
| `InpBreakoutWindow` | 120 |
| `InpFlatAtTime` | 21:00 |
| `InpTargetInMoney` | false |
| `InpTargetPrice` | 3.0 |
| `InpStopMult` | 1.0 |
| `InpMaxHoldMinutes` | 90 |
| `InpMinTargetSpreadMult` | 6.0 |
| `InpMaxSpreadAbs` | 0.60 |
| `InpLots` | 0.01 |
| `InpMaxTradesPerDay` | 4 |
| `InpDailyLossStop` | 25.0 |
| `InpMaxDrawdownStop` | 20.0 |
| `InpMagic` | 20261201 |

Compte démo, capital de départ noté au jour 1.

---

## 3. Critère principal

Sur les trades **clôturés par TP ou SL** (les sorties au temps et à la mise à
plat sont rapportées à part, hors critère) :

```
R = (profit + commission + swap) / (3.00 x 100 x volume)
```

**Réussite = R moyen > 0 ET borne basse de l'IC bootstrap 95 % bilatéral > 0,
sur au moins 80 trades.**

Un seul critère, un seul test : pas de correction pour tests multiples
nécessaire, et surtout pas de seconde chance.

### Pourquoi R et pas le profit en euros

À 0,01 lot, l'enjeu total sur deux mois est d'une centaine d'euros : le montant
ne dit rien. R mesure le résultat **en unités du risque consenti**, ce qui est
la seule grandeur comparable au backtest et transposable à une taille
supérieure.

---

## 4. Durée et arrêt

**Durée : 2 mois de cotation, ou 80 trades résolus par TP/SL, le plus long des
deux.** Au rythme mesuré de 2 trades/jour sur ~21 jours ouvrés par mois, 2 mois
donnent ~84 trades.

Arrêt anticipé dans trois cas seulement :

1. Le coupe-circuit de drawdown de l'EA se déclenche (−20 %).
2. **Défaut d'exécution** : après 40 trades, R moyen < −0,30. C'est très en
   dessous du niveau « aucun avantage » (−0,05), donc le signe que quelque
   chose est cassé — glissement, spread réel, erreur de réglage — et pas
   simplement que la stratégie ne marche pas. On diagnostique avant de
   continuer.
3. L'écart de contrôle entre démo et backtest (§5) est grossier, par exemple
   moins de 0,5 trade/jour ou un spread moyen au-delà de 0,40 $.

**Aucun paramètre ne change pendant le test.** Si un paramètre doit changer, le
test **repart de zéro** avec un nouveau pré-enregistrement. Modifier un réglage
en cours de route et continuer à compter les trades, c'est annuler la valeur de
tout ce document.

---

## 5. Contrôles de cohérence démo / backtest

Rapportés sans critère de réussite, mais un écart important invalide la
comparaison plus sûrement qu'un mauvais résultat :

| Mesure | Attendu (backtest) | Si l'écart est grand |
|---|---|---|
| Trades par jour | 2,0 | un filtre bloque : lire le journal |
| Taux de réussite | 61,2 % | c'est la mesure à surveiller |
| Détention médiane | 7 min | l'objectif ou le stop ne se comportent pas comme simulé |
| Spread moyen réalisé | 0,16 $ | la démo n'affiche pas le spread du réel |
| Part LONG / SHORT | 46 % / 54 % | biais directionnel inattendu |

**Le spread est le contrôle le plus important.** Tout le seuil de rentabilité en
découle : à 0,16 $ le taux de réussite au hasard vaut 47,3 %, à 0,40 $ il vaut
43,3 %. Un spread réel deux fois plus large déplace la barre.

---

## 6. Comment le résultat sera jugé

```bash
# MT5 : onglet Historique -> clic droit -> Rapport -> enregistrer en HTML
cd research
python3 eval_demo.py --report ~/Downloads/ReportHistory.html --magic 20261201
```

Le script applique le critère du §3 et affiche **REUSSITE** ou **ECHEC**. Il
n'accepte aucun paramètre permettant de redéfinir le critère.

## 7. Ce qui se passe ensuite, dans les deux cas

**Si le critère est franchi** : on ne monte pas le volume tout de suite. On
prolonge de 2 mois pour atteindre ~160 trades, puis on augmente la taille **en
gardant l'objectif à 3,00 $ en prix**, ce qui laisse l'arithmétique intacte.

**Si le critère échoue** : la lecture « fenêtre chanceuse » était la bonne, et
les 10 ans de données avaient raison. On arrête le scalping sur l'or. Ce n'est
pas un échec du projet : c'est le projet qui a fonctionné, en évitant de mettre
de l'argent réel sur une règle sans avantage.
