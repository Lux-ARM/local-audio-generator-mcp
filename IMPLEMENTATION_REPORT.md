# RAPPORT D'IMPLÉMENTATION - LOCAL AUDIO MCP

**Date :** 2026-12-19 · **Emplacement :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Aucune installation existante modifiée, aucun poids supprimé, aucune configuration OpenCode changée.**

## 1. Phases terminées

| Phase | Contenu | État |
|---|---|---|
| P0 | Structure `src/ adapters/ models/ jobs/ storage/ config/ tests/ scripts/ docs/`, configuration centralisée avec validation des chemins, aucune constante machine dans le code | **terminée** |
| P1 | Serveur MCP autonome (STDIO + Streamable HTTP), 8 outils de diagnostic fonctionnant sans modèle | **terminée** |
| P2 | Registre JSON (5 modèles réels) + `scripts/model_manager.py` (list/info/status/verify/deps/download avec dry-run) | **terminée** (aucun téléchargement réel exécuté) |
| P3 | Adaptateur ACE-Step (INT8 préquantifié et mode Python de référence), générations instrumentale **et** vocale vérifiées | **terminée** |
| P4 | Adaptateur Stable Audio Open Small, import `stable_audio_tools` résolu sans PYTHONPATH global, limite 11,89 s appliquée | **terminée** |
| P5 | Gestionnaire de jobs : id unique, états, logs, métadonnées, sortie, erreurs, verrou GPU unique, plancher RAM | **terminée** |
| P6 | Tests du serveur (20 tests unitaires) + tests réels des moteurs | **terminée** |

## 2. Fonctionnalités réellement opérationnelles

- Serveur MCP sans dépendance (stdlib) qui démarre **sans aucun modèle**, en STDIO (`python scripts/run_server.py`) et en HTTP (`--transport http`, POST `/mcp`).
- Outils de diagnostic : `health_check`, `list_engines`, `check_engine_status`, `check_dependencies`, `list_models`, `get_model_info`, `check_model_status`, `get_storage_info`.
- Outils de génération et de suivi : `generate_ace_step` (modes `int8` et `python`), `generate_stable_audio`, `get_job`, `list_jobs`, `cancel_job`.
- Registre déclaratif de 5 modèles avec état local calculé (tous `present`, tailles exactes vérifiées).
- Gestionnaire de modèles avec sources déclarées, hôtes HF contrôlés, reprise `.part`, vérification de taille/SHA.
- File de jobs séquentielle persistée en JSON sous `C:\LOCAL_AI\jobs`, sorties sous `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav`, logs sous `C:\LOCAL_AI\logs`.
- Adaptateur ACE-Step : DiT INT8 chargé par `meta` + `assign=True` (677 paramètres quantifiés, **0 clé manquante, aucun `quantize_`**), seed et durée transmis, libération GPU standard du pipeline.
- Adaptateur Stable Audio : import isolé via `sys.path` dans le runner, cache HF local forcé hors-ligne, refus au-delà de 11,89 s.

## 3. Tests réussis

**Suite serveur : 20/20 (`python -m unittest discover -s tests`)** - démarrage, initialize, tools/list, health_check, list_engines, check_engine_status, check_dependencies, list_models, get_model_info, check_model_status, erreur de modèle inconnu, get_storage_info, validations de génération (durée hors limites, job inconnu), transport STDIO, transport HTTP (initialize + tools/list + GET 405), configuration (racine dérivée, override d'environnement, chemins non configurés), registre (schéma, état réel, modèle inconnu).

**Tests réels des moteurs (via le serveur MCP, jobs séquentiels) :**
| Test | Résultat mesuré |
|---|---|
| ACE-Step INT8 instrumental 20 s | completed · WAV 20,0 s · chargement 35,8 s · génération 35,6 s · VRAM max 3 150 MiB |
| ACE-Step INT8 vocal 20 s (seed 43, paroles FR) | completed · WAV 20,0 s · chargement 33,7 s · génération 42,2 s · VRAM max 3 152 MiB |
| Stable Audio 8 s (hors-ligne) | completed · WAV 11,89 s natif · chargement 37,7 s · génération 6,1 s · VRAM max 2 679 MiB |

## 4. Échecs et incidents rencontrés (corrigés)

1. **Encodage du pipe STDIO** : sortie non UTF-8 sur Windows → serveur corrigé (stdout UTF-8 forcé). Test de non-régression inclus.
2. **Outil `list_jobs`** : argument `required` manquant dans le helper → corrigé.
3. **Téléchargement involontaire de t5-base (0,83 Go)** lors du premier test Stable Audio : le cache HF de l'utilisateur n'était pas transmis. **Corrigé** : `HF_HOME` vers le cache local existant + `HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1`. Vérifié : delta de cache = 0 octet à la relance. Le doublon téléchargé est resté en place (`~\.cache\huggingface`, 0,84 Go) - **rien n'a été supprimé**.
4. **Client de test planté sur la console cp1252** après soumission d'un job (le job lui-même s'est terminé correctement) → sortie UTF-8 forcée dans le script de fumée.

## 5. Dépendances

- Serveur : Python ≥ 3.10, bibliothèque standard uniquement (testé avec 3.14.10).
- Moteur ACE-Step : `env-music` (torch 2.7.1+cu126) + dépôt `ace-step-1.5` (ajouté à `PYTHONPATH` du seul processus enfant).
- Moteur Stable Audio : `env-sfx` + checkout `stable-audio-tools` (inséré dans `sys.path` par le runner).
- Earshot : serveur MCP séparé, non utilisé par ce code.

## 6. Chemins

- Code : `C:\LOCAL_AI\infrastructure\audio-mcp`
- Config : `C:\LOCAL_AI\infrastructure\audio-mcp\config\audio-mcp.json`
- Registre : `C:\LOCAL_AI\infrastructure\audio-mcp\models\registry.json`
- Sorties : `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav`
- Jobs : `C:\LOCAL_AI\jobs\<job_id>.json` · Logs : `C:\LOCAL_AI\logs\<job_id>.log`
- Runners : `audio-mcp\adapters\ace_step\runner_generate.py`, `audio-mcp\adapters\stable_audio\runner_generate.py`
- Poids : inchangés (hf-cache audio, laboratoire INT8)

## 7. Limitations

- Streamable HTTP : mode sans état, réponses JSON uniquement (pas de notifications SSE serveur, pas de session, GET/DELETE → 405).
- Annulation d'un job en cours : implémentée mais **non testée en conditions réelles**.
- Un job = un chargement complet du moteur (~35-40 s) : pas de worker persistant (politique un seul job GPU).
- ACE-Step GGUF (acestep.cpp) : pas d'adaptateur (hors périmètre validé de cette implémentation).
- Le checkpoint INT8 reste un format de laboratoire (`weights_only=False`, config torchao INT8 v1 dépréciée).
- Pas d'authentification sur le transport HTTP (réservé à 127.0.0.1).
- La VRAM n'est relevée que par torch (pic du processus) - pas d'échantillonneur système pendant les jobs.
- Le serveur n'a pas été enregistré dans `opencode.jsonc` (interdit par la mission) : voir HARNESS_INTEGRATION.md.

## 8. Points restant à valider

1. Usage multi-clients simultanés du transport HTTP.
2. Annulation d'un job en cours d'exécution.
3. Téléchargement réel d'un modèle (seul le dry-run a été exécuté).
4. Intégration en production du checkpoint INT8 (poids BF16 conservés).
5. Adaptateur ACE-Step GGUF.
6. Installation sur une seconde machine.
7. Écoute humaine des WAV produits (qualité).

Aucune implémentation supplémentaire ne sera faite sans validation.
