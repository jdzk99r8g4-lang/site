# Résultats — 5 stratégies classiques sur XAUUSD

Règles et critère figés dans [PREREG_CLASSIQUES.md](PREREG_CLASSIQUES.md),
commit `06423b7`, **avant tout calcul**. Sortie brute complète :
`resultats_classiques_brut.txt`.

Reproduire : `python3 research/run_classics.py --csv data/xau_m1.csv`

---

## Verdict

# 0 réussite sur 15 tests.

Aucune des cinq stratégies ne franchit le critère, sur aucune des trois unités
de temps. **Aucune n'atteint même le seuil de 95 % non corrigé** : tous les
intervalles de confiance contiennent zéro.

Données : 99 939 bougies M1, 18/08/2026 → 02/12/2026, 77 jours de cotation,
spread médian 0,16 $. Moteur validé par 33 vérifications (`test_classics.py`),
dont la principale : sur une martingale, les cinq stratégies ont une espérance
égale à moins le spread.

---

## Résultats, en points de base par trade

Net de frais. L'IC à 99,67 % est celui du critère (Bonferroni, 15 tests).

### M5 — l'unité la plus informative (le plus de trades)

| | n | brut | net | IC 95 % | IC 99,67 % | gagnants |
|---|---|---|---|---|---|---|
| Golden Cross (SMA 50/200) | 121 | +8,89 | +8,44 | [−12,24 ; +31,37] | [−21,36 ; +44,54] | 30,6 % |
| EMA Crossover (12/26) | 726 | +0,91 | +0,45 | [−2,89 ; +4,04] | [−4,41 ; +5,96] | 28,2 % |
| 200 EMA Bounce | 707 | +2,64 | +2,18 | [−1,34 ; +6,13] | [−2,75 ; +8,65] | 17,8 % |
| 20-Candle Breakout | 487 | −0,34 | −0,79 | [−5,92 ; +4,66] | [−8,49 ; +7,43] | 32,2 % |
| RSI 30/70 (Wilder 14) | 292 | −0,16 | −0,59 | [−6,26 ; +4,64] | [−9,44 ; +6,85] | **63,7 %** |

### M15

| | n | net | IC 99,67 % |
|---|---|---|---|
| Golden Cross | 48 | +4,87 | [−62,93 ; +102,24] |
| EMA Crossover | 227 | +4,13 | [−11,60 ; +22,16] |
| 200 EMA Bounce | 299 | −2,58 | [−11,76 ; +9,93] |
| 20-Candle Breakout | 165 | −3,96 | [−26,35 ; +21,03] |
| RSI 30/70 | 91 | −2,94 | [−30,13 ; +21,31] |

### H1 — trop peu de trades pour conclure

| | n | net | IC 99,67 % |
|---|---|---|---|
| Golden Cross | 10 | +7,26 | [−243,85 ; +345,37] |
| EMA Crossover | 58 | +12,01 | [−46,57 ; +100,93] |
| 200 EMA Bounce | 48 | +14,14 | [−32,91 ; +99,84] |
| 20-Candle Breakout | 32 | +13,99 | [−91,99 ; +174,68] |
| RSI 30/70 | 21 | −53,38 | [−178,54 ; +40,69] |

Les intervalles de ±100 à ±350 bp disent tout : avec 10 à 58 trades, on ne
mesure rien.

---

## Contrôle 1 — tout vient de la baisse de l'or

L'or a perdu **16,4 %** sur la période. Références triviales : acheter-et-garder
**−16,4 %**, vendre-et-garder **+16,4 %**.

Dans **les 14 tests sur 15** où les deux sens sont représentés, le schéma est le
même : **les achats perdent, les ventes gagnent.**

| UT | Stratégie | net achats | net ventes |
|---|---|---|---|
| M5 | Golden Cross | −7,50 | **+24,64** |
| M5 | EMA Crossover | −1,83 | **+2,73** |
| M5 | 200 EMA Bounce | −0,19 | **+4,56** |
| M5 | 20-Candle Breakout | −4,22 | **+2,66** |
| M15 | Golden Cross | −39,03 | **+48,77** |
| M15 | EMA Crossover | −3,38 | **+11,71** |
| H1 | Golden Cross | −183,58 | **+198,10** |
| H1 | 20-Candle Breakout | −48,49 | **+76,46** |

---

## Contrôle 2 — le test qui tranche

J'ai retiré la dérive du prix en conservant la forme de chaque bougie. Après
retrait, le prix finit exactement où il commence (4354,58 → 4354,58, +0,00 %).

**L'asymétrie achat/vente disparaît :**

| UT | Stratégie | avec tendance | sans tendance |
|---|---|---|---|
| M5 | Golden Cross | achats −7,50 / ventes +24,64 | achats +6,05 / ventes +8,78 |
| M5 | EMA Crossover | achats −1,83 / ventes +2,73 | achats +1,00 / ventes +0,64 |
| M5 | 200 EMA Bounce | achats −0,19 / ventes +4,56 | achats −0,22 / ventes −0,37 |

**Et les estimations positives de H1 s'effondrent :**

| Stratégie (H1) | avec tendance | sans tendance | écart |
|---|---|---|---|
| Golden Cross | +7,26 | **−59,31** | −66,57 |
| EMA Crossover | +12,01 | **−11,41** | −23,41 |
| 200 EMA Bounce | +14,14 | **−20,21** | −34,34 |

Sur M5, où il y a le plus de trades, les résultats détendancés se dispersent
autour de zéro : +7,40, +0,82, −0,30, −1,66, −0,82.

**Conclusion : les estimations positives étaient de la capture de baisse, pas un
avantage.**

---

## Contrôle 3 — le coût n'est pas le coupable

Écart entre brut et net sur M5 : environ **0,45 bp par trade** (soit 0,16 $ de
spread sur un or à 4 000 $). Or les résultats **bruts** valent déjà
−0,34 à +2,64 bp sur les quatre stratégies à gros échantillon.

**Autrement dit : même avec un spread nul, ces règles valent zéro.** Un meilleur
courtier ne changerait rien — c'est le signal qui manque, pas l'exécution. Ce
résultat recoupe exactement celui de la campagne 10 ans de `SPEC.md` : *« sans
frais, ces règles sont à zéro »*.

---

## Le piège du RSI 30/70, qui mérite d'être isolé

| | M5 | M15 |
|---|---|---|
| Taux de réussite | **63,7 %** | **65,9 %** |
| Espérance nette | **−0,59 bp** | **−2,94 bp** |

Près de **deux trades gagnants sur trois**, et une espérance **négative**. C'est
le profil classique du retour à la moyenne : beaucoup de petits gains, quelques
grosses pertes qui les effacent.

C'est aussi la raison pour laquelle le taux de réussite est la mesure la plus
trompeuse du trading, et pourquoi tous les critères de ce projet portent sur
l'**espérance avec son intervalle de confiance**, jamais sur le pourcentage de
trades gagnants. Une stratégie affichée à « 65 % de réussite » peut parfaitement
ruiner un compte.

---

## Ce que ce résultat vaut, et ce qu'il ne vaut pas

**Ce qu'il établit** : sur 3,5 mois de données réelles XAUUSD, aucune des cinq
stratégies ne montre d'avantage, ni après frais, ni avant. Le seul effet
mesurable est la capture mécanique d'une baisse de 16,4 %, et il disparaît quand
on retire cette baisse.

**Ce qu'il n'établit pas** : il ne prouve pas qu'elles ne marchent *jamais*.
3,5 mois, un seul régime de marché, 77 jours de cotation. Un test propre
demanderait les 10 ans de données Kaggle, qui ne sont pas dans l'archive.

Mais deux éléments pointent dans le même sens, et il faut les prendre au
sérieux : la campagne 10 ans de `SPEC.md` a déjà échoué sur quatre autres
familles d'idées, et ces cinq règles sont **les plus connues du trading retail**
— elles sont dans chaque livre et chaque plateforme depuis des décennies. Une
inefficience aussi publique ne survit pas.

**Prédiction du pré-enregistrement : « j'attends que les 15 tests échouent ».
Confirmée.**
