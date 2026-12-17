"""Validación de continuidad, ritmo y restricciones del paquete de producción."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import CAMERA_MOTIONS, TRANSITIONS, VALID_FORMATS, ProductionPackage

VAGUE_PROMPT_WORDS = {
    "bonito",
    "bonita",
    "épico",
    "epico",
    "increíble",
    "increible",
    "beautiful",
    "epic",
    "amazing",
    "awesome",
    "nice",
    "cool",
}


def normalize_text(text: str) -> str:
    """Normaliza espacios en blanco preservando puntuación y palabras exactas."""
    return re.sub(r"\s+", " ", text.strip())


def count_words(text: str) -> int:
    """Cuenta palabras separadas por espacios."""
    cleaned = normalize_text(text)
    return len(cleaned.split(" ")) if cleaned else 0


def estimate_duration_sec(text: str, wpm: int = 150) -> float:
    """Estima la duración en segundos a una cadencia dada (por defecto 150 PPM)."""
    words = count_words(text)
    if words == 0:
        return 0.0
    seconds = (words / wpm) * 60.0
    return round(seconds, 2)


@dataclass
class ValidationResult:
    """Resultado de la validación de calidad y continuidad."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_duration_sec: float = 0.0
    continuity_exact: bool = True


def _is_valid_camera_motion(value: str) -> bool:
    if value in CAMERA_MOTIONS:
        return True
    return value.startswith("ai_motion_prompt:") and len(value.split(":", 1)[1].strip()) > 0


def validate_package(
    package: ProductionPackage,
    min_words: int = 10,
    max_words: int = 22,
) -> ValidationResult:
    """Valida reglas estructurales, visuales, rítmicas y de continuidad exacta."""
    errors: list[str] = []
    warnings: list[str] = []

    if package.format not in VALID_FORMATS:
        errors.append(f"Formato inválido '{package.format}'. Debe ser 16:9 o 9:16.")

    if len(package.style_lock.strip()) < 20:
        errors.append("La Biblia de Estilo (style_lock) es demasiado corta o está vacía.")

    if not package.scenes:
        errors.append("El paquete no contiene escenas.")
        return ValidationResult(False, errors, warnings, 0.0, False)

    continuity_exact = True
    if package.source_script.strip():
        reconstructed = normalize_text(" ".join(s.narration_text for s in package.scenes))
        original = normalize_text(package.source_script)
        if reconstructed != original:
            continuity_exact = False
            errors.append(
                "Error de continuidad: la concatenación de narration_text no coincide "
                "exactamente con el guion original."
            )

    for idx, scene in enumerate(package.scenes, start=1):
        if scene.scene_id != idx:
            errors.append(f"Escena {idx} tiene scene_id={scene.scene_id}; debe ser secuencial.")

        words = count_words(scene.narration_text)
        if words == 0:
            errors.append(f"Escena {scene.scene_id} tiene texto de narración vacío.")
        elif words < min_words or words > max_words:
            warnings.append(
                f"Escena {scene.scene_id} tiene {words} palabras "
                f"(objetivo recomendado: {min_words}-{max_words})."
            )

        if scene.duration_sec <= 0 or scene.duration_sec > 15.0:
            errors.append(f"Escena {scene.scene_id} tiene duración fuera de rango: {scene.duration_sec}s.")

        if not _is_valid_camera_motion(scene.camera_motion):
            errors.append(f"Escena {scene.scene_id} tiene camera_motion inválido: '{scene.camera_motion}'.")

        if scene.transition not in TRANSITIONS:
            errors.append(f"Escena {scene.scene_id} tiene transition inválida: '{scene.transition}'.")

        if len(scene.image_prompt.strip()) < 20:
            errors.append(f"Escena {scene.scene_id} tiene image_prompt insuficiente.")
        else:
            tokens = set(re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ]+", scene.image_prompt.lower()))
            vague_found = sorted(tokens & VAGUE_PROMPT_WORDS)
            if vague_found:
                warnings.append(
                    f"Escena {scene.scene_id} usa adjetivos vagos en image_prompt: {', '.join(vague_found)}."
                )

        if not scene.sfx.strip():
            errors.append(f"Escena {scene.scene_id} no especifica SFX.")

    total_duration = package.total_duration_sec
    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        total_duration_sec=total_duration,
        continuity_exact=continuity_exact,
    )
