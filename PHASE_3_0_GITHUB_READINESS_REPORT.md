# PHASE 3.0 - AUDIT DE PRÉPARATION À GITHUB

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Mode :** audit de préparation uniquement. **Aucun dépôt GitHub créé, aucun commit, aucun push, aucune configuration Git modifiée.**
**Méthode :** chaque contrôle marqué « exécuté » a été fait par commande réelle (inventaire disque, recherche de motifs, validation des motifs d'ignore dans un dépôt jetable en TEMP, état git/gh, tests unitaires). Le reste est explicitement une recommandation.

## 1. Inventaire réel des fichiers

| Catégorie | Fichiers | Taille |
|---|---|---|
| Source serveur | `src\audio_mcp\{__init__,config,models,tools,server,jobs,adapters}.py` | ~50 Ko |
| Adaptateurs moteurs | `adapters\ace_step\runner_generate.py`, `adapters\stable_audio\runner_generate.py` | ~12 Ko |
| Scripts | `scripts\{run_server,model_manager,smoke_engines}.py` | ~15 Ko |
| Tests | `tests\{test_protocol,test_config,phase21_integration,phase22_persistence,phase23_ace_stability,phase23_analyze_wav}.py` | ~45 Ko |
| Manifestes | `models\registry.json` (local), `models\models.example.json` (public, nouveau), `models\models.local.json` (local, nouveau) | ~15 Ko |
| Configuration | `config\audio-mcp.json` (locale), `config\audio-mcp.example.json` (publique, nouvelle) | ~3 Ko |
| Documentation | 6 docs racine + `docs\INT8_QUANTIZATION.md` + rapports de phases + `IMPLEMENTATION_REPORT.md` | ~70 Ko |
| Données d'exécution | `.cache\acestep\progress_estimates.json`, `jobs\` et `storage\` (vides) | ~1,4 Ko |
| Caches | `__pycache__\*.pyc` | ~115 Ko |
| Résultats de tests locaux | `tests\phase23_results.json` (contient des chemins machine) | ~11 Ko |

**Aucun fichier > 100 Ko** hors caches : aucun poids de modèle ne peut être ajouté accidentellement sans que le `.gitignore` (vérifié) l'arrête.

## 2. Protection des modèles

- Aucun `safetensors`, `gguf`, `pth`, `pt`, `ckpt`, `onnx`, `bin` **dans le projet** (inventaire complet ci-dessus).
- Les poids réels vivent dans `_TOOLS\audio-models\hf-cache` et `ace-step-int8-prequantized-lab` - **hors du dépôt**, jamais copiés ni déplacés.
- `.gitignore` couvre toutes ces extensions (vérifié par `git check-ignore` réel : `int8-dit-state.pth` ignoré).
- Le checkpoint INT8 local est un **artefact dérivé, non distribué** ; il n'apparaît que dans `models.local.json` (ignoré).

## 3. Protection des données locales

Recherche exécutée sur tous les fichiers texte du projet :

| Élément | Résultat réel |
|---|---|
| Tokens GitHub / clés API / mots de passe | **aucun motif détecté** (ghp_, gho_, sk-, api_key, password, secret, Bearer) |
| Fichiers `.env` / `tk.txt` / tokens | **aucun** dans le projet |
| Chemins absolus du profil utilisateur | présents dans `config\audio-mcp.json`, `models\registry.json` (tous deux **ignorés par Git**) ; présents dans `tests\phase21/22/23` → **corrigés** : les scripts de test dérivent désormais leurs chemins de la configuration |
| WAV / historiques de génération | aucun dans le projet (sorties sous `C:\LOCAL_AI\outputs`) |
| Journaux personnels | aucun dans le projet (logs sous `C:\LOCAL_AI\logs`) |

Aucune valeur de secret n'a été affichée. L'état `gh` (compte `Lux-ARM`) est signalé sans exposer le token.

## 4. Manifestes

Séparation préparée :

| Fichier | Rôle | Versionné ? |
|---|---|---|
| `models\models.example.json` | **manifeste public générique** : sources officielles, licences, fichiers et tailles, chemins `%MODELS_ROOT%` | oui |
| `models\models.local.json` | **configuration locale** : chemins réels + entrée INT8 | non (ignoré) |
| `models\registry.json` | registre d'exécution actuel (lecture par le serveur) | non (ignoré) |

- Entrées publiques préparées : **ACE-Step 1.5 BF16** (DiT + VAE + encodeur Qwen3 + silence latent), **Stable Audio Open Small**, **t5-base** (encodeur requis). Sources et licences issues de nos rapports d'acquisition - aucune licence inventée.
- L'**INT8** n'est déclaré que localement ; le GGUF (moteur acestep.cpp distinct) n'est pas inclus dans le manifeste public de ce MCP.
- `MODEL_MANAGEMENT.md` décrit le gestionnaire `scripts\model_manager.py` (list/info/status/verify/deps/download avec reprise et SHA-256 quand disponible, hôtes Hugging Face uniquement, jamais de téléchargement automatique au démarrage).

## 5. Préparation Git

Créés (aucun dépôt initialisé) :
- `.gitignore` - **motifs vérifiés réellement** dans un dépôt jetable : config locale, registres locaux, résultats de tests, `__pycache__`, `.cache`, `jobs/`, `outputs/`, `*.wav`, `*.pth`, `*.safetensors`, `*.gguf`… sont ignorés ; `src/` et `README.md` restent publiables.
- `.gitattributes` - fins de ligne normalisées, binaires audio/poids déclarés binaires.
- `config\audio-mcp.example.json` - modèle public sans chemin machine.

Recommandations :
- `LICENSE` : **à choisir ultérieurement** (aucune licence du code du MCP n'a été décidée ; ne pas en inventer).
- `README.md` : déjà adapté ; ajouter badges/CI plus tard si un dépôt est créé.
- Versionnement : SemVer pour le code (`0.1.0` → `0.2.0` à la prochaine phase) ; le champ `version` des manifestes est incrémenté dès qu'une entrée change (source, taille, licence) avec une note dans le rapport de version.

## 6. Multi-harness (vérifié)

| Critère | Constat réel |
|---|---|
| Indépendance d'OpenCode | `grep` du code : **aucune** référence à OpenCode (seule la doc le cite en exemple) |
| STDIO disponible | oui (`serve_stdio`) |
| HTTP disponible | oui (`serve_http`, POST `/mcp`, mode sans état) |
| Doc sans harness imposé | oui : HARNESS_INTEGRATION donne OpenCode en exemple puis décrit tout client MCP |
| Modèles par chemins configurables | oui (`config\audio-mcp.json` / `AUDIO_MCP_*`) |
| Sorties centralisées | oui (`C:\LOCAL_AI\outputs\audio\<job_id>`) |
| Plusieurs clients sur un serveur HTTP | prévu par le transport (threadé) ; testé à un client à la fois |

**Besoins supplémentaires pour un accès distant depuis un harness cloud (non implémenté) :** le transport HTTP **n'a aucune authentification** - il ne doit être exposé que sur 127.0.0.1. Un accès distant exigerait au minimum une authentification par jeton, TLS (reverse proxy), une restriction réseau/pare-feu et une validation des origines ; rien de tel n'existe aujourd'hui.

## 7. État GitHub (vérifié, sans modification)

- `git 2.56.0.windows.4` présent ; `gh 2.103.3` présent.
- `gh auth status` : connecté à github.com, compte **Lux-ARM** (token en keyring, protocole HTTPS, scopes `gist`, `read:org`, `repo`). Aucune valeur de token affichée.
- `git config --global user.name` / `user.email` : **non configurés** - à définir avant un éventuel premier commit (non fait ici).
- Aucun dépôt créé, aucun commit, aucun push.

## 8. Risques détectés

| Risque | Impact | Mitigation appliquée |
|---|---|---|
| Chemins personnels dans config/registre | fuite de vie privée | fichiers ignorés (vérifié) |
| Résultats de tests avec chemins machine | fuite | `tests/phase2*_results.json` ignoré (vérifié) |
| Cache `.cache/acestep` | bruit | ignoré (vérifié) |
| Poids de modèles hors projet | ajout accidentel | extensions ignorées (vérifié) |
| Pas de LICENSE | ambiguïté de réutilisation | à trancher avant publication |
| HTTP sans authentification | exposition | documenté : localhost uniquement |
| Identité git absente | commit impossible | à configurer lors de la création du dépôt |

## 9. Structure GitHub proposée

```
audio-mcp/
├── .gitignore  .gitattributes
├── README.md  INSTALLATION.md  CONFIGURATION.md  MODEL_MANAGEMENT.md
├── HARNESS_INTEGRATION.md  ARCHITECTURE.md  LICENSE (à choisir)
├── config/audio-mcp.example.json
├── models/models.example.json
├── docs/INT8_QUANTIZATION.md
├── src/audio_mcp/*.py
├── adapters/{ace_step,stable_audio}/runner_generate.py
├── scripts/{run_server,model_manager,smoke_engines}.py
└── tests/test_*.py  (les scripts phase2x restent locaux : ils dépendent de la machine)
```

## 10. Points de licence restant à vérifier

- Licence du **code du MCP** : à choisir.
- Stable Audio Open Small : **Stability AI Community License** (gated - acceptation nécessaire).
- t5-base : Apache-2.0. ACE-Step : MIT (dépôt). Poids GGUF : licence à vérifier sur la carte du dépôt HF.
- Le checkpoint INT8 dérivé hérite des conditions des poids ACE-Step.

## 11. Verdict

**PRÊT À PUBLIER LE CODE** sous réserve de trois décisions humaines : choix de la LICENSE, identité git, et création du dépôt (aucune faite ici). Les modèles, secrets, chemins personnels, sorties et caches sont protégés par un `.gitignore` dont les motifs ont été vérifiés par commande réelle. Aucun poids, WAV, token ou chemin personnel ne serait publié en l'état.
