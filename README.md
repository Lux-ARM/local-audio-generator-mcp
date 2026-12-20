# Local Audio Generator MCP

A local, harness-independent MCP server for audio generation and engine diagnostics.
It runs **without any model downloaded**, exposes diagnostic tools, and drives the audio
engines installed on the machine through isolated adapters with configurable paths.

- Transport: **STDIO** (default) and **Streamable HTTP** (stateless, JSON responses).
- No third-party dependency: Python ≥ 3.10, standard library only.
- Engines run as subprocesses in their own Python environments (never merged).
- Outputs are centralized outside the harness directory.

## Tools

Diagnostics (no model needed): `health_check`, `list_engines`, `check_engine_status`,
`check_dependencies`, `list_models`, `get_model_info`, `check_model_status`, `get_storage_info`.

Generation, speech and jobs: `generate_ace_step`, `generate_stable_audio`, `transcribe_audio`,
`transcribe_media`, `synthesize_speech`, `list_tts_voices`, `recommend_audio_model`,
`get_job`, `list_jobs`, `cancel_job`.

## Capabilities

| Function | Engines | Notes |
|---|---|---|
| Music generation | ACE-Step | instrumental / vocal, 30-120 s tested |
| Sound effects | Stable Audio Open Small | native limit 11.89 s |
| Speech-to-text | Parakeet (planned), Qwen3-ASR, Whisper, Whistle | FLEURS fr/en benchmarks |
| Text-to-speech | Kokoro (54 voices, 9 languages), Reverb (16 presets), Qwen3-TTS (experimental) | |
| Local video transcription | FFmpeg extraction + any STT engine | source file never deleted |

A non-multimodal agent can call `transcribe_audio` / `transcribe_media`, read the returned
`transcript.txt` / `transcript.json` from `get_job`, and then reason on the text - no audio
capability needed on the agent side.

## Quick start

```powershell
python scripts\run_server.py                     # STDIO server
python scripts\run_server.py --transport http    # local HTTP server (127.0.0.1:8765/mcp)
python scripts\run_server.py --validate-config   # print configured path status
python scripts\model_manager.py list             # models in the manifest
python -m unittest discover -s tests             # tests
```

## Engines

| Engine | Runtime | Capabilities | Notes |
|---|---|---|---|
| ACE-Step | `env-music` (PyTorch CUDA 12.6) | music, instrumental, vocal | reference install or direct INT8 checkpoint |
| Stable Audio Open Small | `env-sfx` (PyTorch CUDA 12.6) | SFX, ambience, short music | native limit **11.89 s** at 44.1 kHz |

## Stable Audio Open Small

Stable Audio Open Small is published by Stability AI under its own license and usage terms
(Stability AI Community License). Please read and accept them before use.

- **Review and accept the terms**: consult the official model page
  <https://huggingface.co/stabilityai/stable-audio-open-small> and accept its license if required.
- **Access may require prior authorization**: the repository can be *gated*, so your account
  may need approval before downloads are possible.
- **Automated download depends on the source's authentication**: if your environment is
  authenticated (e.g. `HF_TOKEN` set in the environment - never written into project files),
  `model_manager.py` may be able to fetch the files.
- **If automated download fails**, download the files manually from the official page and
  point the configuration to their location (`AUDIO_MCP_SAOS_MODEL` or `config/audio-mcp.json`).
- The MCP model manager then checks their presence and integrity (`model_manager.py status` / `verify`).

Automatic download is **not guaranteed**: gated access, license acceptance and authentication
depend on the source. This project never bypasses access restrictions or license terms.

## Recommended companion MCP: Earshot

[Earshot](https://github.com/Leonxlnx/earshot) is an **optional companion** to the Local Audio
Generator MCP. The two projects have complementary roles:

- **Local Audio Generator MCP**: generates audio with ACE-Step and Stable Audio.
- **Earshot MCP**: analyzes, describes, compares and evaluates audio files.

Earshot is especially useful when the harness has no native audio listening capability.
An agent using both MCP servers can:

1. Generate an audio file with Local Audio Generator MCP.
2. Pass the file path to Earshot.
3. Ask for a description or an analysis.
4. Compare several generations.
5. Use the results to propose a new generation or adjustments.

Earshot is entirely optional and is an independent project: its code, dependencies and models
are **not** part of Local Audio Generator MCP. Earshot does not modify the generated audio files -
it provides analysis tools that help the agent decide what to change in a new generation.

| Project | Role | Repository |
|---|---|---|
| Local Audio Generator MCP | Audio generation (ACE-Step, Stable Audio) | <https://github.com/Lux-ARM/local-audio-generator-mcp> |
| Earshot MCP | Audio analysis, description, comparison (optional) | <https://github.com/Leonxlnx/earshot> |

## Documentation

- [INSTALLATION.md](INSTALLATION.md) - install, including on a second machine.
- [CONFIGURATION.md](CONFIGURATION.md) - configuration file and environment variables.
- [MODEL_MANAGEMENT.md](MODEL_MANAGEMENT.md) - manifest and model manager.
- [HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md) - connect from OpenCode or any MCP client.
- [ARCHITECTURE.md](ARCHITECTURE.md) - internal components and external servers.
- [docs/INT8_QUANTIZATION.md](docs/INT8_QUANTIZATION.md) - INT8 weight-only notes and limits.

## License

MIT for the code in this repository (see LICENSE). Model weights and third-party components
keep their own licenses.

---

# Local Audio Generator MCP (français)

Serveur MCP audio local et indépendant des harness : génération audio et diagnostic des moteurs.
Il démarre et répond à tous les outils de diagnostic **sans aucun modèle téléchargé**, et pilote
les moteurs installés sur la machine via des adaptateurs isolés aux chemins configurables.

- Transport : **STDIO** (défaut) et **Streamable HTTP** (sans état, réponses JSON).
- Aucune dépendance externe : Python ≥ 3.10, bibliothèque standard uniquement.
- Les moteurs tournent en sous-processus dans leurs propres environnements Python (jamais fusionnés).
- Les sorties sont centralisées hors du répertoire du harness.

## Outils

Diagnostic (sans modèle) : `health_check`, `list_engines`, `check_engine_status`,
`check_dependencies`, `list_models`, `get_model_info`, `check_model_status`, `get_storage_info`.
Génération, parole et jobs : `generate_ace_step`, `generate_stable_audio`, `transcribe_audio`,
`transcribe_media`, `synthesize_speech`, `list_tts_voices`, `recommend_audio_model`,
`get_job`, `list_jobs`, `cancel_job`.

## Capacités

| Fonction | Moteurs | Notes |
|---|---|---|
| Musique | ACE-Step | instrumental / vocal, 30-120 s testés |
| Effets sonores | Stable Audio Open Small | limite native 11,89 s |
| Transcription (STT) | Parakeet (prévu), Qwen3-ASR, Whisper, Whistle | benchmarks FLEURS fr/en |
| Synthèse vocale (TTS) | Kokoro (54 voix, 9 langues), Reverb (16 profils), Qwen3-TTS (expérimental) | |
| Transcription vidéo locale | extraction FFmpeg + tout moteur STT | fichier source jamais supprimé |

Un agent non multimodal peut appeler `transcribe_audio` / `transcribe_media`, lire `transcript.txt`
ou `transcript.json` via `get_job`, puis raisonner sur le texte - sans capacité audio côté agent.

## Démarrage rapide

```powershell
python scripts\run_server.py                     # serveur STDIO
python scripts\run_server.py --transport http    # serveur HTTP local (127.0.0.1:8765/mcp)
python scripts\run_server.py --validate-config   # état des chemins configurés
python scripts\model_manager.py list             # modèles du manifeste
python -m unittest discover -s tests             # tests
```

## Stable Audio Open Small

Stable Audio Open Small est publié par Stability AI sous sa propre licence et ses conditions
d'utilisation (Stability AI Community License). Merci de les consulter et de les accepter avant usage.

- **Consulter et accepter les conditions** sur la page officielle :
  <https://huggingface.co/stabilityai/stable-audio-open-small>.
- **L'accès peut être soumis à une autorisation préalable** : le dépôt peut être *gated*.
- **Le téléchargement automatisé dépend de l'authentification de la source** : si
  l'environnement est authentifié (`HF_TOKEN` dans l'environnement, jamais écrit dans les fichiers
  du projet), `model_manager.py` peut récupérer les fichiers.
- **En cas d'échec du téléchargement automatisé**, téléchargez les fichiers manuellement depuis la
  page officielle et renseignez leur emplacement (`AUDIO_MCP_SAOS_MODEL` ou `config/audio-mcp.json`).
- Le gestionnaire du MCP vérifie ensuite leur présence et leur intégrité (`status` / `verify`).

Le téléchargement automatique n'est **pas garanti** : accès restreint, acceptation de licence et
authentification dépendent de la source. Le projet ne contourne jamais les restrictions d'accès.

## Compagnon recommandé : Earshot

[Earshot](https://github.com/Leonxlnx/earshot) est un **compagnon facultatif**. Les rôles sont complémentaires :
**Local Audio Generator MCP** génère l'audio (ACE-Step, Stable Audio) ; **Earshot MCP** analyse, décrit,
compare et évalue les fichiers audio. C'est particulièrement utile quand le harness n'a pas d'écoute
audio native. Un agent disposant des deux peut générer, faire analyser le fichier, comparer plusieurs
 générations et ajuster la suivante. Earshot est un projet indépendant : son code, ses dépendances et ses
modèles ne font pas partie de Local Audio Generator MCP, et il ne modifie pas les fichiers générés.

| Projet | Rôle | Dépôt |
|---|---|---|
| Local Audio Generator MCP | Génération audio (ACE-Step, Stable Audio) | <https://github.com/Lux-ARM/local-audio-generator-mcp> |
| Earshot MCP | Analyse et comparaison audio (facultatif) | <https://github.com/Leonxlnx/earshot> |

## Documentation

- [INSTALLATION.md](INSTALLATION.md) · [CONFIGURATION.md](CONFIGURATION.md) · [MODEL_MANAGEMENT.md](MODEL_MANAGEMENT.md)
- [HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [docs/INT8_QUANTIZATION.md](docs/INT8_QUANTIZATION.md)

## Licence

MIT pour le code de ce dépôt (voir LICENSE). Les poids des modèles et composants tiers conservent leurs propres licences.
