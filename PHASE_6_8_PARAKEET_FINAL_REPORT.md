# PHASE 6.8 - PARAKEET V3 AUTONOME : RAPPORT FINAL

**Date :** 2026-12-20 · **Projet :** `C:\LOCAL_AI\infrastructure\audio-mcp`
**Aucune modification de Hex, Earshot, OpenCode ; aucun commit, aucun push.**
**Toutes les opérations ci-dessous ont été réellement exécutées sur cette machine.**

---

## 1. Identification du modèle utilisé par Hex

| Champ | Valeur vérifiée |
|---|---|
| Hex | 3.9.1 (CLI active ; 3.8.1/3.9.0/3.9.1 sur disque) |
| Modèle sélectionné | `parakeet_v3`, réglage langue `fr` |
| Fichier | `C:\Users\<profil>\AppData\Local\hex\models\parakeet-tdt-0.6b-v3-Q8_0.gguf` |
| Taille | 739 508 576 octets |
| SHA-256 | `5859F77944EFCD8EAFA23A6350731960B2B55B2203DF51F319665C807D802CC7` |
| Format | GGUF v3 · 697 tenseurs · architecture `parakeet` · TDT 0.6B v3 · licence poids CC-BY-4.0 |

## 2. Vérification des poids contre l'artefact public (sans téléchargement)

L'API Hugging Face du dépôt `handy-computer/parakeet-tdt-0.6b-v3-gguf` déclare pour `parakeet-tdt-0.6b-v3-Q8_0.gguf` :
- taille : **739 508 576** (identique au fichier local) ;
- oid LFS (SHA-256 du contenu) : **`5859f779…d802cc7`** - identique, à la casse près, à notre hash local.

**Conclusion : le fichier local de Hex est le même artefact que le GGUF public Q8_0** (preuve par hash, aucun second exemplaire téléchargé). Le checkpoint NVIDIA d'origine (`nvidia/parakeet-tdt-0.6b-v3`, BF16) est un artefact distinct.

## 3. Runtime autonome (sans Hex)

| Élément | Valeur |
|---|---|
| Source | release officielle GitHub `handy-computer/transcribe.cpp` v0.6.0 |
| Binaire | `transcribe-native-0.6.0-windows-x86_64-cpu-vulkan.tar.gz` (18 044 508 octets) |
| SHA-256 du tarball | `D30604227513B5B6545544940806379B5D4E2349EFD47265D4DB6611CDAB453F` |
| Contenu | `ggml-vulkan.dll` (41,3 Mo), CPU x64+alderlake, `transcribe.dll`, `contract.json` (backends vulkan+cpu), licences |
| Licence runtime | **MIT** (fichier LICENSE inclus) |
| Installation | wheel PyPI `transcribe-cpp==0.6.0` + `transcribe-cpp-native==0.6.0` dans l'environnement isolé `adapters\parakeet\env` |
| Backend testé | **Vulkan1 = NVIDIA RTX 4050 Laptop GPU** (5 402 MiB libres), pas CUDA, pas CPU |

La chaîne de compilation locale est absente (cmake, cl, Vulkan SDK) : le binaire précompilé officiel a donc été utilisé.

## 4. Tests réels

### 4.1 Runtime direct (clip FLEURS fr, 9,42 s)

| Run | Temps | RTF |
|---|---:|---:|
| 1er appel du processus | 38,8 s | 4,12 |
| 2e | 3,67 s | 0,390 |
| 3e | 1,39 s | 0,148 |
| 4e | 1,01 s | 0,107 |

Le premier appel paie la compilation des shaders Vulkan ; ensuite le runtime est **plus rapide que Hex** (Hex repaie ce coût à chaque appel CLI).

### 4.2 Appels MCP réels (`transcribe_audio`, engine=parakeet)

| Cas | Statut | Durée audio | Inférence | RTF | Timestamps |
|---|---|---:|---:|---:|---|
| Français (clip FLEURS) | **TEST RÉUSSI** | 9,42 s | 3,5 s | 0,372 | `word` - 29 mots avec t0/t1 ms |
| Anglais (clip FLEURS) | **TEST RÉUSSI** | 10,56 s | 4,05 s | 0,384 | `word` - 17 mots |
| Fichier long français (60,4 s) | **TEST RÉUSSI** | 60,42 s | 4,63 s | 0,077 | `token` - 150 mots |

Textes vérifiés (français et anglais cohérents avec les références FLEURS). Une exécution antérieure a mesuré un premier appel à froid à RTF 3,041 dans un autre processus - cohérent avec le coût Vulkan initial. `language_detected` vaut `null` : ce champ n'est pas retourné par le modèle dans cette configuration (documenté, non inventé).

### 4.3 Ressources et libération (fichier 60 s)

| Mesure | Valeur observée |
|---|---|
| Pic mémoire du processus (Working Set) | 829 MiB |
| Pic privé/pagefile | 1 724 MiB |
| VRAM maximale échantillonnée | 2 166 MiB |
| VRAM après libération | 1 199 MiB (niveau de repos ~1 189) → **libérée** |
| RTF à chaud | 0,093 puis 0,033 |

## 5. Registre et routage

- `parakeet-tdt-0.6b-v3-q8_0` : disponible (poids présent, runtime installé).
- `recommend_audio_model` mis à jour avec les RTF mesurés sur le runtime autonome (fr 0,37 / en 0,38) ; le WER (4,88 % fr / 8,00 % en) reste celui mesuré avec le runtime Hex sur des poids identiques à l'octet, et est étiqueté comme tel.

## 6. Non effectué / limites

| Élément | Raison |
|---|---|
| WER complet de notre runtime sur les 25 clips | la mission interdit une nouvelle campagne STT ; seuls des contrôles ponctuels ont été faits |
| Détection automatique de langue | non retournée par l'API parakeet (champ `null`) |
| Téléchargement automatique du GGUF par le gestionnaire | l'entrée pointe le fichier local ; sur une autre machine, le GGUF public (hash connu) devra être téléchargé depuis la source déclarée |
| Timestamps par token chaîne | `timestamp_kind` = `word` sur les clips courts, `token` sur le long - formats exposés dans le JSON |

## 7. Verdict

**ParaKeet V3 est intégrable et intégré de façon autonome, sans Hex** : même modèle public (hash prouvé), runtime officiel MIT en Vulkan sur la RTX 4050, timestamps par mot réellement disponibles, ressources libérées. L'adaptateur MCP fonctionne sur les trois cas testés.

**Rien n'a été publié (aucun commit/push) : validation humaine requise.**
