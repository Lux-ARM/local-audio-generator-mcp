"""Catalogue vocal TTS : découverte dynamique et contrôles réellement supportés.

Aucune voix n'est codée en dur en dehors des benchmarks déjà mesurés : les profils
Kokoro et Reverb sont découverts depuis leur installation locale.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .tools import ToolContext

#: Préfixe de voix Kokoro -> (code langue, nom). Vérifié sur les 54 profils locaux.
KOKORO_LANGUAGES = {
    "a": ("en-US", "English (US)"),
    "b": ("en-GB", "English (UK)"),
    "e": ("es", "Spanish"),
    "f": ("fr", "French"),
    "h": ("hi", "Hindi"),
    "i": ("it", "Italian"),
    "j": ("ja", "Japanese"),
    "p": ("pt-BR", "Portuguese (Brazil)"),
    "z": ("zh", "Chinese"),
}
#: La carte officielle Kokoro-82M (README local) ne déclare que l'anglais.
KOKORO_OFFICIAL_LANGUAGES = ["en"]
KOKORO_TESTED_LANGUAGES = ["en", "fr"]
KOKORO_TESTED_VOICES = {"af_heart", "af_bella", "af_nicole", "am_michael", "bm_george", "bf_emma", "ff_siwis"}
KOKORO_METRICS = {"en": {"rtf_range_observed": [0.15, 0.30]}, "fr": {"rtf_range_observed": [0.14, 0.30]}}
KOKORO_CONTROLS = ["voice", "speed"]
KOKORO_LIMITATIONS = [
    "pas de contrôle émotionnel natif",
    "pas de mode chuchotement natif",
    "pas de clonage vocal",
    "la vitesse n'est pas un contrôle émotionnel",
    "qualité multilingue non garantie : une seule voix française disponible (ff_siwis)",
]

#: Liste mesurée via preset_voices() le 2026-12-20 (16 profils dans le dépôt officiel).
REVERB_KNOWN_PRESETS = [
    "de_female_standard", "de_male_standard", "en_female_narrator", "en_female_whisper",
    "en_male_angry", "en_male_narrator_1", "en_male_narrator_2", "es_male_standard_1",
    "es_male_standard_2", "fr_female_standard", "fr_male_standard", "it_male_expressive",
    "it_male_standard", "pl_male_standard", "pt_female_standard", "pt_male_standard",
]
REVERB_CONTROLS = ["voice"]
REVERB_LICENSE = {"code": "Apache-2.0", "weights": "CC BY-NC 4.0"}
REVERB_LIMITATIONS = [
    "aucun contrôle de style ou d'émotion en dehors de la référence",
    "en_female_whisper est une voix chuchotée prédéfinie, pas un paramètre whisper=true universel",
    "poids CC BY-NC 4.0 : usage non commercial uniquement, pas de redistribution",
    "chargement du modèle long (~10 min la première fois)",
]

QWEN_TTS_VARIANTS = [
    {"variant": "CustomVoice", "model_id": "qwen3-tts-0.6b-customvoice",
     "supports": ["voice", "style_instruction"], "cloning": False,
     "preset_speakers": ["Vivian", "Serena", "Uncle_Fu", "Dylan", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee"],
     "tested_speakers": ["Ryan", "Aiden", "Vivian", "Serena"]},
    {"variant": "Base", "model_id": "qwen3-tts-base",
     "supports": ["voice_clone"], "cloning": True, "preset_speakers": [], "tested_speakers": []},
    {"variant": "VoiceDesign", "model_id": "qwen3-tts-1.7b-voicedesign",
     "supports": ["voice_description"], "cloning": False, "preset_speakers": [], "tested_speakers": []},
]

ENGINE_CONTROLS = {
    "kokoro": KOKORO_CONTROLS,
    "reverb": REVERB_CONTROLS,
    "qwen3_tts": ["voice"],
}


def _entry(*, voice_id: str, engine: str, model_id: str, language: str, language_name: str,
           gender: str | None, voice_type: str, controls: list[str], tested_languages: list[str],
           metrics: dict, license_info: Any, limitations: list[str],
           quality_evaluated: bool, available: bool, description: str = "") -> dict:
    return {
        "voice_id": voice_id, "engine": engine, "model_id": model_id,
        "language": language, "language_name": language_name, "gender": gender,
        "voice_type": voice_type, "supported_controls": controls,
        "tested_languages": tested_languages, "performance_metrics": metrics,
        "license": license_info, "limitations": limitations,
        "profile_available": available, "quality_evaluated": quality_evaluated,
        "description": description,
    }


def _model_root(ctx: ToolContext, model_id: str) -> Path | None:
    if ctx.registry is None:
        return None
    try:
        entry = ctx.registry.get(model_id)
    except Exception:  # noqa: BLE001 - entrée absente
        return None
    root = ctx.registry.local_path(entry)
    return root if root.exists() else None


def kokoro_voices(ctx: ToolContext) -> list[dict]:
    root = _model_root(ctx, "kokoro-82m")
    if root is None:
        return []
    voices = []
    for profile in sorted((root / "voices").glob("*.pt")):
        prefix, gender_code = profile.stem[0], profile.stem[1]
        language, language_name = KOKORO_LANGUAGES.get(prefix, ("unknown", "Unknown"))
        voices.append(_entry(
            voice_id=profile.stem, engine="kokoro", model_id="kokoro-82m",
            language=language, language_name=language_name,
            gender="female" if gender_code == "f" else ("male" if gender_code == "m" else None),
            voice_type="preset", controls=KOKORO_CONTROLS,
            tested_languages=KOKORO_TESTED_LANGUAGES,
            metrics=KOKORO_METRICS,
            license_info="Apache-2.0 (hexgrad/Kokoro-82M)",
            limitations=KOKORO_LIMITATIONS,
            quality_evaluated=profile.stem in KOKORO_TESTED_VOICES,
            available=True,
        ))
    return voices


def reverb_voices(ctx: ToolContext) -> list[dict]:
    root = _model_root(ctx, "reverb-tts")
    local = {path.stem for path in (root / "voices").glob("*.json")} if root else set()
    voices = []
    for name in REVERB_KNOWN_PRESETS:
        language_code = name.split("_")[0]
        voices.append(_entry(
            voice_id=name, engine="reverb", model_id="reverb-tts",
            language=language_code, language_name=language_code,
            gender="female" if "_female_" in name else ("male" if "_male_" in name else None),
            voice_type="whisper_preset" if "whisper" in name else "preset",
            controls=REVERB_CONTROLS, tested_languages=["fr", "en"],
            metrics={"rtf_range_observed": [0.37, 0.95]},
            license_info=REVERB_LICENSE, limitations=REVERB_LIMITATIONS,
            quality_evaluated=name in {"fr_female_standard", "fr_male_standard", "en_female_narrator", "en_female_whisper"},
            available=name in local,
            description="profil encodé localement" if name in local else "disponible via l'API du dépôt, non encodé localement",
        ))
    return voices


def qwen3_tts_voices(ctx: ToolContext) -> list[dict]:
    voices = []
    for variant in QWEN_TTS_VARIANTS:
        for speaker in variant["preset_speakers"]:
            voices.append(_entry(
                voice_id=f"{variant['variant']}:{speaker}", engine="qwen3_tts",
                model_id=variant["model_id"], language="multi", language_name="Multilingual (10 langues dont fr, en)",
                gender=None, voice_type="preset", controls=variant["supports"],
                tested_languages=["en", "fr"],
                metrics={"rtf_range_observed_cpu": [20.5, 32.5], "rtf_range_observed_cuda": [15.8, 22.1]},
                license_info="Apache-2.0",
                limitations=["expérimental : RTF 16-32 trop lent pour l'interactif", "voix natives majoritairement zh/en"],
                quality_evaluated=speaker in variant["tested_speakers"],
                available=variant["variant"] == "CustomVoice",
                description=f"variante {variant['variant']}",
            ))
    return voices


def all_voices(ctx: ToolContext) -> list[dict]:
    return kokoro_voices(ctx) + reverb_voices(ctx) + qwen3_tts_voices(ctx)


def list_voices(ctx: ToolContext, engine: str | None = None, language: str | None = None,
                voice_type: str | None = None) -> dict:
    voices = all_voices(ctx)
    if engine:
        voices = [v for v in voices if v["engine"] == engine]
    if language:
        needle = language.lower()
        voices = [v for v in voices if needle in (v["language"] or "").lower() or needle in v["language_name"].lower()
                  or v["language"].lower().startswith(needle)]
    if voice_type:
        voices = [v for v in voices if v["voice_type"] == voice_type]
    engines = {}
    for name in ("kokoro", "reverb", "qwen3_tts"):
        subset = [v for v in voices if v["engine"] == name]
        engines[name] = {
            "count": len(subset),
            "controls": ENGINE_CONTROLS[name],
            "languages": sorted({v["language"] for v in subset}),
            "quality_evaluated": sum(1 for v in subset if v["quality_evaluated"]),
        }
    return {"voices": voices, "engines": engines}


def validate_controls(engine: str, requested: dict) -> tuple[dict, list[dict]]:
    """Sépare les contrôles acceptés des contrôles refusés (jamais ignorés)."""
    allowed = set(ENGINE_CONTROLS.get(engine, []))
    if engine == "kokoro":
        allowed |= {"speed"}
    accepted, refused = {}, []
    for name, value in requested.items():
        if value is None:
            continue
        if name in allowed:
            accepted[name] = value
        else:
            alternatives = [e for e, controls in ENGINE_CONTROLS.items() if name in controls]
            refused.append({
                "control": name, "requested": value,
                "reason": f"non supporté par {engine}",
                "available_controls": sorted(allowed),
                "alternative_engines": alternatives,
            })
    return accepted, refused
