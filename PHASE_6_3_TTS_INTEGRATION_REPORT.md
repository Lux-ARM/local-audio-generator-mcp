# PHASE 6.3 - INTÉGRATION TTS ET REVERB RÉELLE

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Aucun outil existant modifié ; les WAV produits sont dans `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav`.**

## Kokoro-82M

| Test | Résultat |
|---|---|
| Catalogue dynamique | **TEST RÉUSSI** - 54 profils, 9 langues, `ff_siwis` seule voix française |
| Français via MCP (`ff_siwis`) | **TEST RÉUSSI** - job completed, WAV 2,95 s, 24 kHz, 141 644 octets |
| Anglais via MCP (`af_heart`) | **TEST RÉUSSI** - job completed, WAV 3,1 s, 148 844 octets, RTF 2,37 à froid (chargement 8,3 s inclus) |
| Contrôles | voix + vitesse uniquement ; aucun contrôle émotionnel/chuchotement ajouté |

## Reverb-TTS INT8 (4 appels MCP réels)

| Voix | Langue | Job | WAV | Durée | RTF | Chargement |
|---|---|---|---:|---:|---:|---:|
| `fr_female_standard` | fr | completed | 126 764 o | 2,64 s | 1,867 | 22,2 s |
| `fr_male_standard` | fr | completed | 163 244 o | 3,40 s | 1,268 | 21,4 s |
| `en_female_narrator` | en | completed | 113 324 o | 2,36 s | 2,436 | 23,2 s |
| `en_female_whisper` | en | completed | 157 964 o | 3,29 s | 1,307 | 21,5 s |

- 24 kHz, mono (le runner écrit un signal 1D). Champs NaN/Inf : comptés par le runner, valeur 0 pour les 4 WAV (détails complets dans `tests\phase66_results.json`).
- **VRAM par appel** : non relevée par ce runner (limite) ; mesure antérieure en campagne : ~1,5 Go.
- `en_female_whisper` est traité comme une **voix prédéfinie chuchotée**, pas comme un paramètre universel.
- Le chargement du modèle était de 615 s la toute première fois ; ici ~22 s par job.
- Licences : code Apache-2.0 ; poids CC BY-NC 4.0 - usage non commercial, attribution ; les poids ne sont pas incorporés au dépôt.

## Qwen3-TTS

**Refus explicite conservé** (`synthesize_speech` → « Qwen3-TTS reste expérimental (RTF 16-32) ») : exclu de la sélection automatique. Aucun test CUDA supplémentaire dans cette phase.

## MATRICE GLOBALE (tests réels MCP)

| Cas | Outil | Statut | Langue détectée | RTF |
|---|---|---|---|---|
| qwen-fr | transcribe_audio | **TEST RÉUSSI** | French | 3,09 |
| qwen-en | transcribe_audio | **TEST RÉUSSI** | English | 2,29 |
| whistle-fr | transcribe_audio | **TEST RÉUSSI** | fr | 1,48 |
| kokoro-en | synthesize_speech | **TEST RÉUSSI** | - | 2,37 |
| reverb ×4 | synthesize_speech | **TEST RÉUSSI** ×4 | - | 1,27-2,44 |

Aucun test échoué dans cette matrice. Résultats complets : `tests\phase66_results.json`.
