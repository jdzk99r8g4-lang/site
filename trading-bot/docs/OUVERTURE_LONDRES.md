# Hypothèse « mouvement à l'ouverture de Londres » sur XAUUSD

**Hypothèse testée (formulée par l'utilisateur, 2026-12-04)** : à l'ouverture de
Londres, l'or fait systématiquement un mouvement — soit une chute, soit une
montée — avant de se stabiliser. Peut-on jouer sur ça ?

Données : 99 939 bougies M1, 18/08/2026 → 02/12/2026, **77 jours ouvrés**,
spread médian 0,16 $.

---

## Réponse courte

**Non, pas sur ces données.** Aux heures correspondant à l'ouverture de Londres,
il n'y a ni pic de volatilité, ni mouvement prévisible — ni en continuation, ni
en retournement.

Le balayage a trouvé une corrélation significative à une **autre** heure (19h
serveur), mais elle ne se traduit pas en avantage exploitable.

---

## 1. D'abord, quelle heure serveur ?

Je n'ai pas pu fixer le fuseau du serveur avec certitude. La pause quotidienne
de l'or tombe à **23:00 serveur**, ce qui ne colle pas avec l'EET annoncé dans
`SPEC.md` (qui prédirait 00:00). Plutôt que de déduire l'heure de Londres d'un
fuseau incertain, j'ai testé **les 24 heures** et laissé les données parler.

Les candidates plausibles pour l'ouverture de Londres sont 08h, 09h ou 10h
serveur. Les trois sont couvertes ci-dessous.

## 2. Il n'y a pas de pic de volatilité à l'ouverture de Londres

Mouvement absolu moyen par minute, rapporté à la moyenne de la journée :

| Heure serveur | Volatilité relative | |
|---|---|---|
| 03h | 1,31× | pic secondaire |
| 04h | 1,33× | saut net sur les 3 premières minutes (1,98×) |
| **08h** | **0,98×** | candidate Londres |
| **09h** | **0,89×** | candidate Londres |
| **10h** | **0,95×** | candidate Londres |
| 15h | 1,49× | |
| **16h** | **1,51×** | **pic principal** |
| 17h | 1,45× | saut net sur les 3 premières minutes (2,01×) |
| 18h | 1,11× | la volatilité décroît ensuite |

Les trois candidates Londres sont **sous la moyenne de la journée**. Le pic est
à 15h–17h serveur, c'est-à-dire la session américaine.

Ça recoupe exactement une observation déjà consignée dans `SPEC.md` :
*« Londres 3 à 5× plus volatile que l'Asie : faux sur août–déc. 2026. Le pic est
à 13–14h UTC. »*

**La partie « se stabilise » de l'hypothèse est vraie, mais pas où tu la
situes** : la volatilité est bien élevée puis décroît — de 1,51× à 16h vers
1,11× à 18h puis 0,91× à 19h. C'est l'après-midi américain qui a ce profil, pas
l'ouverture de Londres.

## 3. Le mouvement d'ouverture ne prédit pas la suite

Pour chaque heure H et chaque jour : R1 = mouvement des 30 premières minutes,
R2 = mouvement des 2 heures suivantes. Corrélation sur 77 jours.

Une corrélation **positive** signifie continuation (jouer dans le sens du
mouvement), **négative** signifie retournement (jouer contre). Les deux lectures
de l'hypothèse sont donc couvertes par le même test.

Avec 77 jours, il faut |r| > 0,22 pour être significatif à 95 %, et **|r| > 0,34
après correction** pour 24 heures testées.

| Heure | corrélation | IC 95 % | |
|---|---|---|---|
| 08h | +0,153 | [−0,075 ; +0,366] | rien |
| **09h** | **+0,099** | [−0,129 ; +0,317] | **rien** |
| **10h** | **−0,074** | [−0,294 ; +0,154] | **rien** |
| 16h | +0,044 | [−0,185 ; +0,268] | rien |
| **19h** | **+0,425** | **[+0,219 ; +0,594]** | **significatif** |

**20 heures sur 21 ne montrent rien.** Les trois candidates Londres sont toutes
indiscernables de zéro, dans les deux sens.

---

## 4. Le résultat de 19h, et pourquoi il ne vaut rien non plus

r = +0,425 sur 75 jours, soit p ≈ 0,0025 après correction de Bonferroni. C'est
un vrai signal statistique dans cet échantillon, pas un artefact de tests
multiples. Mais traduit en stratégie — à 19:30, entrer dans le sens du mouvement
de 19:00–19:29, sortir à 21:29 :

| | n | net | brut | IC 95 % | gagnants |
|---|---|---|---|---|---|
| Ensemble | 75 | **+1,72 bp** | +2,08 | **[−5,10 ; +8,76]** | 44,0 % |
| Achats | 33 | −0,71 | −0,36 | [−10,86 ; +11,60] | 36,4 % |
| Ventes | 42 | +3,63 | +3,99 | [−4,87 ; +12,14] | 50,0 % |
| 1re moitié | 37 | +2,40 | +2,73 | [−6,57 ; +11,45] | 45,9 % |
| 2e moitié | 38 | +1,06 | +1,45 | [−8,76 ; +12,27] | 42,1 % |

**Non significatif**, et le taux de réussite n'est que de 44 %.

### Pourquoi une corrélation réelle ne donne pas d'avantage

C'est le point le plus intéressant du test, et il vaut d'être retenu.

Si la relation entre R1 et R2 était celle de deux variables normales corrélées à
0,425, une entrée sur le **signe** de R1 rapporterait environ
`0,425 × σ(R2) × √(2/π)`, soit de l'ordre de **8 bp**. J'en mesure **2**.

L'écart dit où est le problème : la corrélation est **portée par quelques
grosses journées** où R1 et R2 bougent ensemble. Une corrélation pèse les
observations par leur taille ; une entrée directionnelle les pèse toutes à
égalité. Le signal est donc dans l'amplitude, pas dans le signe — et c'est le
signe qu'on peut trader.

### Et les heures voisines le confirment

Si 19h portait une véritable structure de marché, ses voisines ne seraient pas
vides ni contradictoires :

| Heure | net | gagnants |
|---|---|---|
| 17h | **−5,40 bp** | 45,3 % |
| 18h | **+5,69 bp** | 61,3 % |
| 19h | +1,72 bp | 44,0 % |
| 20h | **−3,05 bp** | 44,4 % |

18h fait **mieux** que 19h, avec 61 % de réussite, et ses deux autres voisines
sont négatives. C'est la signature du bruit, pas d'un mécanisme.

---

## 5. Conclusion

| Partie de l'hypothèse | Verdict |
|---|---|
| « Mouvement systématique à l'ouverture de Londres » | **Faux** sur ces données : 08h–10h sont sous la moyenne |
| « Avant de se stabiliser » | **Vrai dans sa forme**, mais à 16h–19h, pas à l'ouverture de Londres |
| « Jouer dans le sens du mouvement » (continuation) | **Rien** aux heures de Londres (r ≈ +0,10) |
| « Jouer contre le mouvement » (retournement) | **Rien** non plus (aucune corrélation négative significative) |
| Un autre créneau exploitable | **Aucun** : le seul significatif (19h) ne rapporte rien net |

**Ce que ça n'établit pas** : 77 jours, un seul régime de marché (l'or a perdu
16,4 %). Un test propre demanderait les 10 ans de données Kaggle, absentes de
l'archive. Si tu les fournis, le code est prêt à retourner.

**Ce que ça établit quand même** : sur les données disponibles, le phénomène
décrit n'apparaît pas à l'heure indiquée, et là où un signal statistique
apparaît, il ne survit pas à sa traduction en trades.
