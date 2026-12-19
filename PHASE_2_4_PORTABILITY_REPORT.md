# PHASE 2.4 - PORTABILITÉ ET INSTALLATION PROPRE

**Date :** 2026-12-19/20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Installation simulée :** `C:\LOCAL_AI\portability-test\install` (D: n'existe pas sur cette machine - substitution documentée)
**Aucun modèle déplacé ni téléchargé, aucun environnement existant modifié, aucun fichier supprimé.**

## Environnement du test

| Élément | Valeur |
|---|---|
| Interpréteur de base | Python 3.14.10 (système), utilisé uniquement pour créer le venv (pratique standard) |
| Environnement d'exécution | `C:\LOCAL_AI\portability-test\venv` - **1 seul paquet (pip)**, aucun paquet global hérité |
| Dépendances du projet | **aucune** (bibliothèque standard uniquement) |
| Configuration de test | `portability-test\audio-mcp-no-models.json` (moteurs pointant vers des chemins absents `X:/portability/absent/...`) |
| Racine de stockage de test | `AUDIO_MCP_ROOT=C:\LOCAL_AI\portability-test\root` |

## T1 - Installation dans un environnement propre : **TEST RÉUSSI**

Commandes :
```powershell
python -m venv C:\LOCAL_AI\portability-test\venv
# aucune dépendance à installer : le serveur est stdlib-only
& ...\venv\Scripts\python.exe ...\install\scripts\run_server.py
```
- Installation reproductible : aucune dépendance implicite (aucun import tiers dans le code serveur).
- Version minimale documentée : Python ≥ 3.10 (testé 3.14.10 ici, 3.12.16 dans les moteurs).
- Démarrage sans modèle : oui.
- **13/13 outils MCP exécutés** via un client JSON-RPC réel : 8 outils de diagnostic `ok`, 5 outils de génération/suivi avec erreurs attendues ou réponses vides contrôlées (`get_job`/`cancel_job` → erreur explicite « job inconnu », `list_jobs` → liste vide, `generate_*` → erreur explicite).

## T2 - Indépendance des chemins : **TEST RÉUSSI**

- Code copié dans un autre répertoire (`portability-test\install`), exécuté avec une configuration et une racine de stockage distinctes.
- Aucune constante machine dans le code (les chemins vivent dans `config\audio-mcp.json`, remplaçable par `AUDIO_MCP_CONFIG`, et dans les variables d'environnement).
- Les sorties et journaux sont créés **uniquement** sous `AUDIO_MCP_ROOT` (`root\jobs`, `root\logs`, `root\outputs\audio`).
- Aucun fichier écrit dans le dossier du harness (vérifié après les tests : aucun fichier récent dans le projet OpenCode).
- Les modèles peuvent rester à leur emplacement actuel : `local_path` du registre accepte les chemins absolus, relatifs ou `%VARIABLE%` (voir T5).

## T3 - Absence de modèles : **TEST RÉUSSI**

Avec les moteurs pointant vers des chemins absents :

| Outil | Résultat observé |
|---|---|
| `health_check` | `ok`, racine = racine de test |
| `list_engines` | 2 moteurs détectés - `configured: true` (chemins définis), `ready: false` (chemins absents) |
| `check_engine_status` | état `missing` (après correction, voir anomalies) - 4 chemins absents |
| `list_models` | registre affiché (voir limite ci-dessous) |
| `get_storage_info` | racines de stockage avec existence et espace disque |
| `generate_ace_step` instrumental | **erreur explicite** : `ConfigError: chemin introuvable pour engines.ace_step.python : X:\portability\absent\...` |

**Limite honnête :** le registre livré contient les chemins absolus de cette machine ; la configuration de test n'a remplacé que les chemins des moteurs, donc `list_models` voit réellement les modèles présents. La démonstration de relocalisation du registre est faite en T5 (résolution `%VARIABLE%`).
Note : sans `instrumental=true`, la validation des paroles passe avant le contrôle du moteur (« lyrics requis ») - c'est une validation de paramètres légitime, mais le message n'indique alors pas l'absence de modèle.

## T4 - Intégration harness : **TEST RÉUSSI**

Deux clients MCP indépendants, sans modifier aucune configuration existante :
1. **Client Python** (JSON-RPC brut sur STDIO) : initialize, tools/list, 13 outils.
2. **Client Node.js** (`node_client.js`, seconde implémentation indépendante) : `server: local-audio-mcp 0.1.0`, **13 outils découverts**, `health_check` = ok.
3. **HTTP** : couvert par les tests unitaires (`initialize` + `tools/list` en POST `/mcp`, GET → 405).

OpenCode lui-même n'a pas été reconfiguré (interdit par la mission) ; les configurations de test sont temporaires et locales au processus.

## T5 - Gestionnaire de modèles : **TEST RÉUSSI**

Dans l'installation propre :
- `list` : 5 modèles du manifeste.
- `status` : tailles comparées au registre.
- `deps` : `t5-base: present` + `env-sfx` signalé comme dépendance externe.
- `download --dry-run` : URLs affichées, **aucun téléchargement** ; hôtes limités à Hugging Face (sources déclarées).
- **Chemins configurables démontrés** : `local_path: "%TEST_SAOS_SNAPSHOT%"` → `missing 0/2 fichiers` sans la variable, `present 2/2 fichiers` avec la variable.

## T6 - Reproductibilité

### Prérequis

| Composant | Obligatoire | Optionnel | Détail |
|---|---|---|---|
| Serveur MCP | Python ≥ 3.10 | - | aucune dépendance, aucun GPU |
| ACE-Step INT8 | `env-music` (Python 3.12, torch 2.7.1+cu126), recon. CUDA 12.6, RTX 4050 6 Go (ou plus), ~16 Go RAM, dépôt ACE-Step, snapshot ACE-Step (config, VAE, encodeur texte), checkpoint INT8 3,0 Gio | - | RAM très tendue mesurée (98-460 Mo disponibles au pic) |
| Stable Audio | `env-sfx` (torch 2.7.1+cu126), checkout `stable-audio-tools`, SAOS 1,56 Go + t5-base 0,83 Go, cache HF local | GPU (fonctionne sur CPU, plus lent) | limite native 11,89 s |
| Earshot | - | serveur MCP séparé | aucune copie dans ce projet |

### Procédure d'installation sur une machine Windows vierge

1. Installer Python ≥ 3.10 (3.14 testé) et éventuellement un GPU NVIDIA avec pilote CUDA 12.x pour les moteurs.
2. Copier le dossier `audio-mcp` (code seulement, sans modèles) où souhaité.
3. `python scripts\run_server.py --validate-config` → vérifier que les chemins signalés sont ceux de la nouvelle machine.
4. Éditer `config\audio-mcp.json` (ou définir les variables `AUDIO_MCP_*`) avec les chemins locaux des moteurs.
5. `python scripts\model_manager.py list` puis `status` → vérifier les modèles présents ; télécharger uniquement le nécessaire (`download --model <id> --yes`, jamais automatique).
6. Connecter le harness : STDIO (`python scripts\run_server.py`) ou HTTP (`--transport http`, `http://127.0.0.1:8765/mcp`).
7. Pour les générations : installer séparément les environnements des moteurs (voir leurs rapports) - le serveur démarre et diagnostique sans eux.

## Anomalies trouvées et corrections

1. **Registre JSON avec BOM UTF-8 rejeté** (cas réel : réécriture par PowerShell) → `models.py` et `config.py` lisent désormais en `utf-8-sig`. Revalidé.
2. **Libellé d'état trompeur** : un moteur configuré mais absent affichait `unconfigured` → nouvel état `missing`. Test unitaire mis à jour, 20/20 verts.

## Limites de portabilité

- Le registre livré contient les chemins absolus de la machine d'origine : sur une autre machine, les éditer ou utiliser des `%VARIABLES%`.
- Versions torch hétérogènes entre moteurs : elles ne concernent pas le serveur (stdlib).
- Le venv de test a été créé depuis l'interpréteur système (pratique standard) ; le serveur n'a tourné qu'avec le venv (aucun paquet global hérité).
- La connexion OpenCode réelle n'a pas été testée (configuration interdite) ; deux implémentations clientes indépendantes l'ont été.

## Verdict

**T1 à T5 : TEST RÉUSSI.** Le serveur s'installe dans un environnement Python propre sans dépendance cachée, démarre sans modèle, respecte des chemins entièrement configurables et fonctionne depuis un autre répertoire. Deux défauts réels (BOM, libellé d'état) ont été trouvés par ces tests et corrigés. Aucune installation existante n'a été modifiée.
