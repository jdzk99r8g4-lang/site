# Amener les données longues (Kaggle 10 ans, HistData)

Tout le code est prêt à tourner sur ces données. Il ne manque que les fichiers.

---

## Le problème : la taille

Le jeu Kaggle M1 sur 10 ans pèse environ **348 Mo** (chiffre de `SPEC.md`), ce
qui ne passe pas dans un envoi de fichier.

**La solution tient en une commande.** Un CSV de nombres se compresse très bien,
et découpé par année ça donne des fichiers d'environ **4 Mo chacun** (estimation,
à confirmer sur le fichier réel) :

```bash
cd research
python3 prepare_data.py --kaggle /chemin/vers/XAU_1m_data.csv --out-dir prepared
```

Le script :
- valide le format et **refuse les bougies incohérentes** plutôt que de les
  accepter en silence ;
- affiche un **rapport de qualité** : trous de plus de 4 h et de plus de 36 h,
  mois incomplets, doublons — à lire avant tout test, parce que `SPEC.md`
  signale déjà 32 jours manquants chez Kaggle et 3 mois chez HistData ;
- écrit un fichier `.csv.gz` par année, directement relisible par le harness.

Si le total reste trop lourd, ajoute `--resample 5min` : ça divise la taille par
cinq et c'est **suffisant pour les 5 stratégies classiques**, qui ont été
testées en M5, M15 et H1. Garde le M1 si tu veux aussi retester les stratégies
de session, qui ont besoin des bougies minute pour le range et la détection des
stops.

Pour un simple diagnostic, sans rien écrire :

```bash
python3 prepare_data.py --kaggle XAU_1m_data.csv --report-only
```

---

## Deux points techniques qui changent les résultats

### Ni Kaggle ni HistData ne fournissent le spread

L'export MT5 avait une colonne spread (médiane mesurée : 0,16 $). Ces deux
sources ne l'ont pas. Les tests sur données longues utilisent donc le modèle de
coût de `SPEC.md` : **1 point de base du prix + 0,10 $ par aller-retour**
(`--cost-mode model`), ce qui rend les résultats directement comparables aux
siens.

Sa partie proportionnelle n'est pas un détail : un coût fixe en dollars pèse
**deux fois plus lourd** sur un or à 1 100 $ (2015) que sur un or à 4 000 $
(2026). Un modèle purement fixe surestimerait les performances des premières
années.

### HistData est décalé de 7 heures

`SPEC.md` indique que HistData est en « heure serveur moins 7 h ».
`load_histdata_glob` ne corrige **aucun** décalage, volontairement : c'est à
l'appelant de le faire explicitement. Sans cette correction, tous les tests par
heure de session sont faux.

C'est d'autant plus sensible que je n'ai pas réussi à confirmer le fuseau du
serveur : la pause quotidienne de l'or tombe à 23:00 serveur, ce qui contredit
l'EET annoncé dans `SPEC.md`. Voir [OUVERTURE_LONDRES.md](OUVERTURE_LONDRES.md)
§1 — c'est pourquoi ce test balaye les 24 heures au lieu de déduire une heure
d'un fuseau supposé.

---

## Ce qui tournera dès que les fichiers seront là

```bash
# Qualite des donnees d'abord, toujours
python3 prepare_data.py --kaggle XAU_1m_data.csv --report-only

# Les 5 strategies classiques, 15 tests pre-enregistres
python3 run_classics.py --csv prepared/kaggle_xauusd_2015.csv.gz

# Strategie de session, balayage d'objectif et de sessions
python3 orb_backtest.py --csv prepared/... --target-scan
```

**La bonne façon d'utiliser 10 ans, et c'est le vrai gain** : le pré-enregistrement
des classiques n'a pu être évalué que sur 3,5 mois d'un seul régime de marché.
Avec 10 ans, on peut enfin faire ce que `SPEC.md` recommande à juste titre :
choisir sur 2015–2021, vérifier sur 2022–2025 **sans rien retoucher**. C'est la
seule procédure qui distingue un avantage d'un réglage flatteur.

---

## Chargeurs disponibles

| Fonction | Format | Testé par |
|---|---|---|
| `tbdata.load_mt5_csv` | export MT5 (tabulations, `<DATE> <TIME>`, spread en points) | `test_loaders.py` |
| `tbdata.load_kaggle_csv` | Kaggle (`;`, `Date;Open;High;Low;Close;Volume`), `.gz` accepté | `test_loaders.py` |
| `tbdata.load_histdata_glob` | HistData MT (sans en-tête, par motif de fichiers) | `test_loaders.py` |
| `tbdata.data_report` | rapport de qualité : trous, mois incomplets | `test_loaders.py` |

**25 vérifications** sur ces chargeurs, dont l'aller-retour complet du script de
préparation et le refus des bougies incohérentes. Deux bugs réels y ont déjà été
trouvés et corrigés : le chargeur ne reconnaissait pas la colonne d'horodatage
produite par mon propre script de préparation, et le rapport de qualité ratait
un trou. Mieux vaut qu'ils soient tombés ici que sur ton fichier de 348 Mo.
