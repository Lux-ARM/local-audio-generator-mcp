"""Recommandation de moteur audio à partir des mesures réellement documentées.

Aucune performance n'est inventée : seules les valeurs mesurées dans les campagnes
FLEURS/TTS de ce laboratoire sont utilisées, avec leur contexte.
"""
from __future__ import annotations

from .tools import ToolContext

#: Mesures réelles (WER/RTF FLEURS 25 clips par langue ; RTF = temps/durée audio).
MEASURED_STT = {
    "parakeet": {"name": "Parakeet v3 (transcribe.cpp)", "wer": {"fr": 0.0488, "en": 0.08},
                 "rtf": {"fr": 0.37, "en": 0.38}, "backend": "Vulkan RTX 4050 (GGUF Q8_0)",
                 "vram_mib": 2166, "license": "CC-BY-4.0 (poids) / MIT (runtime)",
                 "timestamps": True, "languages": "25 langues (dont fr, en)",
                 "notes": "RTF mesuré via l'adaptateur MCP autonome (transcribe.cpp 0.6.0) ; premier appel d'un processus plus lent (compilation de shaders Vulkan, RTF jusqu'à ~3 observé). WER mesuré avec le runtime Hex sur des poids identiques à l'octet."},
    "qwen3_asr": {"name": "Qwen3-ASR 0.6B", "wer": {"fr": 0.0646, "en": 0.08},
                  "rtf": {"fr": 3.35, "en": 2.21}, "backend": "transformers CPU",
                  "vram_mib": 0, "license": "Apache-2.0",
                  "timestamps": False, "languages": "52 langues/dialectes (dont fr, en)"},
    "whisper": {"name": "Whisper-small", "wer": {"fr": 0.0976, "en": 0.10},
                "rtf": {"fr": 1.79, "en": 1.57}, "backend": "CTranslate2 CPU INT8",
                "vram_mib": 0, "license": "voir dépôt Systran/OpenAI",
                "timestamps": True, "languages": "multilingue (dont fr, en)"},
    "whistle": {"name": "Whistle", "wer": {"fr": 0.1937, "en": 0.16},
                "rtf": {"fr": 1.06, "en": 0.71}, "backend": "Cactus CPU",
                "vram_mib": 0, "license": "Apache-2.0",
                "timestamps": False, "languages": "7 langues (dont fr, en)"},
}
MEASURED_TTS = {
    "kokoro": {"name": "Kokoro-82M", "rtf_range": [0.14, 0.30], "backend": "CPU (torch)",
               "license": "Apache-2.0", "controls": ["voice", "speed"],
               "languages_supported": "en officiel ; 9 langues de profils",
               "languages_tested": ["en", "fr"], "limitations": "une seule voix française"},
    "reverb": {"name": "Reverb-TTS INT8", "rtf_range": [0.37, 0.95], "backend": "CUDA RTX 4050",
               "license": "code Apache-2.0 / poids CC BY-NC 4.0 (non commercial)",
               "controls": ["voice"], "languages_supported": "7 (dont fr, en)",
               "languages_tested": ["fr", "en"], "limitations": "4 profils hors-ligne, ~10 min de chargement"},
    "qwen3_tts": {"name": "Qwen3-TTS 0.6B", "rtf_range": [15.8, 32.5], "backend": "CPU/CUDA",
                  "license": "Apache-2.0", "controls": ["voice", "style_instruction"],
                  "languages_supported": "10 (dont fr, en)", "languages_tested": ["en", "fr"],
                  "limitations": "expérimental - trop lent", "experimental": True},
}


def _availability(ctx: ToolContext, model_id: str) -> str:
    if ctx.registry is None:
        return "unknown"
    try:
        return ctx.registry.check(model_id)["state"]
    except Exception:  # noqa: BLE001
        return "unknown"


def recommend_audio_model(ctx: ToolContext, args: dict) -> dict:
    task = args.get("task", "stt")
    language = (args.get("language") or "fr").split("-")[0]
    priority = args.get("priority", "accuracy")
    non_commercial_only = bool(args.get("non_commercial_only", False))
    requires_timestamps = bool(args.get("requires_timestamps", False))

    if task == "stt":
        candidates = []
        for engine, data in MEASURED_STT.items():
            wer = data["wer"].get(language)
            rtf = data["rtf"].get(language)
            availability = _availability(ctx, {"parakeet": "parakeet-tdt-0.6b-v3-q8_0", "qwen3_asr": "qwen3-asr-0.6b",
                                               "whisper": "whisper-small", "whistle": "whistle"}[engine])
            if requires_timestamps and not data["timestamps"]:
                continue
            candidates.append({**data, "engine": engine, "wer": wer, "rtf": rtf,
                               "availability": availability, "model_available": availability == "present"})
        if priority == "speed":
            candidates.sort(key=lambda c: c["rtf"] if c["rtf"] is not None else 99)
        elif priority == "memory":
            candidates.sort(key=lambda c: c["vram_mib"])
        else:
            candidates.sort(key=lambda c: c["wer"] if c["wer"] is not None else 1)
        best, alternatives = candidates[:1], candidates[1:]
        caveats = []
        if language not in ("fr", "en"):
            caveats.append(f"aucune mesure pour {language} : valeurs fr/en uniquement")
        if not any(c["model_available"] for c in candidates):
            caveats.append("aucun modèle STT présent localement - voir model_manager")
        return {"task": task, "language": language, "priority": priority,
                "recommendations": best, "alternatives": alternatives, "caveats": caveats}

    if task == "tts":
        ordered = []
        for engine, data in MEASURED_TTS.items():
            if data.get("experimental"):
                continue
            if non_commercial_only and "NC" in data["license"]:
                continue
            ordered.append({**data, "engine": engine})
        ordered.sort(key=lambda c: c["rtf_range"][0])
        return {"task": task, "language": language,
                "recommendations": ordered[:1], "alternatives": ordered[1:],
                "excluded": [{"engine": "qwen3_tts", "reason": "expérimental - RTF 16-32"}],
                "caveats": ["qualité vocale non validée : écoute humaine requise"]}

    if task in ("music", "sfx"):
        return {"task": task,
                "recommendations": [{"engine": "ace_step", "status": "opérationnel",
                                     "capabilities": ["music", "instrumental", "vocal"],
                                     "metrics": "aucune métrique de qualité objective mesurée"}]
                if task == "music" else
                [{"engine": "stable_audio", "status": "opérationnel",
                  "capabilities": ["sfx", "ambience", "short_music"],
                  "metrics": "VRAM pic 2 684 MiB ; durée native max 11,89 s"}],
                "caveats": ["la qualité perçue n'est pas mesurée automatiquement"]}

    if task == "clone":
        return {"task": task, "recommendations": [],
                "caveats": ["aucun clonage disponible sans référence vocale autorisée",
                            "Reverb Base et Qwen3-TTS Base existent mais n'ont pas été validés en clonage"]}

    raise ValueError(f"tâche inconnue : {task}")


def recommend_tools(ctx: ToolContext) -> dict[str, dict]:
    return {
        "recommend_audio_model": {
            "name": "recommend_audio_model",
            "description": "Recommande un moteur audio d'après les mesures réellement documentées "
                           "(aucune performance inventée).",
            "handler": recommend_audio_model,
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task": {"type": "string", "enum": ["stt", "tts", "music", "sfx", "clone"], "default": "stt"},
                    "language": {"type": "string", "default": "fr"},
                    "priority": {"type": "string", "enum": ["accuracy", "speed", "memory", "quality", "license"], "default": "accuracy"},
                    "requires_timestamps": {"type": "boolean", "default": False},
                    "requires_voice_style": {"type": "boolean", "default": False},
                    "requires_whisper_voice": {"type": "boolean", "default": False},
                    "non_commercial_only": {"type": "boolean", "default": False},
                },
                "required": [],
            },
        }
    }
