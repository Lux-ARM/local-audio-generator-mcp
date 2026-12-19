# Installation

## Prérequis

- Windows (testé), ou tout OS avec Python ≥ 3.10.
- Python 3.10+ (le serveur n'utilise que la bibliothèque standard ; testé avec 3.14.10).
- Les moteurs audio (facultatifs pour démarrer) : leurs environnements restent séparés.

## Installation du serveur

```powershell
git clone <dépôt> C:\LOCAL_AI\infrastructure\audio-mcp   # ou copier le dossier
cd C:\LOCAL_AI\infrastructure\audio-mcp
python scripts\run_server.py --validate-config            # vérifie la configuration
python -m unittest discover -s tests                      # tests de protocole
```

Aucune dépendance Python à installer pour le serveur lui-même.

## Moteurs (facultatifs, déjà installés sur cette machine)

| Moteur | Environnement | Poids |
|---|---|---|
| ACE-Step | `_TOOLS\audio-models\env-music` (torch CUDA 12.6) | 5,9 Go (HF) + INT8 3,0 Go |
| Stable Audio | `_TOOLS\audio-models\env-sfx` | 1,56 Go + t5-base 0,83 Go |

Les chemins se configurent dans `config\audio-mcp.json` (voir CONFIGURATION.md). Le serveur
fonctionne sans eux : `list_engines` les signale simplement comme non configurés/absents.

## Seconde machine

1. Copier ou cloner `audio-mcp` (code uniquement - aucun modèle).
2. Installer Python ≥ 3.10.
3. Éditer `config\audio-mcp.json` avec les chemins locaux des moteurs.
4. Lancer `python scripts\run_server.py --validate-config`.
5. Télécharger uniquement les modèles voulus : `python scripts\model_manager.py download --model <id> --yes`
   (ou laisser le serveur démarrer sans modèle : les outils de diagnostic fonctionnent).
6. Connecter le harness (voir HARNESS_INTEGRATION.md).
