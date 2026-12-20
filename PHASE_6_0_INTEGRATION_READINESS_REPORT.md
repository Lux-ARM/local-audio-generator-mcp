# PHASE 6.0 - PRÉPARATION À L'INTÉGRATION STT/TTS DANS LOCAL AUDIO GENERATOR MCP

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Mode :** audit uniquement. **Aucun code, poids, environnement ou configuration modifié. Aucun commit.**
**Dépôt public :** https://github.com/Lux-ARM/local-audio-generator-mcp

---

## 1. Préservation du serveur existant (contrats à ne pas casser)

### Les 13 outils MCP actuels

| # | Outil | Entrées | Sortie |
|---|---|---|---|
| 1 | `health_check` | - | status, version, uptime, root, RAM, compteurs |
| 2 | `list_engines` | - | `engines[]` : id, capabilities, configured, ready |
| 3 | `check_engine_status` | `engine` (ace_step \| stable_audio) | state (ready/partial/missing/unconfigured), chemins vérifiés |
| 4 | `check_dependencies` | `engine?` | versions des paquets, erreur éventuelle, import stable_audio_tools |
| 5 | `list_models` | - | `models[]` : id, name, engine, capabilities, license, expected_size, local_path, state |
| 6 | `get_model_info` | `model_id` | entrée complète + `local_state` |
| 7 | `check_model_status` | `model_id?` | par fichier : attendu/réel/ok, état global |
| 8 | `get_storage_info` | - | racines de stockage, taille, espace disque |
| 9 | `generate_ace_step` | caption, lyrics, instrumental, duration, seed, steps, guidance, shift, vocal_language, mode | enregistrement de job |
| 10 | `generate_stable_audio` | prompt, seconds (≤ 11,89), steps, cfg, seed | enregistrement de job |
| 11 | `get_job` | `job_id` | enregistrement complet du job |
| 12 | `list_jobs` | `limit` | derniers jobs |
| 13 | `cancel_job` | `job_id` | job annulé ou demande d'annulation |

### Contrats techniques préservés

- **Protocole** : JSON-RPC MCP (initialize / ping / tools/list / tools/call / notifications), **STDIO** et **Streamable HTTP** (`POST /mcp`, mode sans état, GET/DELETE → 405).
- **File de jobs** : un seul job GPU à la fois, statuts `queued/running/completed/failed/cancelled`, persistance `C:\LOCAL_AI\jobs\<job_id>.json`, sorties `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav`, logs `C:\LOCAL_AI\logs\<job_id>.log`.
- **Verrou GPU inter-processus** : fichier `.gpu.lock` (msvcrt), timeout configurable (900 s).
- **Plancher RAM** : `min_free_ram_mib` (600) vérifié avant chaque job.
- **Annulation** : terminate du sous-processus, marquage `cancelled`, arrêt des enfants via `atexit`.
- **Gestionnaire de modèles** : registre déclaratif, `%VAR%` résolu, gestionnaire `model_manager.py`.
- **Adaptateurs existants** : ACE-Step (Python/INT8) et Stable Audio, exécutés en sous-processus dans leurs environnements.

**Régression interdite** : aucun outil existant ne doit être renommé/supprimé ; les nouveaux outils s'ajoutent. Le JSON des outils existants ne peut gagner que des champs (jamais en perdre).

## 2. Audit des moteurs STT (faits mesurés)

### Parakeet V3 (via transcribe.cpp, sans Hex)
| Élément | Valeur vérifiée |
|---|---|
| GGUF local (Hex) | `C:\Users\<profil>\AppData\Local\hex\models\parakeet-tdt-0.6b-v3-Q8_0.gguf` - 739 508 576 octets |
| SHA-256 | `5859F77944EFCD8EAFA23A6350731960B2B55B2203DF51F319665C807D802CC7` |
| Source des poids | `https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3` (métadonnée GGUF), licence **CC-BY-4.0** |
| Même fichier publiquement téléchargeable ? | **non vérifié** - les GGUF publics vivent sous l'org `handy-computer` sur HF (documenté par transcribe.cpp) ; identité bit à bit non prouvée |
| Runtime indépendant | **transcribe.cpp** (projet public `handy-computer/transcribe.cpp`) : CLI `transcribe-cli.exe`, wheel Python `transcribe-cpp-native` (FFI ctypes) |
| Build Windows Vulkan | **documenté** (`docs/build-windows.md`, cmake `-DTRANSCRIBE_VULKAN=ON`, Vulkan SDK requis) |
| Timestamps | **non vérifiés** dans cette phase |
| Licences séparées | poids **CC-BY-4.0** ; licence du runtime transcribe.cpp **à vérifier** (non lue) |

Hex n'est pas requis : la même architecture/model family est servie par transcribe.cpp en CLI autonome.

### Qwen3-ASR 0.6B
| Élément | Valeur |
|---|---|
| Poids | `stt-tts-campaign\hf-cache\hub\models--Qwen--Qwen3-ASR-0.6B` (snapshot `5eb14417…`) |
| Environnement validé | `envs\stt-qwen3-asr` : torch 2.16.0 (CPU), transformers 4.57.6, qwen-asr 0.0.6, soundfile 0.14.0 |
| Méthode | `Qwen3ASRModel.from_pretrained(...)` + `transcribe(audio=(np.ndarray, sr), language=...)` |
| Testé | français + anglais, FLEURS 25 clips, langue auto-détectée ; WER 6,46 % / 8,00 % ; RTF 3,35 / 2,21 |

### Whisper-small
| Élément | Valeur |
|---|---|
| Poids | `models\faster-whisper-small` (Systran, CTranslate2) |
| Environnement | `envs\stt-faster-whisper` : ctranslate2 4.9.4, faster-whisper 1.2.1, av 19.1.0 |
| Backend | **CPU INT8** (`device=cpu, compute_type=int8`) |
| Appel autonome | `WhisperModel(dir)` puis `transcribe(np_array_16k, language=...)` - pas de dépendance torch |

### Whistle
| Élément | Valeur |
|---|---|
| Environnement | `envs\stt-whistle` : cactus-compute 4.4.0, soundfile |
| Poids | cache du paquet (`hf-cache\hub\models--Cactus-Compute--{cactus,whistle}`, petite taille) |
| API | `cactus.transcribe(wav16k_pcm16)` → `{text, language, ttft_ms, decode_tps}` |
| Mode | CPU, WAV mono 16 kHz requis |
| Limitations réelles | WER 19,37 % fr / 16,00 % en ; **aucun timestamp mot exposé** ; télémetrie Cactus à examiner (`CACTUS_TELEMETRY`) |

## 3. Audit des moteurs TTS

### Kokoro-82M
- Environnement : `envs\tts-kokoro` (torch 2.7.1+cu126, kokoro 0.9.4, misaki 0.9.4, spacy 3.8.21 + `en_core_web_sm` 3.8.0).
- Modèle : `hf-cache\hub\models--hexgrad--Kokoro-82M` (révision `f3ff3571…`), 54 voix `.pt` sur disque : `a`:20 · `b`:8 · `e`:3 · **`f`:1 (`ff_siwis`, seule française)** · `h`:4 · `i`:2 · `j`:5 · `p`:3 · `z`:8.
- WAV de référence : `outputs\kokoro\english\`, `outputs\kokoro\french\`, `outputs\kokoro\voices\<voix>\`.

### Reverb-TTS INT8
- Checkpoint : `hf-cache\hub\blobs\ca\ca66d9ad1f340cdb76ba6d96b6379aaf87ca0228e7d0a878871a473e6c2701e1` - **306 580 622 octets**, SHA-256 `5D57B29ECB504510EEDA31C121AC6DA2E3FB0BD162F222A58A5F825374EDFCB5` (snapshot `72be799c…`).
- Source : `https://huggingface.co/software-mansion/Reverb-TTS`.
- Environnement CUDA fonctionnel : `envs\tts-reverb` (torch 2.7.1+cu126, reverb-tts 1.0.1, verbalis 0.1.1).
- API : `TTS.from_pretrained(..., variant="int8")`, `preset_voices()` (16), `preset_voice(name)`, `generate(text, voice, language)`.
- Style : pas de contrôle de style/émotion en dehors de la référence (carte officielle) ; le mode « whisper » correspond à la voix prédéfinie `en_female_whisper`.
- **Licences séparées** : code **Apache-2.0** ; poids **CC BY-NC 4.0** (non commercial, attribution, respect des conditions ; la redistribution non commerciale est autorisée par la licence, poids non incorporés au dépôt du MCP). Documenté §6 du rapport Phase 5.

### Qwen3-TTS 0.6B
- Environnements : CPU `envs\tts-qwen3-tts` (torch 2.16.0) et CUDA `envs\tts-qwen3-tts-cuda` (torch 2.7.1+cu126, SDPA - FlashAttention 2 indisponible sous Windows).
- Performances mesurées : RTF 20,5-32,5 (CPU) ; 15,8-22,1 (CUDA, moyenne 17,3) - gain CUDA marginal.
- **Doit rester expérimental** dans le registre (`À APPROFONDIR`) jusqu'à un gain GPU significatif.

## 4. Contrat d'intégration des adaptateurs

Interface commune (implémentable en fonctions ou en processus autonomes) :

```
check_available() -> {available: bool, reasons: [...], paths: {...}}
load_model(model_id, options) -> handle
unload_model(handle) -> void
run_inference(handle, request) -> result
get_capabilities() -> {tasks: [stt, tts, ...], languages: [...], timestamps: bool, ...}
```

Règles :
- **Processus isolés** pour tous les moteurs lourds : le serveur MCP ne doit jamais importer torch/transformers/kokoro/reverb au démarrage (déjà vrai aujourd'hui - à conserver).
- Chaque adaptateur construit une commande vers l'interpréteur de son environnement (chemins configurés) et lit un `RESULT_JSON` sur stdout, comme les adaptateurs ACE/Stable Audio existants.
- Parakeet : processus `transcribe-cli.exe` (runtime natif Vulkan) ou wheel `transcribe-cpp-native`.
- Aucun adaptateur ne dépend de Hex.

## 5. Gestion commune des ressources

| Mécanisme existant | Compatibilité des nouveaux moteurs |
|---|---|
| File de jobs unique | oui : STT/TTS deviennent des jobs comme les autres |
| Verrou GPU inter-processus | oui : Vulkan (Parakeet) et CUDA (Reverb/Qwen) passent par le même verrou unique |
| Plancher RAM (600 Mo) | oui - critique sur 16 Go (mesures passées : 9-113 Mo disponibles au pic) |
| Persistance JSON | oui : mêmes champs (engine, parameters, output_path, status…) |
| Annulation | oui : terminate du sous-processus runner |
| Libération GPU | oui : le processus moteur sort après chaque job |
| Sorties centralisées | oui : `C:\LOCAL_AI\outputs\audio\<job_id>\` |

Politique : une seule génération lourde à la fois, quel que soit le backend.

## 6. Contrat des nouveaux outils (schémas proposés)

```json
{
  "transcribe_audio": {
    "input": {"path": "string (dans les racines autorisées)", "engine": "enum(parakeet_hex|parakeet_transcribe_cpp|qwen3_asr|whisper|whistle)",
              "language": "string?", "timestamps": "boolean=false", "model_id": "string?"},
    "output": {"job_id": "string", "status": "string"}
  },
  "transcribe_media": {
    "input": {"path": "string (.wav .mp3 .flac .ogg .m4a .mp4 .mov .webm)", "engine": "string",
              "language": "string?", "timestamps": "boolean=false"},
    "output": {"job_id": "string", "extraction": {"tool": "ffmpeg", "duration_s": "number"}}
  },
  "synthesize_speech": {
    "input": {"text": "string", "engine": "enum(kokoro|reverb|qwen3_tts)", "voice": "string?",
              "language": "string?", "variant": "string?", "style": "string?"},
    "output": {"job_id": "string"}
  },
  "list_tts_voices": {
    "input": {"engine": "string?"},
    "output": {"voices": [{"engine": "string", "voice": "string", "language": "string", "description": "string?"}]}
  },
  "recommend_audio_model": {
    "input": {"task": "enum(stt|tts|clone)", "language": "string?", "priority": "enum(accuracy|speed|memory|license)",
              "requires_timestamps": "boolean=false"},
    "output": {"recommendations": [{"model_id": "string", "reason": "string", "status": "string", "metrics": "object"}]}
  }
}
```

Enrichissement **additif** de `list_models` / `get_model_info` : champs `tasks` (`stt`/`tts`), `metrics` (WER/RTF mesurés), `license_category` - sans retirer ni renommer les champs actuels.
`recommend_audio_model` ne doit s'appuyer que sur des capacités et mesures réellement documentées (Parakeet/Hex : WER 4,88/8,00, RTF 0,42/0,40 ; Qwen3-ASR : 6,46/8,00, RTF 3,35/2,21 ; Whisper : 9,76/10,00, RTF 1,79/1,57 ; Whistle : 19,37/16,00, RTF 1,06/0,71 ; Kokoro/Reverb/Qwen3-TTS pour le TTS).

## 7. Téléchargement et installation

| Catégorie | Contenu proposé |
|---|---|
| Poids officiels téléchargeables | `nvidia/parakeet-tdt-0.6b-v3` (CC-BY-4.0), `Qwen/Qwen3-ASR-0.6B`, `Systran/faster-whisper-small`, `Cactus-Compute/whistle`, `hexgrad/Kokoro-82M`, `software-mansion/Reverb-TTS` (CC BY-NC 4.0), `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice`, `ACE-Step/Ace-Step1.5`, `stabilityai/stable-audio-open-small` (gated), `google-t5/t5-base` |
| Poids quantifiés dérivés | GGUF Parakeet Q8_0 (SHA-256 local connu - origine publique à confirmer), checkpoint INT8 ACE-Step (local, non distribué) |
| Runtimes natifs | transcribe.cpp (`transcribe-cli.exe`/wheel), binaires acestep.cpp |
| Environnements Python | env-music, env-sfx, earshot, stt-*, tts-* (jamais fusionnés) |
| Dépendances facultatives | FlashAttention 2 (non supporté Windows), vLLM (non installé) |

Règles : aucune URL fournie par un agent n'est utilisée ; seules les sources du manifeste ; vérification SHA-256 quand disponible ; aucun poids dans le dépôt GitHub.

## 8. Sécurité des fichiers

- **Racines d'entrée autorisées** : `C:\LOCAL_AI\outputs`, `C:\LOCAL_AI\downloads`, et le dossier de la campagne STT/TTS (configurable par variable d'environnement).
- Résolution des chemins avec `Path.resolve()` puis vérification `is_relative_to(racine)` - refus des `..` et des liens sortants.
- Extensions : `.wav .mp3 .flac .ogg .m4a .mp4 .mov .webm` ; refus de tout le reste.
- Limites : taille de fichier et durée maximales configurables (proposition : 1 Go / 30 min).
- Extraction vidéo : **FFmpeg 9.0.2 est installé** (`ffmpeg -version` vérifié) ; extraction audio temporaire dans le dossier du job, nettoyée uniquement si elle est identifiée comme temporaire.
- Aucun téléchargement automatique de vidéos Web.

## 9. Risques de régression et plan d'implémentation

### Risques
1. **RAM** : les moteurs CUDA/Vulkan sur 16 Go exigent la sérialisation stricte existante.
2. **Chemins avec espaces et `&`** : toujours passer des listes d'arguments.
4. **Versions torch hétérogènes** : chaque moteur garde son environnement.
5. **Registre** : ajouter des modèles sans casser les entrées existantes (ids inchangés).
6. **Contrats d'outils** : seuls des ajouts.
7. **Hex** : ne jamais en dépendre (runtime transcribe.cpp seul).

### Plan séquentiel proposé
| Étape | Contenu | Validation |
|---|---|---|
| S1 | Outils de diagnostic étendus + manifestes publics/locaux | tests 20/20 + portabilité |
| S2 | Adaptateur Parakeet via transcribe.cpp (CLI autonome) | WER 4,88/8,00 reproduit |
| S3 | `transcribe_audio`/`transcribe_media` (ffmpeg) | tests unitaires + 1 clip réel |
| S4 | Adaptateur Kokoro (`synthesize_speech`, `list_tts_voices`) | 12 phrases déjà générées |
| S5 | Adaptateur Reverb INT8 (voix prédéfinies) | 1 clip réel |
| S6 | Qwen3-TTS expérimental | non bloquant |
| S7 | `recommend_audio_model` + documentation + galerie | tests complets |

**Critère de sortie** : les fonctionnalités actuelles restent intactes (20/20 tests), et chaque nouveau moteur est exposé via un contrat d'adaptateur commun sans import de dépendances au démarrage.

---

**Aucune modification n'a été faite pendant cette phase.** Le seul incident d'exécution : un scan de répertoire lancé en arrière-plan est resté bloqué (récursion sur des milliers de liens du snapshot Reverb) ; il a été arrêté et remplacé par des mesures bornées.
