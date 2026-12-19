"""Motor MusicPro: catálogo de 10 categorías musicales, pre-escucha WAV y video musical largo."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .styles_catalog import DEFAULT_CHANNELS

MUSIC_CATEGORIES: list[str] = [
    "Manifestación, frecuencia, relajación",
    "Música religiosa",
    "Electrónica (techno, house)",
    "Música para bebés",
    "Música clásica",
    "Latina",
    "Jazz y soul",
    "Rock y folk",
    "Brasil",
    "África y Caribe",
]


@dataclass
class MusicStyle:
    id: str
    name: str
    category: str
    tag: str
    freqs: list[float]
    lowpass_hz: int
    tremolo_hz: float
    recommended_visuals: list[str]


DEFAULT_MUSIC_STYLES: tuple[MusicStyle, ...] = (
    MusicStyle("lofi-hip-hop", "Lofi Hip Hop", "Manifestación, frecuencia, relajación", "Lofi", [174.61, 220.0, 261.63, 329.63], 920, 0.35, ["cozy-chibi-anime", "pixel-retro", "realismo-cinematografico-nocturno"]),
    MusicStyle("frecuencia-432hz", "Frecuencia 432Hz & Cuencos", "Manifestación, frecuencia, relajación", "432Hz", [108.0, 216.0, 432.0], 780, 0.15, ["tinta-zen", "realismo-magico-dorado", "naturaleza-epica"]),
    MusicStyle("ambient-meditacion", "Ambient Meditación Profunda", "Manifestación, frecuencia, relajación", "Ambient", [130.81, 196.0, 246.94], 700, 0.18, ["tinta-zen", "naturaleza-epica", "oleo-clasico-romantico"]),
    MusicStyle("piano-adoracion", "Piano Instrumental Adoración", "Música religiosa", "Adoración", [146.83, 220.0, 293.66, 369.99], 1150, 0.22, ["realismo-magico-dorado", "oleo-clasico-romantico", "naturaleza-epica"]),
    MusicStyle("cuerdas-contemplativas", "Cuerdas Contemplativas", "Música religiosa", "Oración", [130.81, 164.81, 196.0, 261.63], 1050, 0.2, ["oleo-clasico-romantico", "tinta-zen", "cine-historico-1930"]),
    MusicStyle("deep-house", "Deep House Sunset", "Electrónica (techno, house)", "Deep House", [110.0, 164.81, 220.0, 261.63], 1250, 1.8, ["nerum-realismo-lujo-dorado", "realismo-cinematografico-nocturno", "3d-faceless-glossy"]),
    MusicStyle("dark-techno", "Dark Techno Industrial", "Electrónica (techno, house)", "Techno", [82.41, 123.47, 164.81], 1400, 2.5, ["2-acero-templado", "realismo-cinematografico-nocturno", "manga-estudio-monocromo"]),
    MusicStyle("cajita-bebe", "Nana Nocturna & Arpa Suave", "Música para bebés", "Sueño", [261.63, 329.63, 392.0, 523.25], 880, 0.25, ["cozy-chibi-anime", "pixar-cozy-3d", "fieltro-culinario-kawaii"]),
    MusicStyle("piano-camara", "Piano Nocturno de Cámara", "Música clásica", "Clásica", [196.0, 246.94, 293.66, 392.0], 1100, 0.28, ["cine-historico-1930", "oleo-clasico-romantico", "tinta-zen"]),
    MusicStyle("bolero-lofi", "Bolero & Guitarra Cálida", "Latina", "Latina", [146.83, 185.0, 220.0, 293.66], 980, 0.4, ["realismo-magico-dorado", "cozy-chibi-anime", "realista"]),
    MusicStyle("rainy-jazz", "Smooth Rainy Jazz Cafe", "Jazz y soul", "Jazz", [164.81, 207.65, 246.94, 311.13], 1020, 0.45, ["realismo-cinematografico-nocturno", "cine-historico-1930", "cozy-chibi-anime"]),
    MusicStyle("folk-cabana", "Folk Acústico de Cabaña", "Rock y folk", "Folk", [130.81, 196.0, 261.63, 329.63], 1120, 0.32, ["naturaleza-epica", "pixar-cozy-3d", "realista"]),
    MusicStyle("bossa-rio", "Bossa Nova Playas de Río", "Brasil", "Bossa", [174.61, 220.0, 261.63, 311.13], 1060, 0.5, ["realismo-magico-dorado", "vector-financiero-minimalista", "cozy-chibi-anime"]),
    MusicStyle("afrobeat-lounge", "Afrobeat Sunset Lounge", "África y Caribe", "Afro", [146.83, 220.0, 261.63, 329.63], 1200, 0.9, ["naturaleza-epica", "realismo-magico-dorado", "3d-cinematic-cartoon"]),
)


class MusicStyleStore:
    """Almacena los estilos base más los creados/duplicados por el usuario."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self.store_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_custom(self) -> list[MusicStyle]:
        if not self.store_path.exists():
            return []
        raw = json.loads(self.store_path.read_text(encoding="utf-8"))
        return [MusicStyle(**item) for item in raw]

    def list_styles(self) -> list[dict[str, Any]]:
        items = [asdict(s) for s in DEFAULT_MUSIC_STYLES]
        for custom in self._load_custom():
            d = asdict(custom)
            d["is_custom"] = True
            items.append(d)
        return items

    def get_style(self, style_id: str) -> MusicStyle:
        for item in self.list_styles():
            if item["id"] == style_id:
                item.pop("is_custom", None)
                return MusicStyle(**item)
        return DEFAULT_MUSIC_STYLES[0]

    def create_style(
        self,
        name: str,
        category: str,
        tag: str = "Custom",
        source_id: str | None = None,
    ) -> dict[str, Any]:
        customs = self._load_custom()
        base = self.get_style(source_id) if source_id else DEFAULT_MUSIC_STYLES[0]
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"estilo-{len(customs)+1}"
        if any(s["id"] == slug for s in self.list_styles()):
            slug = f"{slug}-{len(customs) + 1}"
        created = MusicStyle(
            id=slug,
            name=name.strip(),
            category=category or base.category,
            tag=tag.strip() or base.tag,
            freqs=list(base.freqs),
            lowpass_hz=base.lowpass_hz,
            tremolo_hz=base.tremolo_hz,
            recommended_visuals=list(base.recommended_visuals),
        )
        customs.append(created)
        self.store_path.write_text(
            json.dumps([asdict(c) for c in customs], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        out = asdict(created)
        out["is_custom"] = True
        return out


def synthesize_music_wav(style: MusicStyle, duration_sec: int, out_wav: Path) -> Path:
    """Sintetiza audio estéreo armónico por estilo usando FFmpeg."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(4, min(3600, int(duration_sec)))
    fade_out_start = max(0.5, dur - 1.5)
    sine_expr = "+".join(f"0.16*sin(2*PI*{f}*t)" for f in style.freqs)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"aevalsrc='{sine_expr}':s=44100:c=stereo:d={dur}",
        "-af",
        f"lowpass=f={style.lowpass_hz},tremolo=f={style.tremolo_hz}:d=0.32,"
        f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=1.5",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return out_wav


def synthesize_music_ai_or_local(
    style: MusicStyle,
    duration_sec: int,
    out_wav: Path,
    prefer_ai: bool = True,
) -> tuple[Path, str]:
    """Genera pista musical IA vía EvoLink (Suno V6) si hay clave, o cae a síntesis local WAV."""
    evolink_key = os.getenv("EVOLINK_API_KEY", "").strip()
    if prefer_ai and evolink_key:
        base_url = os.getenv("IMPERIO_EVOLINK_URL", "https://api.evolink.ai/v1").rstrip("/")
        model = os.getenv("IMPERIO_EVOLINK_MUSIC_MODEL", "evolink-ai-music-v6-beta").strip()
        body = json.dumps(
            {
                "model": model,
                "prompt": f"Instrumental {style.name}, category {style.category}, clean studio master, loop-friendly",
                "custom_mode": False,
                "instrumental": True,
            }
        ).encode("utf-8")
        try:
            req = urllib.request.Request(
                f"{base_url}/audios/generations",
                data=body,
                headers={
                    "Authorization": f"Bearer {evolink_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                created = json.loads(resp.read().decode("utf-8"))
            task_id = created.get("id") or (created.get("data") or {}).get("id")
            deadline = time.time() + 180
            audio_url = ""
            while task_id and time.time() < deadline:
                treq = urllib.request.Request(
                    f"{base_url}/tasks/{task_id}",
                    headers={"Authorization": f"Bearer {evolink_key}"},
                )
                with urllib.request.urlopen(treq, timeout=30) as tresp:
                    tstat = json.loads(tresp.read().decode("utf-8"))
                status = str(tstat.get("status", "")).lower()
                if status == "completed":
                    res = tstat.get("results") or []
                    first = res[0] if res else None
                    audio_url = str(first.get("audio_url") or first.get("url") if isinstance(first, dict) else first or "")
                    break
                if status == "failed":
                    break
                time.sleep(3.5)
            if audio_url:
                tmp_dl = out_wav.with_suffix(".evolink.mp3")
                dl_req = urllib.request.Request(audio_url, headers={"User-Agent": "ImperioStudio/2.0"})
                with urllib.request.urlopen(dl_req, timeout=90) as dresp:
                    tmp_dl.write_bytes(dresp.read())
                dur = max(4, min(3600, int(duration_sec)))
                out_wav.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(tmp_dl),
                        "-t", str(dur), "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(out_wav),
                    ],
                    capture_output=True, text=True, check=True,
                )
                tmp_dl.unlink(missing_ok=True)
                return out_wav, "evolink_music"
        except Exception:
            pass
    return synthesize_music_wav(style, duration_sec, out_wav), "local_synth"


def produce_music_video(
    style: MusicStyle,
    visual_style_id: str,
    duration_sec: int,
    video_format: str,
    effect: str,
    out_dir: Path,
) -> dict[str, Any]:
    """Produce pista musical WAV + portada + video MP4 con estilo visual y efectos."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dur = max(6, min(3600, int(duration_sec)))
    width, height = (1080, 1920) if video_format == "9:16" else (1920, 1080)

    wav_path, music_provider = synthesize_music_ai_or_local(style, dur, out_dir / "music_track.wav")
    cover_path = out_dir / "music_cover.png"
    visual_preset = next((c for c in DEFAULT_CHANNELS if c.id == visual_style_id), DEFAULT_CHANNELS[0])

    # Color atmosférico según categoría/estilo visual
    palettes = ("0x0A0D14", "0x151024", "0x0E171D", "0x1A110E")
    bg = palettes[sum(ord(c) for c in visual_preset.id) % len(palettes)]
    cmd_img = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg}:s={width}x{height}:d=1",
        "-vf",
        "drawgrid=w=110:h=110:t=1:c=white@0.04,"
        "drawbox=x=iw*0.18:y=ih*0.22:w=iw*0.64:h=ih*0.56:color=0xF97316@0.12:t=fill,"
        "drawbox=x=iw*0.18:y=ih*0.22:w=iw*0.64:h=ih*0.56:color=0xF97316@0.55:t=3,vignette=PI/4",
        "-frames:v",
        "1",
        str(cover_path),
    ]
    subprocess.run(cmd_img, capture_output=True, text=True, check=True)

    vf_filters = [f"scale={width}:{height}"]
    if effect == "vinilo":
        vf_filters.append("noise=alls=9:allf=t")
    elif effect == "lluvia":
        vf_filters.append("drawgrid=w=28:h=160:t=1:c=white@0.05")
    vf_filters.append("format=yuv420p")

    mp4_path = out_dir / "music_video.mp4"
    cmd_vid = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(cover_path),
        "-i",
        str(wav_path),
        "-vf",
        ",".join(vf_filters),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "stillimage",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(mp4_path),
    ]
    subprocess.run(cmd_vid, capture_output=True, text=True, check=True)

    return {
        "style_id": style.id,
        "style_name": style.name,
        "music_provider": music_provider,
        "visual_style": visual_preset.name,
        "duration_sec": dur,
        "format": video_format,
        "effect": effect,
        "track_path": str(wav_path),
        "cover_path": str(cover_path),
        "video_path": str(mp4_path),
    }
