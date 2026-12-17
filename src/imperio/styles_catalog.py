"""Catálogo de canales y estilos visuales preconfigurados para ImperioPro."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class ChannelPreset:
    """Configuración persistente de un canal/estilo en ImperioPro."""

    id: str
    name: str
    voice_label: str
    voice_id: str
    seconds_per_scene: int
    style_lock: str
    is_custom: bool = False


DEFAULT_CHANNELS: tuple[ChannelPreset, ...] = (
    ChannelPreset(
        id="vector-financiero-minimalista",
        name="Vector Financiero Minimalista",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=4,
        style_lock=(
            "clean flat editorial vector illustration, stylized minimalist finance characters, "
            "soft teal slate and warm cream palette, crisp geometric shapes, soft ambient studio lighting, "
            "no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="3d-faceless-glossy",
        name="3D Faceless Glossy",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        style_lock=(
            "sleek 3D glossy mannequin character render, octane studio lighting, smooth ceramic reflections, "
            "dark charcoal backdrop with amber rim light, shallow depth of field, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="comic-corporativo-limpio",
        name="Cómic Corporativo Limpio",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        style_lock=(
            "clean modern Franco-Belgian comic illustration, crisp ink linework, balanced corporate slate and warm ochre cel shading, "
            "wide 35mm framing, no speech bubbles, no text"
        ),
    ),
    ChannelPreset(
        id="nerum-realismo-lujo-dorado",
        name="NERUM - Realismo Lujo Dorado",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=4,
        style_lock=(
            "ultra-sharp luxury editorial photography, 50mm f/1.8 lens, warm champagne gold key light against obsidian marble shadows, "
            "architectural symmetry, subtle film grain, no text"
        ),
    ),
    ChannelPreset(
        id="cozy-chibi-anime",
        name="Cozy Chibi Anime",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=4,
        style_lock=(
            "cozy hand-painted chibi anime illustration, warm golden hour desk lamp glow, pastel sage and terracotta palette, "
            "soft gouache background texture, no text"
        ),
    ),
    ChannelPreset(
        id="realismo-magico-dorado",
        name="Realismo Mágico Dorado",
        voice_label="Narrador",
        voice_id="es-CO-GonzaloNeural",
        seconds_per_scene=5,
        style_lock=(
            "cinematic magical realism photography, volumetric golden sunbeams, floating dust motes, 35mm anamorphic lens, "
            "rich emerald and warm amber color grade, no text"
        ),
    ),
    ChannelPreset(
        id="tinta-zen",
        name="Tinta Zen",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        style_lock=(
            "traditional sumi-e black ink wash painting on textured rice paper, subtle vermilion seal accent, "
            "generous negative space, tranquil atmospheric mist, no text"
        ),
    ),
    ChannelPreset(
        id="pixar-cozy-3d",
        name="Pixar Cozy 3D",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        style_lock=(
            "stylized 3D animated feature film still, expressive warm bounce lighting, subsurface skin scattering, "
            "cozy cluttered interior details, 35mm cinema lens, no text"
        ),
    ),
    ChannelPreset(
        id="manga-estudio-monocromo",
        name="Manga Estudio Monocromo",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        style_lock=(
            "high-contrast monochrome Japanese manga panel art, dramatic speed lines and screentone shadows, "
            "sharp G-pen ink strokes, deep blacks, no text, no speech bubbles"
        ),
    ),
    ChannelPreset(
        id="cine-historico-1930",
        name="Cine Histórico 1930",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        style_lock=(
            "1930s archival 35mm silver-gelatin cinema still, tungsten key light, authentic vintage film grain, "
            "sepia-tinted shadows, period-accurate tailoring and props, no text"
        ),
    ),
    ChannelPreset(
        id="pixel-retro",
        name="Pixel Retro",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        style_lock=(
            "16-bit crisp pixel art scene, curated retro twilight palette in indigo and neon amber, "
            "dithered sky gradients, clean isometric framing, no UI text"
        ),
    ),
    ChannelPreset(
        id="3d-cinematic-cartoon",
        name="3D Cinematic Cartoon",
        voice_label="Narrador",
        voice_id="es-CO-GonzaloNeural",
        seconds_per_scene=4,
        style_lock=(
            "cinematic stylized 3D cartoon render, dramatic rim lighting, stylized proportions, "
            "vivid teal and orange contrast, crisp studio shadows, no text"
        ),
    ),
    ChannelPreset(
        id="fieltro-culinario-kawaii",
        name="Fieltro Culinario Kawaii",
        voice_label="Narradora",
        voice_id="es-MX-DaliaNeural",
        seconds_per_scene=4,
        style_lock=(
            "macro stop-motion needle-felted wool diorama, soft diffused tabletop lighting, tactile fuzzy wool fibers, "
            "warm pastel kitchen tones, shallow depth of field, no text"
        ),
    ),
    ChannelPreset(
        id="webtoon-educativo-coreano",
        name="Webtoon Educativo Coreano",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=4,
        style_lock=(
            "clean Korean webtoon digital illustration, crisp colored lineart, soft gradient cel shading, "
            "modern urban study setting, balanced visual storytelling, no text"
        ),
    ),
    ChannelPreset(
        id="realista",
        name="Realista",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        style_lock=(
            "photorealistic documentary still, 35mm prime lens f/2.0, natural directional window light, "
            "true-to-life textures, subtle color grading, no text, no watermarks"
        ),
    ),
    ChannelPreset(
        id="vector-medico-pastel",
        name="Vector Médico Pastel",
        voice_label="Narradora",
        voice_id="es-ES-ElviraNeural",
        seconds_per_scene=5,
        style_lock=(
            "clean scientific medical vector illustration, soft mint sky-blue and coral pastel palette, "
            "clear anatomical diagrams without labels, smooth gradients, no text"
        ),
    ),
    ChannelPreset(
        id="2-acero-templado",
        name="2- Acero Templado",
        voice_label="Narrador",
        voice_id="es-MX-JorgeNeural",
        seconds_per_scene=4,
        style_lock=(
            "industrial cold-steel neo-noir cinematography, metallic cyan highlights and sparks, brushed steel textures, "
            "35mm anamorphic lens flare, high contrast shadows, no text"
        ),
    ),
    ChannelPreset(
        id="oleo-clasico-romantico",
        name="Óleo Clásico Romántico",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=5,
        style_lock=(
            "19th-century romantic oil painting on canvas, dramatic chiaroscuro candlelight, visible impasto brushstrokes, "
            "deep umber and burnished gold palette, no text"
        ),
    ),
    ChannelPreset(
        id="naturaleza-epica",
        name="Naturaleza Épica",
        voice_label="Narrador",
        voice_id="es-CO-GonzaloNeural",
        seconds_per_scene=5,
        style_lock=(
            "large-format nature documentary cinematography, sweeping aerial mountain ridge at dawn, "
            "atmospheric mist layers, crisp 24mm wide lens, rich natural dynamic range, no text"
        ),
    ),
    ChannelPreset(
        id="realismo-cinematografico-nocturno",
        name="Realismo Cinematográfico Nocturno",
        voice_label="Narrador",
        voice_id="es-ES-AlvaroNeural",
        seconds_per_scene=4,
        style_lock=(
            "photorealistic neo-noir night cinematography, 35mm anamorphic lens f/2.0, cold cyan CRT glow and amber streetlights, "
            "wet asphalt reflections, fine 35mm film grain, no text, no watermarks"
        ),
    ),
)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "canal-personalizado"


class ChannelStore:
    """Almacena los 20 estilos base más los canales creados por el usuario."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self.store_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_custom(self) -> list[ChannelPreset]:
        if not self.store_path.exists():
            return []
        raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        return [ChannelPreset(**item) for item in raw]

    def _save_custom(self, customs: list[ChannelPreset]) -> None:
        self.store_path.write_text(
            json.dumps([asdict(c) for c in customs], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list_channels(self) -> list[dict[str, Any]]:
        hidden_file = self.store_path.with_name("hidden_channels.json")
        hidden = set(json.loads(hidden_file.read_text(encoding="utf-8"))) if hidden_file.exists() else set()
        items = [asdict(c) for c in DEFAULT_CHANNELS if c.id not in hidden]
        items.extend(asdict(c) for c in self._load_custom())
        return items

    def get_channel(self, channel_id: str) -> ChannelPreset:
        for item in self.list_channels():
            if item["id"] == channel_id:
                return ChannelPreset(**item)
        return DEFAULT_CHANNELS[0]

    def create_channel(
        self,
        name: str,
        style_lock: str,
        voice_id: str = "es-ES-AlvaroNeural",
        voice_label: str = "Narrador",
        seconds_per_scene: int = 4,
    ) -> dict[str, Any]:
        customs = self._load_custom()
        cid = _slugify(name)
        existing_ids = {c["id"] for c in self.list_channels()}
        if cid in existing_ids:
            cid = f"{cid}-{len(customs) + 1}"
        preset = ChannelPreset(
            id=cid,
            name=name.strip(),
            voice_label=voice_label.strip() or "Narrador",
            voice_id=voice_id.strip() or "es-ES-AlvaroNeural",
            seconds_per_scene=max(3, min(15, int(seconds_per_scene))),
            style_lock=style_lock.strip(),
            is_custom=True,
        )
        customs.append(preset)
        self._save_custom(customs)
        return asdict(preset)

    def delete_channel(self, channel_id: str) -> bool:
        customs = self._load_custom()
        filtered = [c for c in customs if c.id != channel_id]
        if len(filtered) != len(customs):
            self._save_custom(filtered)
            return True
        hidden_file = self.store_path.with_name("hidden_channels.json")
        hidden = set(json.loads(hidden_file.read_text(encoding="utf-8"))) if hidden_file.exists() else set()
        if any(c.id == channel_id for c in DEFAULT_CHANNELS):
            hidden.add(channel_id)
            hidden_file.write_text(json.dumps(sorted(hidden), indent=2), encoding="utf-8")
            return True
        return False
