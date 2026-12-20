# PHASE 6.1 - CATALOGUE VOCAL ET CONTRÔLES TTS (Local Audio Generator MCP)

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Les 13 outils existants sont inchangés** (20/20 tests unitaires verts). Deux outils s'ajoutent : `list_tts_voices`, `synthesize_speech`.

## 1. Catalogue découvert dynamiquement (`list_tts_voices`)

Mesuré par appel MCP réel : **79 profils** - Kokoro **54**, Reverb **16**, Qwen3-TTS **9**.

| Moteur | Découverte | Langues (profils) |
|---|---|---|
| Kokoro | scan du snapshot local `voices/*.pt` | 9 : en-US (20), en-GB (8), zh (8), ja (5), hi (4), es (3), pt-BR (3), it (2), **fr (1 : `ff_siwis`)** |
| Reverb | liste mesurée de `preset_voices()` + profils encodés locaux | de, en, es, fr, it, pl, pt (16 déclarés, **4 disponibles hors-ligne** : `en_female_narrator`, `en_female_whisper`, `fr_female_standard`, `fr_male_standard`) |
| Qwen3-TTS | variantes documentées (CustomVoice 9 locuteurs, Base, VoiceDesign) | multi (10 langues) - **expérimental** |

Chaque entrée contient : `voice_id`, `engine`, `model_id`, `language`, `language_name`, `gender` (si connu), `voice_type`, `supported_controls`, `tested_languages`, `performance_metrics`, `license`, `limitations`, `profile_available`, `quality_evaluated`, `description`.

Distinctions explicites :
- **Langues officielles** (carte Kokoro : `en` seulement) vs **langues testées** (en, fr).
- **Profil disponible** vs **qualité évaluée** (7 voix Kokoro testées seulement, 4 voix Reverb, 4 locuteurs Qwen).

## 2. Capacités Kokoro exposées

- Sélection de voix, langue du profil, profil prédéfini, contrôle de **vitesse**.
- Limitations déclarées : **pas** de contrôle émotionnel natif, **pas** de chuchotement natif, **pas** de clonage ; la vitesse n'est pas un contrôle émotionnel ; qualité multilingue non garantie (une seule voix française).
- La langue du pipeline est déduite du profil (`ff_siwis` → pipeline `f`).

## 3. Reverb-TTS

- `en_female_whisper` présenté comme **voix chuchotée prédéfinie** (`voice_type: whisper_preset`), pas comme un paramètre `whisper=true` universel.
- Aucun paramètre d'émotion/style inventé : seuls `voice` est supporté.
- Licences séparées : code **Apache-2.0**, poids **CC BY-NC 4.0** : non commercial, attribution, respect des conditions (redistribution non commerciale autorisée ; poids non incorporés au dépôt du MCP).

## 4. Qwen3-TTS

- Variantes exposées : CustomVoice (voix + instruction de style), Base (clonage), VoiceDesign (description de voix).
- Clonage séparé du catalogue de voix prédéfinies.
- **Statut expérimental maintenu** : `synthesize_speech` refuse Qwen avec un message explicite (RTF 16-32) au lieu d'ignorer la demande.

## 5. `synthesize_speech` - validation stricte

Testé par appels MCP réels :
- `style=heureux` sur Kokoro → **refus explicite** contenant `available_controls` et le motif - aucun paramètre ignoré.
- `engine=qwen3_tts` → **refus explicite** (expérimental).
- `kokoro` + `ff_siwis` + vitesse 1.0 → **job completed** : WAV 2,95 s, 24 kHz, 141 644 octets, 0 échantillon non fini, pic 0,491, RMS -22,8 dBFS, chargement 5,4 s, génération 7,5 s (RTF 2,55 sur un processus froid).

## 6. Défauts trouvés et corrigés

1. `NameError: json` dans la validation des contrôles → `import json` ajouté.
2. Le runner Kokoro était lancé avec l'interpréteur d'`env-sfx` (pas de kokoro) → environnements TTS dédiés ajoutés à la configuration (`kokoro_tts.python`, `reverb_tts.python`) + variables `AUDIO_MCP_KOKORO_PYTHON` / `AUDIO_MCP_REVERB_PYTHON`.
3. Le job Reverb utilisait à tort le dossier modèle de Stable Audio → il utilise désormais l'entrée de registre `reverb-tts`.

## 7. Limites restantes

- Reverb : seuls 4 profils sont encodés localement (les 12 autres exigent l'accès au dépôt HF).
- Qwen3-TTS non exposé en synthèse (expérimental).
- Aucune écoute humaine : la qualité vocale n'est pas validée.
- La synthèse Kokoro en processus froid a un RTF > 1 (chargement inclus) ; en service persistant il est ≈ 0,2.

## 8. Verdict

`list_tts_voices` et `synthesize_speech` sont opérationnels avec un catalogue entièrement découvert, des contrôles validés par moteur, des refus explicites et une synthèse Kokoro réelle. Aucun outil existant n'a été modifié.
