# PHASE 2.2 - PERSISTANCE ET RÉCUPÉRATION

**Date :** 2026-12-19 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Mode :** validation réelle par redémarrage du serveur (EOF STDIO = arrêt propre), aucun serveur permanent.
**Aucun fichier supprimé ; jobs de test identifiables ; aucune installation externe modifiée.**

Logs conservés : `C:\LOCAL_AI\logs\phase22.log` (1re exécution), `C:\LOCAL_AI\logs\phase22-retry.log` (après corrections).

## Résultats

| Test | 1re exécution | Après corrections |
|---|---|---|
| T1 - persistance d'un job terminé | **TEST RÉUSSI** | **TEST RÉUSSI** |
| T2 - persistance d'un job échoué | **TEST RÉUSSI** | **TEST RÉUSSI** |
| T3 - récupération d'un job interrompu | **TEST RÉUSSI** | **TEST RÉUSSI** |
| T4 - intégrité des métadonnées | vérifié dans T1/T2/T3 (`meta_manquants: []`) | idem |
| T5 - cohérence des fichiers | **TEST ÉCHOUÉ** | **TEST RÉUSSI** |

Aucun test NON EFFECTUÉ ni BLOQUÉ.

## Procédures et résultats observés

### T1 - job terminé
Génération Stable Audio (8 s, seed 51) → `completed` ; arrêt propre du serveur (fermeture de stdin) ; redémarrage ; `get_job` → **`completed`**, WAV présent, **taille identique** (2 097 196 octets), en-tête RIFF valide, métadonnées complètes.

### T2 - job échoué
Job de test avec commande en échec (`sys.exit(2)`) → `failed` ; redémarrage ; `get_job` → **`failed`**, erreur conservée à l'identique (« code de sortie 2 »), métadonnées complètes.

### T3 - job interrompu
Génération Stable Audio (8 s, seed 61) démarrée → `running` ; arrêt propre du serveur pendant l'exécution ; redémarrage ; `get_job` → **`failed`** avec l'erreur explicite « serveur arrêté pendant le job » (jamais `completed`). GPU à 0 MiB, verrou libéré, job suivant `completed`.
- 1re exécution : le processus moteur avait survécu au serveur et écrit un WAV complet après coup (GPU à 0 MiB au moment de la mesure car le chargement CPU précède l'usage VRAM).
- Après correction : **`wav_existe_apres: false`** - le processus moteur est terminé avec le serveur, aucun WAV posthume.

### T4 - métadonnées
Vérifié sur les enregistrements après redémarrage : `job_id`, `engine`, `parameters` (prompt, seed, durée, steps…), `created`/`started`/`ended`, `status`, `output_path`, `log_path`, `error` - **aucun champ manquant** dans les trois cas (T1, T2, T3).

### T5 - cohérence des fichiers
24 enregistrements de jobs vérifiés après correction : aucun job `completed` sans WAV, aucun WAV invalide, aucun JSON corrompu.
Un avertissement subsiste : le job `20261219-232219-5bb6a8e0` (interrompu avant la correction) garde un WAV résiduel avec le statut `failed` - il n'est **pas** référencé comme une réussite, et le fichier a été conservé (aucune suppression).

## Défauts identifiés et corrections

1. **État récupéré non persisté** : au redémarrage, le job interrompu était marqué `failed` en mémoire mais le fichier JSON restait `running`. → `JobManager._load_existing()` réécrit maintenant l'enregistrement récupéré (`failed` + erreur + horodatage de fin). 20/20 tests unitaires toujours verts.
2. **Processus moteur orphelin** : à l'arrêt du serveur, l'enfant pouvait continuer et produire un WAV. → `atexit` dans `JobManager` termine le processus enfant à la sortie normale du serveur. Validé par T3 (aucun WAV posthume).

## Limitations restantes

- L'arrêt testé est propre (EOF) ; sur un arrêt forcé (`kill`, coupure), `atexit` ne s'exécute pas - le processus enfant peut survivre et le WAV résiduel reste possible (jamais marqué réussi).
- Les horodatages des jobs sont à la seconde.
- Le WAV résiduel du job pré-correction est conservé volontairement.
- La qualité audio des WAV de test n'a pas été écoutée (tests de persistance uniquement).

## Conclusion

Après redémarrage, le registre des jobs est cohérent (états et erreurs persistés), les sorties terminées restent accessibles et intactes, et aucune génération interrompue n'est présentée comme réussie. Les deux défauts trouvés sont corrigés et revalidés.
