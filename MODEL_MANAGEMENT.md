# Gestion des modèles

## Registre déclaratif

`models\registry.json` liste chaque modèle :

| Champ | Rôle |
|---|---|
| `id`, `name`, `description` | identification |
| `engine` | moteur qui le consomme (`ace_step`, `stable_audio`) |
| `version` | révision ou version locale |
| `capabilities` | `sfx`, `ambience`, `short_music`, `music`, `instrumental`, `vocal`, `text_encoder` |
| `source`, `download_url` | origine officielle (URL de téléchargement de base) |
| `files[{name,size,sha256}]` | fichiers attendus, taille exacte, empreinte si connue |
| `license` | licence |
| `dependencies` | autres modèles ou environnements requis |
| `local_path` | chemin local (résolu par la configuration) |
| `status` | état déclaré (`declared`) - l'état réel est calculé |

L'état réel (`present`, `partial`, `missing`) est calculé en comparant les fichiers du disque au
registre ; il n'est jamais stocké en dur.

## Gestionnaire

```powershell
python scripts\model_manager.py list
python scripts\model_manager.py info stable-audio-open-small
python scripts\model_manager.py status [--model <id>]
python scripts\model_manager.py verify [--model <id>] [--sha]
python scripts\model_manager.py deps   [--model <id>]
python scripts\model_manager.py download --model <id> [--file <nom>] [--dry-run] [--yes]
```

- `download` exige `--yes` ; `--dry-run` affiche les URL sans télécharger.
- Téléchargement uniquement depuis les URL déclarées, hôtes Hugging Face autorisés.
- Reprise par HTTP `Range` (`.part`) ; vérification de taille (et SHA-256 si déclaré) avant renommage.
- Un modèle n'est « prêt » qu'après vérification réussie.

## Modèles gérés sur cette machine

| id | moteur | taille | état |
|---|---|---:|---|
| stable-audio-open-small | stable_audio | 1,56 Go | present |
| t5-base | stable_audio | 0,83 Go | present |
| ace-step-1.5 | ace_step | 5,89 Go | present |
| ace-step-int8-dit | ace_step | 3,00 Go | present |
| acestep-gguf-q8 | ace_step | 4,08 Go | present |

Earshot gère ses propres modèles (`earshot doctor --fetch`) : ils ne sont pas dupliqués ici.
