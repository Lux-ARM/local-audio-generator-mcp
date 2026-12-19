# PHASE 2.3 - STABILITÉ ACE-STEP INT8

**Date :** 2026-12-19 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Adaptateur :** ACE-Step INT8 préquantifié uniquement (`generate_ace_step`, mode `int8`).
**Aucun poids modifié, aucun modèle téléchargé, aucune quantification à la volée, aucun WAV/log supprimé, aucune génération simultanée.**
Résultats machine conservés : `tests\phase23_results.json` · Logs : `C:\LOCAL_AI\logs\phase23.log` · Les six WAV restent dans `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav` pour écoute.

## Conditions

- Serveur MCP unique, jobs strictement séquentiels via l'outil `generate_ace_step`.
- Seeds fixes : I30=71, I60=72, I90=73, V30=81, V60=82, V90=83.
- RAM disponible vérifiée avant chaque job (5 342-7 169 MiB) ; aucun arrêt de sécurité.
- Ressources libérées entre chaque job (GPU revenu au repos avant le suivant : `gpu_idle_after: true` ×6).

## Résultats des six générations

| Test | Mode | Durée dem. | Durée réelle | Statut | Chargement | Génération | VRAM max (torch / smi) | RAM min pendant | AQT | Quantif. à la volée | Verdict |
|---|---|---:|---:|---|---:|---:|---|---:|---:|---|---|
| I30 | Instrumental | 30 s | 30,0 s | completed | 30,1 s | 35,4 s | 3 152 / 3 347 MiB | 151 Mo | 677 | non | **TEST RÉUSSI** |
| I60 | Instrumental | 60 s | 60,0 s | completed | 35,0 s | 41,6 s | 3 200 / 3 411 MiB | 460 Mo | 677 | non | **TEST RÉUSSI** |
| I90 | Instrumental | 90 s | 90,0 s | completed | 34,4 s | 41,6 s | 3 256 / 3 511 MiB | 98 Mo | 677 | non | **TEST RÉUSSI** |
| V30 | Vocal | 30 s | 30,0 s | completed | 34,7 s | 38,0 s | 3 157 / 3 353 MiB | 322 Mo | 677 | non | **TEST RÉUSSI** |
| V60 | Vocal | 60 s | 60,0 s | completed | 28,0 s | 38,7 s | 3 202 / 3 431 MiB | 375 Mo | 677 | non | **TEST RÉUSSI** |
| V90 | Vocal | 90 s | 90,0 s | completed | 31,2 s | 43,2 s | 3 257 / 3 533 MiB | 368 Mo | 677 | non | **TEST RÉUSSI** |

Aucun TEST ÉCHOUÉ, NON EFFECTUÉ ni BLOQUÉ.

## Contrôle audio (mesures réelles)

| Test | Fs | Canaux | NaN/Inf | Pic | RMS | Écrêtés | Silences ≥ 0,5 s | max_step |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| I30 | 48 kHz | 2 | 0 | -1,0 dBFS | -22,28 | 0 | 0 | 0,087 |
| I60 | 48 kHz | 2 | 0 | -1,0 dBFS | -17,95 | 0 | 0 | 0,060 |
| I90 | 48 kHz | 2 | 0 | -1,0 dBFS | -18,31 | 0 | 0 | 0,187 |
| V30 | 48 kHz | 2 | 0 | -1,0 dBFS | -18,85 | 0 | 0 | 0,153 |
| V60 | 48 kHz | 2 | 0 | -1,0 dBFS | -15,09 | 0 | 0 | **0,541** |
| V90 | 48 kHz | 2 | 0 | -1,0 dBFS | -16,26 | 0 | 0 | **0,472** |

- Aucun échantillon non fini, aucun écrêtage, aucun silence involontaire ≥ 0,5 s, durées exactes.
- `max_step` élevé sur les vocales 60/90 s : **indice** de discontinuités - cohérent avec les artefacts vocaux déjà documentés ; à confirmer à l'écoute.
- Les WAV sont valides techniquement ; **la qualité musicale n'est pas validée** par ces mesures.

## Tableau comparatif des ressources

| Indicateur | Min | Max | Tendance |
|---|---:|---:|---|
| Chargement du moteur | 28,0 s | 35,0 s | stable |
| Génération | 35,4 s | 43,2 s | stable avec la durée |
| VRAM pic torch | 3 152 MiB | 3 257 MiB | +105 MiB sur 6 runs, pas de croissance monotone |
| VRAM pic système (smi) | 3 347 MiB | 3 533 MiB | stable (carte 6 141 MiB) |
| Private du processus | ~10,9 Go | ~11,0 Go | constant |
| RAM disponible minimale pendant un job | 98 Mo | 460 Mo | ponctuel, aucune fuite progressive |
| RAM avant job | 4 926 MiB | 7 169 MiB | récupérée entre les jobs |

**Absence de fuite progressive :** chaque génération tourne dans un processus moteur neuf ; la VRAM revient au repos avant le job suivant et la RAM disponible remonte entre les runs. Aucune croissance monotone observée.

**Quantification à la volée :** absente sur les six runs (`quantize_applied: false`, 677 paramètres AQT restaurés, 0 clé manquante).

## Anomalies et corrections

- Aucune anomalie fonctionnelle.
- Correction cosmétique uniquement : `SyntaxWarning` d'échappement dans la docstring de mon script de test (`\p`), corrigée en chaîne brute - sans effet sur les résultats.

## Vérification de la libération des ressources

- Après chaque job : VRAM système revenue au repos (`gpu_idle_after: true`), verrou GPU libéré, job suivant exécuté sans conflit.
- Les écarts de RAM disponible entre jobs correspondent au cache système, pas à une rétention du moteur.

## Limites identifiées

- RAM très tendue pendant les jobs (98-460 Mo disponibles) : ne rien lancer en parallèle.
- Une seule seed par cas, une seule quantification (Q8 INT8), backend CUDA 12.6.
- La qualité audio (artefacts, intelligibilité) n'est pas jugée automatiquement.

## Verdict global

**Six générations sur six techniquement réussies**, sans quantification à la volée, sans fuite mémoire progressive, avec des fichiers audio valides (48 kHz, stéréo, sans NaN, sans écrêtage, durées exactes) et une libération correcte du GPU. Les six WAV sont conservés pour écoute humaine ; la qualité musicale reste à évaluer.
