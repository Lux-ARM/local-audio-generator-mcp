# PHASE 6.2 - REGISTRE, MANIFESTES ET INFRASTRUCTURE STT

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Aucun outil existant renommé ou supprimé ; aucun champ JSON retiré ; aucun poids dans Git ; aucun téléchargement au démarrage.**

## 6.2.1 État initial (mesuré)

- **20/20 tests** unitaires OK avant modification.
- **15 outils** capturés avec leurs schémas dans `C:\LOCAL_AI\logs\tools-snapshot-6.2.json`.
- Git : branche `main`, dernier commit `91e820c`, 5 fichiers de travail préexistants (`config/audio-mcp.example.json`, `src/audio_mcp/{adapters,config,models}.py`, `tests/test_protocol.py`) - **conservés, non écrasés**.
- Configuration locale sauvegardée avant modification.

## 6.2.2 Modèles STT enregistrés

| id | Runtime | Backend | Langues | Licence | Taille |
|---|---|---|---|---|---|
| `parakeet-tdt-0.6b-v3-q8_0` | transcribe.cpp | Vulkan | 25 (doc) | poids CC-BY-4.0 / runtime MIT | 739 508 576 o (705 Mio) |
| `qwen3-asr-0.6b` | qwen-asr 0.0.6 | CPU | fr, en + officielles | Apache-2.0 | ~1,2 Go |
| `whisper-small` | faster-whisper 1.2.1 | CPU INT8 | multilingue | voir dépôt Systran | ~460 Mo |
| `whistle` | cactus-compute 4.4.0 | CPU | 7 (dont fr, en) | Apache-2.0 | ~17 Mo |

- Parakeet : SHA-256 local du GGUF de Hex `5859F779…D802CC7` enregistré. **L'identité avec le fichier public `handy-computer/parakeet-tdt-0.6b-v3-gguf` n'a PAS été vérifiée** (aucun téléchargement effectué pendant cette phase) - elle ne sera affirmée qu'après comparaison de hash.
- Distinction maintenue : checkpoint NVIDIA d'origine (safetensors BF16) ≠ artefact GGUF Q8_0 dérivé.
- Métriques enregistrées (corrigées) : Qwen ASR WER 6,46/8,00 %, RTF 3,35/2,21 · Whisper 9,76/10,00 %, RTF 1,79/1,57 · Whistle 19,37/16,00 %, RTF 1,06/0,71.
- **Télémétrie Whistle vérifiée** : le paquet `cactus-compute` active par défaut une télémétrie vers un endpoint Supabase ; elle se désactive par `CACTUS_TELEMETRY=0` (documenté dans `cactus\_telemetry.py`).

## 6.2.3 Modèles TTS

- **Kokoro-82M** : 54 profils découverts dynamiquement (9 langues, 1 seule française `ff_siwis`), RTF chaud 0,14-0,30, contrôles `voice` et `speed` uniquement.
- **Reverb-TTS INT8** : checkpoint `306 580 622` octets, SHA-256 `5D57B29ECB504510EEDA31C121AC6DA2E3FB0BD162F222A58A5F825374EDFCB5`. 16 profils connus de l'API, **4 disponibles hors-ligne** (`en_female_narrator`, `en_female_whisper`, `fr_female_standard`, `fr_male_standard`), 4 évalués sonorement. RTF observé 0,37-0,95.
  - **Correction documentaire** : les poids CC BY-NC 4.0 permettent la redistribution **non commerciale avec attribution** et respect des conditions ; ils ne sont simplement pas incorporés au dépôt du MCP. Mentions « pas de redistribution » corrigées dans les rapports 6.0 et 6.1.
- **Qwen3-TTS 0.6B** : expérimental conservé (RTF CPU 20,5-32,5 ; CUDA 15,8-22,1), exclu de la sélection automatique, refus explicite inchangé.

## 6.2.4 Manifestes

- `models\registry.json` (local) : **12 entrées** (8 + 4 STT).
- `models\models.example.json` (public) : **7 entrées**, chemins `%MODELS_ROOT%`, sans configuration machine.
- Champs publics complets : id, nom, fonction, source, version, fichiers, taille, SHA-256 si vérifié, licence, runtime, dépendances, capacités, métriques.
- Configuration locale : chemins absolus, environnements Python, backend, disponibilité - séparée du code et des sorties.

## 6.2.5 Gestionnaire de modèles

Commandes opérationnelles : `list`, `info`, `status`, `verify`, `deps`, `download` (séquentiel, explicite, sources des manifestes uniquement, reprise `.part`, vérification de taille/SHA, message dédié sur 401/403, jamais d'URL fournie par un agent).
`install-runtime` : **NON IMPLÉMENTÉ** - aucune URL de binaire public vérifiée pour transcribe.cpp Windows Vulkan (le build documenté exige le Vulkan SDK) ; ne pas inventer de source.

## Statut des tests de cette phase

| Test | Statut |
|---|---|
| Tests unitaires existants (20) | **TEST RÉUSSI** |
| Capture des 15 outils initiaux | **TEST RÉUSSI** |
| Registre local/public étendu sans casser les entrées existantes | **TEST RÉUSSI** |
| Hash GGUF public vs local | **NON EFFECTUÉ** (aucun téléchargement) |
| `install-runtime` | **NON EFFECTUÉ** (pas de source vérifiée) |
