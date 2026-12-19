# Configuration

## Ordre de résolution

1. Défauts du code : racine déduite de l'emplacement du code (`audio-mcp` → `..\..` = `C:\LOCAL_AI`),
   stockage relatif à la racine.
2. Fichier JSON : `config\audio-mcp.json` (ou `AUDIO_MCP_CONFIG`).
3. Variables d'environnement (prioritaires).

Aucun chemin utilisateur n'est codé dans le code : les chemins des moteurs viennent du fichier
ou de l'environnement.

## Fichier de configuration

```json
{
  "root": "C:/LOCAL_AI",
  "storage": {
    "models_root": "models",
    "outputs_root": "outputs/audio",
    "jobs_root": "jobs",
    "logs_root": "logs",
    "downloads_root": "downloads"
  },
  "engines": {
    "ace_step": {
      "python": ".../env-music/Scripts/python.exe",
      "repo": ".../ace-step-1.5",
      "checkpoints": ".../models--ACE-Step--Ace-Step1.5/snapshots/<rév>",
      "int8_checkpoint": ".../ace-step-int8-prequantized-lab/int8-dit-state.pth"
    },
    "stable_audio": {
      "python": ".../env-sfx/Scripts/python.exe",
      "tools_repo": ".../stable-audio-tools",
      "model_dir": ".../models--stabilityai--stable-audio-open-small/snapshots/<rév>"
    }
  },
  "limits": { "min_free_ram_mib": 600, "gpu_lock_timeout_s": 30, "max_job_seconds": 900 }
}
```

Les chemins relatifs sont résolus contre `root` ; `%VAR%` et `~` sont acceptés.

## Variables d'environnement

| Variable | Effet |
|---|---|
| `AUDIO_MCP_CONFIG` | fichier de configuration alternatif |
| `AUDIO_MCP_ROOT` | racine de stockage |
| `AUDIO_MCP_MODELS_ROOT`, `AUDIO_MCP_OUTPUTS_ROOT`, `AUDIO_MCP_JOBS_ROOT`, `AUDIO_MCP_LOGS_ROOT`, `AUDIO_MCP_DOWNLOADS_ROOT` | chemins de stockage |
| `AUDIO_MCP_ACE_PYTHON`, `AUDIO_MCP_ACE_REPO`, `AUDIO_MCP_ACE_CHECKPOINTS`, `AUDIO_MCP_ACE_INT8_CKPT` | moteur ACE-Step |
| `AUDIO_MCP_SAOS_PYTHON`, `AUDIO_MCP_SAOS_REPO`, `AUDIO_MCP_SAOS_MODEL` | moteur Stable Audio |

## Limites opérationnelles

- `min_free_ram_mib` : RAM disponible minimale avant de lancer un job (défaut 600 Mo).
- `gpu_lock_timeout_s` : attente du verrou GPU inter-processus.
- `max_job_seconds` : durée maximale d'un job avant arrêt contrôlé.
