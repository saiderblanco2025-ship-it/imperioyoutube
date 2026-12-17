"""Modelos de datos para paquetes de producción audiovisual."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

VALID_FORMATS = ("16:9", "9:16")
CAMERA_MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")
TRANSITIONS = ("cut", "crossfade", "dip_to_black")


@dataclass
class Scene:
    """Representa una escena individual del guion técnico visual."""

    scene_id: int
    duration_sec: float
    narration_text: str
    image_prompt: str
    camera_motion: str
    transition: str
    sfx: str
    music_cue: str = ""

    def to_automation_dict(self) -> dict[str, Any]:
        """Devuelve el objeto exacto esperado por n8n/Python."""
        return {
            "scene_id": self.scene_id,
            "duration_sec": round(float(self.duration_sec), 2),
            "narration_text": self.narration_text,
            "image_prompt": self.image_prompt,
            "camera_motion": self.camera_motion,
            "transition": self.transition,
            "sfx": self.sfx,
        }

    def to_full_dict(self) -> dict[str, Any]:
        """Devuelve todos los campos incluyendo metadatos musicales opcionales."""
        data = self.to_automation_dict()
        if self.music_cue:
            data["music_cue"] = self.music_cue
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        """Construye una instancia de Scene desde un diccionario JSON."""
        return cls(
            scene_id=int(data["scene_id"]),
            duration_sec=float(data["duration_sec"]),
            narration_text=str(data["narration_text"]).strip(),
            image_prompt=str(data["image_prompt"]).strip(),
            camera_motion=str(data["camera_motion"]).strip(),
            transition=str(data["transition"]).strip(),
            sfx=str(data["sfx"]).strip(),
            music_cue=str(data.get("music_cue", "")).strip(),
        )


@dataclass
class ProductionPackage:
    """Paquete completo de producción audiovisual."""

    format: str
    niche: str
    style_lock: str
    character_sheet: str
    voice_direction: str
    music_mood: str
    source_script: str
    scenes: list[Scene] = field(default_factory=list)

    @property
    def total_duration_sec(self) -> float:
        """Duración total estimada del video en segundos."""
        return round(sum(scene.duration_sec for scene in self.scenes), 2)

    def to_automation_payload(self) -> dict[str, Any]:
        """Payload JSON mínimo con el arreglo `scenes` para n8n/Python."""
        return {"scenes": [scene.to_automation_dict() for scene in self.scenes]}

    def to_dict(self) -> dict[str, Any]:
        """Serialización completa del paquete incluyendo Biblia de Estilo."""
        payload = asdict(self)
        payload["scenes"] = [scene.to_full_dict() for scene in self.scenes]
        payload["total_duration_sec"] = self.total_duration_sec
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProductionPackage:
        """Reconstruye un ProductionPackage desde JSON."""
        scenes = [Scene.from_dict(item) for item in data.get("scenes", [])]
        return cls(
            format=str(data.get("format", "16:9")),
            niche=str(data.get("niche", "general")),
            style_lock=str(data.get("style_lock", "")),
            character_sheet=str(data.get("character_sheet", "N/A")),
            voice_direction=str(data.get("voice_direction", "")),
            music_mood=str(data.get("music_mood", "")),
            source_script=str(data.get("source_script", "")),
            scenes=scenes,
        )
