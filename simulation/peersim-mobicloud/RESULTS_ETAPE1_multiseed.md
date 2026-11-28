# Étape 1 — Multi-graines et intervalles de confiance (R1-4, R2-7)

**Date :** 2026-11-24 · **Graines :** 1 à 30 · **Code :** les sources de la simulation sont inchangées.
**Outil :** `scripts/run_multiseed.py` (chaque config est lancée avec `random.seed=s`, s = 1..30).
**Sorties :** `results/multiseed/<config>/seed-XX.csv` (brut), `per-cycle.csv` (moyenne, écart-type, IC95 Student, médiane, IQR à chaque cycle), `summary.csv`.

Reproduire :
```
javac -cp "lib/peersim-1.0.5.jar;lib/jep-2.3.0.jar;lib/djep-1.0.0.jar" -d build src/*.java
python scripts/run_multiseed.py --seeds 30 --all
```

## 1. Convergence du gossip (cycles jusqu'à 100 % des nœuds à jour), fan-out 2, sans churn

| N | Moyenne | IC95 | Médiane [IQR] |
|---|---|---|---|
| 100 | 2,83 | [2,69 ; 2,98] | 3 [3 ; 3] |
| 500 | 3,30 | [3,13 ; 3,47] | 3 [3 ; 4] |
| 1 000 | 3,80 | [3,65 ; 3,95] | 4 [4 ; 4] |
| 5 000 | 4,27 | [4,10 ; 4,44] | 4 [4 ; 4,75] |
| 10 000 | 4,80 | [4,65 ; 4,95] | 5 [5 ; 5] |

## 2. Convergence sous churn (N = 1 000)

| Churn | Moyenne | IC95 | Médiane [IQR] | Graines sans convergence complète |
|---|---|---|---|---|
| 0 % | 3,80 | [3,65 ; 3,95] | 4 [4 ; 4] | 0/30 |
| 10 % | 5,23 | [3,93 ; 6,54] | 4 [4 ; 5,5] | 0/30 |
| 20 % | 6,90 | [4,74 ; 9,06] | 6 [4 ; 7] | 1/30 |
| 30 % | 12,38 | [6,22 ; 18,54] | 7 [6 ; 8] | 1/30 |

## 3. Batterie (N = 1 000, coûts postulés : 0,5 % par émission, 0,3 % par réception)

| Fan-out | Nœuds vivants au cycle 40 (IC95) | Cycle où moins de 50 % sont vivants | Vivants au cycle 120 |
|---|---|---|---|
| 2 | 99,76 % [99,70 ; 99,81] | 73,5 ± 1,0 | 26,7 % |
| 3 | 72,20 % [71,93 ; 72,48] | 49,3 ± 0,6 | 21,9 % |
| 5 | 31,37 % [31,06 ; 31,68] | 29,6 ± 0,5 | 21,0 % |

## 4. Bully (re-élection après la panne du meilleur super-pair au cycle 20)
Le nombre de cycles sans aucun super-pair est de 0 sur toutes les tailles et toutes les graines. Il y a environ 90 super-pairs locaux pour N = 1 000 (82 avec la graine d origine), donc la panne d'un seul ne fait jamais tomber le compte à 0.

## Constats à reporter dans l'article
1. Les résultats sont stables d'une graine à l'autre : les IC95 sont étroits sans churn. La convergence croît comme log N (environ +1 cycle quand N est multiplié par 10).
2. **Artefact du mode par cycles (R2-7)** : avec un échange complet bidirectionnel et un fan-out de 2, environ 4 cycles pour 1 000 nœuds reste plausible même sans artefact. Ces chiffres ne permettent donc pas de dire si la propagation dans un même cycle gonfle le résultat. C'est la validation en mode événementiel (étape 2) qui le dira.
3. Sous churn de 20 % et 30 %, la moyenne est tirée par des graines extrêmes : il faut rapporter la médiane et l'IQR, pas seulement la moyenne.
4. **Énergie** : les chiffres « 99,8 % contre 32,6 % » de l'article sont un instantané au cycle 40. Au cycle 120, l'écart n'est plus que de 26,7 % contre 21,0 %. Il faut utiliser le cycle où la moitié des nœuds est morte (73,5 / 49,3 / 29,6 cycles), qui ne dépend pas du moment d'observation, et présenter le tout comme conditionnel aux coûts postulés (R2-8, voir l'étape de sensibilité).
5. **Bully** : le README affirme une chute à 0 super-pair suivie d'une re-élection. Cela n'est jamais observé : la topologie a environ 90 super-pairs pour 1 000 nœuds, ce qui confirme R2-13.
6. Les anciens CSV à la racine (`churn*-results.csv`, `battery-*.csv`, `bully-*.csv`) sont en UTF-16 (redirection PowerShell) et apparaissent vides ou illisibles pour un outil standard. Les nouveaux sont en UTF-8.
7. Étiquetage : tous ces résultats sont **SIMULÉS** (PeerSim), jamais « measured ».
