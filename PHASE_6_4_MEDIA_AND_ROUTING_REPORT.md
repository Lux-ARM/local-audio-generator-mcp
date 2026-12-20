# PHASE 6.4 - MÉDIA ET ROUTAGE AUTOMATIQUE

**Date :** 2026-12-20 · **Projet** : `C:\LOCAL_AI\infrastructure\audio-mcp`

## 1. Transcription média (vidéo locale)

Test construit réellement : un MP4 local (5 s, vidéo noire + audio de parole Kokoro) créé avec FFmpeg 9.0.2 à partir d'une ressource déjà produite.

| Étape | Résultat |
|---|---|
| `transcribe_media(speech.mp4, engine=whisper)` | **TEST RÉUSSI** - job completed |
| Extraction FFmpeg | effectuée dans le dossier du job |
| Transcription | exacte : « The morning train arrives at the quiet station. » |
| `transcript.json` / `transcript.txt` | présents |
| WAV temporaire `_media_extract.wav` | **nettoyé** après usage |
| Fichier vidéo source | **conservé** |

Premier essai avec un MP4 de musique instrumentale : transcription vide (attendu - Whisper ne transcrit pas la musique) ; la mécanique avait déjà fonctionné. Aucun téléchargement de vidéo Web.

## 2. Transcription audio MCP (4 moteurs)

| Moteur | Test réel | Résultat |
|---|---|---|
| Whisper (whisper-small, CPU INT8) | clip FLEURS fr | **TEST RÉUSSI** (job completed, transcript.json 1 070 o) |
| Qwen3-ASR 0.6B (CPU) | clips fr + en | **TEST RÉUSSI** (langue détectée correcte, RTF 3,09 / 2,29) |
| Whistle (CPU) | clip fr | **TEST RÉUSSI** (langue `fr`, RTF 1,48) |
| Parakeet (transcribe.cpp) | - | **NON EFFECTUÉ** : runtime natif non construit dans cette phase (aucun binaire public vérifié) |

Aucune correction LLM appliquée : le texte brut est conservé tel quel dans `transcript.txt`.

## 3. Routage automatique (`recommend_audio_model`)

Testé par appel MCP réel :

| Requête | Résultat réel |
|---|---|
| `task=stt, language=fr, priority=accuracy` | **parakeet** (WER 4,88 %, disponibilité `present`) ; alternatives : qwen3_asr, whisper, whistle |
| `task=tts, non_commercial_only=true, priority=speed` | **kokoro** ; `qwen3_tts` exclu (expérimental) ; Reverb écarté pour licence NC |
| `task=stt, requires_timestamps=true` | filtrage vers **whisper** (seul moteur fournissant des timestamps) |

Aucune performance n'est inventée : les valeurs viennent des campagnes FLEURS mesurées.

## 4. Sécurité des chemins (testée)

| Cas | Résultat |
|---|---|
| `C:\Windows\win.ini` | **refus explicite** : « chemin hors des racines autorisées » |
| fichier `.mp4` passé à `transcribe_audio` | **refus explicite** : extension non supportée pour cet outil |

Racines autorisées : `C:\LOCAL_AI\outputs\audio`, `C:\LOCAL_AI\downloads` et le dossier de la campagne STT/TTS (configurable) ; résolution réelle (`resolve`) puis vérification d'appartenance.

## 5. Limites

- Parakeet non intégré (pas de runtime autonome vérifié dans cette phase).
- Pas de timestamps pour qwen3_asr/whistle (non exposés).
- La qualité des transcriptions n'est pas jugée ici (WER des campagnes précédentes).
