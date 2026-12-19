# PHASE 2.1 - VALIDATION DES JOBS, DE L'ANNULATION ET DU VERROU GPU

**Date :** 2026-12-19 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Mode :** validation réelle (aucune inspection de code seule), serveurs temporaires uniquement, aucun serveur permanent.
**Aucun fichier existant supprimé, aucune installation externe modifiée, aucun modèle téléchargé.**

## Conditions générales

- Harnais : `tests\phase21_integration.py` (client MCP STDIO réel, une instance serveur par client).
- Moteur utilisé : Stable Audio Open Small (8 s ou 4 s par génération) - court et représentatif.
- Logs conservés : `C:\LOCAL_AI\logs\phase21.log` (première exécution), `C:\LOCAL_AI\logs\phase21-t3-retry.log` (relance T3).
- Ressources au démarrage de chaque test : RAM disponible 5 625-6 686 MiB, VRAM occupée 0 MiB.

## Résultats

| Test | Verdict | Preuve réelle |
|---|---|---|
| T1 - annulation d'un job en attente | **TEST RÉUSSI** | job1 `running` pendant que job2 était `queued` ; `cancel_job(job2)` → `cancelled` ; job1 `completed`, job2 `cancelled`, **aucun WAV ni log créé** pour job2 |
| T2 - annulation d'un job en cours | **TEST RÉUSSI** | job `running` annulé → `cancelled`, processus moteur terminé (returncode 1), **aucun WAV**, aucun fichier temporaire, GPU à **0 MiB** après ~5 s, job suivant `completed` (verrou libéré) |
| T3 - concurrence inter-processus | **TEST ÉCHOUÉ puis RÉUSSI après correction** | 1re exécution : job2 `failed` - « verrou GPU indisponible » après 30 s d'attente alors que job1 tenait le verrou 77 s. Correction du timeout → relance : job1 22:08:27→22:09:49, job2 22:09:50→22:10:54, **aucun chevauchement**, deux WAV valides (11,89 s, 44,1 kHz, 2 canaux), JSON des jobs intacts |
| T4 - cohérence après erreur | **TEST RÉUSSI** | commande en échec → `failed` (code 2) ; sortie absente → `failed` (« sortie attendue absente ») ; plancher RAM → `failed` explicite (6 782 MiB < seuil) ; job réel suivant `completed` (verrou libre) |

Aucun test **NON EFFECTUÉ** ni **BLOQUÉ**.

## Anomalies et corrections

1. **Timeout du verrou GPU trop court (défaut réel, reproduit par T3).** Le verrou inter-processus fonctionnait (aucun chevauchement GPU, aucune corruption), mais `gpu_lock_timeout_s = 30` faisait échouer le job en attente au lieu de le laisser attendre la fin d'une génération de 77 s.
   **Correction :** `gpu_lock_timeout_s` porté à 900 s (aligné sur `max_job_seconds`) dans `config\audio-mcp.json`. T3 repassé avec succès.
2. **Contrôle de chevauchement du harnais** affinait mal les jobs jamais démarrés (`started = null`) : corrigé dans le script de test (uniquement), pas dans le serveur.

## Ressources utilisées

- VRAM : pic des générations Stable Audio 2 679 MiB (mesuré par torch), retour à 0 MiB après chaque test.
- RAM : disponible 5,6-6,7 Go au démarrage de chaque test ; aucun arrêt de sécurité.
- Jobs créés : 8 au total (4 réels réussis, 2 annulés, 2 échecs contrôlés + 1 échec de verrou conservé comme preuve).
- Sorties : 3 WAV dans `C:\LOCAL_AI\outputs\audio\<job_id>\` (conservés), aucun WAV pour les jobs annulés/échoués.

## Limitations restantes

- L'annulation termine le processus runner (`terminate()`) : la libération VRAM dépend de la sortie du processus enfant, constatée à 0 MiB en ~5 s mais non instrumentée en continu.
- Course théorique entre le passage à `running` et l'affectation du processus (`_current_process`) : une annulation dans cette fenêtre de < 1 s poserait `cancel_requested` sans pouvoir terminer immédiatement. Non observée pendant les tests.
- Horodatage des jobs à la seconde ; RAM disponible non échantillonnée pendant les jobs (mesures avant/après).
- Le test du plancher RAM a utilisé une configuration en mémoire (fichier inchangé).

## Conclusion

La gestion des jobs est cohérente sur les quatre axes testés : annulation en attente et en cours réellement fonctionnelles, verrou GPU inter-processus efficace (un seul moteur à la fois, sans corruption), et reprise propre après erreur. Le seul défaut trouvé (timeout du verrou) a été corrigé et revalidé.
