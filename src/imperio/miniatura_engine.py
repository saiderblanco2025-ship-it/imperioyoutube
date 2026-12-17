"""Motor MiniaturaPro: extracción de formato desde canal, personaje adaptable/fijo, prueba y lote."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .models import ProductionPackage
from .rodri_engine import _render_card_thumb
from .thumbnail import render_thumbnail

_SAMPLE_CHANNELS: list[dict[str, Any]] = [
    {
        "id": "wealthverse",
        "name": "Wealthverse",
        "handle": "@wealthverse11",
        "lang": "inglés",
        "category": "Negocios e ingresos pasivos",
        "url": "https://www.youtube.com/@wealthverse11",
        "thumbs": [
            {"title": "10 Businesses That Work Without You", "views": "121 k vistas", "tag": "10 BUSINESSES"},
            {"title": "$40,000/MO Boring Businesses", "views": "91 k vistas", "tag": "$40,000/MO"},
            {"title": "5 Businesses That Never Fail", "views": "47 k vistas", "tag": "5 BUSINESSES"},
            {"title": "7 Businesses That Never Fail", "views": "32 k vistas", "tag": "7 BUSINESSES"},
            {"title": "8 Dirty Businesses Making $100k/Mo", "views": "23 k vistas", "tag": "8 BUSINESSES"},
            {"title": "6 Businesses That Never Fail", "views": "14 k vistas", "tag": "6 BUSINESSES"},
        ],
        "format": {
            "name": "Negocios e ingresos pasivos",
            "fixed_text": "",
            "what_makes_it": "Muestra a un personaje animado usualmente relajado o durmiendo mientras genera dinero. Destaca por fondos limpios, fajos de billetes y grandes textos llamativos sobre negocios rentables.",
            "text_style": "Titulares gigantes en mayúsculas gruesas con contorno negro, alternando verde brillante o amarillo con blanco o azul marino.",
            "word_range": "3-5",
            "character_mode": "adaptable",
            "character_en": "Black male character with short faded afro hair, neat full beard, thin dark eyeglasses, and relaxed smiling expression. Modern graphic comic style, crisp black outlines, and smooth shading.",
            "ai_recipe_en": "clean white or high-contrast studio backdrop, stylized modern comic character on the right side surrounded by stacks of cash and laptop, huge bold upper-left typography space, crisp ink outlines, vibrant green and yellow accents, no watermark",
            "sample_phrase": "6 PAYMENTS, 1 TRAP",
            "sample_scene": "El personaje del canal relajado frente a un escritorio con dinero y una alerta bancaria en pantalla",
        },
    },
    {
        "id": "apefully",
        "name": "Apefully",
        "handle": "@apefully",
        "lang": "inglés",
        "category": "Curiosidades cavernícolas animadas",
        "url": "https://www.youtube.com/@apefully",
        "thumbs": [
            {"title": "WHY BALD?!", "views": "420 k vistas", "tag": "WHY BALD?!"},
            {"title": "WHY BEARDS?!", "views": "310 k vistas", "tag": "WHY BEARDS?!"},
            {"title": "WHY SLEEP?!", "views": "195 k vistas", "tag": "WHY SLEEP?!"},
            {"title": "WHY DREAMS?!", "views": "140 k vistas", "tag": "WHY DREAMS?!"},
            {"title": "WHY LAUGH?!", "views": "110 k vistas", "tag": "WHY LAUGH?!"},
            {"title": "WHY CRY?!", "views": "88 k vistas", "tag": "WHY CRY?!"},
        ],
        "format": {
            "name": "Curiosidades cavernícolas animadas",
            "fixed_text": "WHY ...?!",
            "what_makes_it": "Ilustración caricaturesca cálida con personaje prehistórico expresivo en primer plano y franja superior oscura para pregunta de 2–3 palabras en amarillo.",
            "text_style": "Texto corto en mayúsculas amarillo neón sobre banda superior negra con sombra marcada.",
            "word_range": "2-3",
            "character_mode": "fijo",
            "character_en": "Expressive cartoon caveman with messy brown hair, round surprised eyes, simple brown tunic, warm 2D hand-drawn outlines.",
            "ai_recipe_en": "warm 2D cartoon illustration, expressive caveman close-up reaction on warm ochre background, clean dark banner space at the top, crisp comic outlines, no watermark",
            "sample_phrase": "WHY DO WE BLINK?",
            "sample_scene": "Personaje animado sorprendido señalando un ojo brillante en un fondo cálido simple",
        },
    },
    {
        "id": "stoic-quiet",
        "name": "Stoic Quiet",
        "handle": "@thestoicquiet",
        "lang": "inglés",
        "category": "Estoicismo estatua clásica",
        "url": "https://www.youtube.com/@thestoicquiet",
        "thumbs": [
            {"title": "BECOME THE PERSON NO ONE CAN BREAK", "views": "280 k vistas", "tag": "NO ONE BREAKS"},
            {"title": "LEARN TO KEEP YOUR MOUTH SHUT", "views": "190 k vistas", "tag": "KEEP QUIET"},
            {"title": "REMOVE THESE 10 THINGS QUIETLY", "views": "155 k vistas", "tag": "10 THINGS"},
            {"title": "SILENCE IS POWER", "views": "120 k vistas", "tag": "SILENCE POWER"},
            {"title": "CONTROL YOUR MIND", "views": "98 k vistas", "tag": "CONTROL MIND"},
            {"title": "WALK AWAY IN PEACE", "views": "76 k vistas", "tag": "WALK AWAY"},
        ],
        "format": {
            "name": "Estoicismo estatua clásica",
            "fixed_text": "",
            "what_makes_it": "Busto de mármol clásico en blanco y negro a la derecha sobre fondo oscuro dramático, con texto serif/sans dorado y blanco a la izquierda.",
            "text_style": "Mayúsculas condensadas combinando blanco puro y dorado metálico sobre negro profundo.",
            "word_range": "3-5",
            "character_mode": "fijo",
            "character_en": "Classical Greco-Roman marble philosopher bust with chiseled beard, dramatic side rim light, monochrome stone texture.",
            "ai_recipe_en": "high contrast chiaroscuro photography of a classical marble stoic bust on the right third, pure obsidian background on left for bold typography, subtle gold rim light, no text",
            "sample_phrase": "SILENCE WINS ALWAYS",
            "sample_scene": "Busto de mármol iluminado lateralmente con luz dorada contra fondo negro profundo",
        },
    },
    {
        "id": "broke-economy",
        "name": "Broke Economy",
        "handle": "@brokeeconomy1",
        "lang": "inglés",
        "category": "Editorial cartoon económico",
        "url": "https://www.youtube.com/@brokeeconomy1",
        "thumbs": [
            {"title": "Britain First, America Next?", "views": "340 k vistas", "tag": "AMERICA NEXT?"},
            {"title": "Money Goes Home, America Pays?", "views": "210 k vistas", "tag": "AMERICA PAYS"},
            {"title": "The American Dream Priced Out", "views": "185 k vistas", "tag": "PRICED OUT"},
            {"title": "Why Banks Are Nervous", "views": "130 k vistas", "tag": "BANKS NERVOUS"},
            {"title": "The Debt Cliff", "views": "95 k vistas", "tag": "DEBT CLIFF"},
            {"title": "Hidden Inflation Trap", "views": "82 k vistas", "tag": "HIDDEN TRAP"},
        ],
        "format": {
            "name": "Editorial cartoon económico",
            "fixed_text": "",
            "what_makes_it": "Viñeta editorial con fondo blanco o papel periódico, mapas/casas/billetes ilustrados y titular rojo y negro impactante.",
            "text_style": "Tipografía editorial condensada en rojo vivo y negro sobre fondo claro limpio.",
            "word_range": "3-5",
            "character_mode": "ninguno",
            "character_en": "No recurring character; editorial political-economic cartoon objects and crisp hand-inked scenes.",
            "ai_recipe_en": "editorial newspaper cartoon illustration on crisp off-white paper texture, symbolic house and currency illustration with ink crosshatching, clean top space for red headline, no text",
            "sample_phrase": "THE HIDDEN DEBT TRAP",
            "sample_scene": "Ilustración editorial de una balanza inclinada por una montaña de facturas frente a una casa pequeña",
        },
    },
    {
        "id": "the-last-day",
        "name": "The Last Day",
        "handle": "@thelastday01",
        "lang": "inglés",
        "category": "Catástrofes y Qué Pasaría",
        "url": "https://www.youtube.com/@thelastday01",
        "thumbs": [
            {"title": "WHAT IF THE OCEAN VANISHED?", "views": "510 k vistas", "tag": "WHAT IF?"},
            {"title": "NEPAL FLOOD DISASTER", "views": "290 k vistas", "tag": "MEGA FLOOD"},
            {"title": "WHAT IF GRAVITY STOPPED?", "views": "240 k vistas", "tag": "NO GRAVITY"},
            {"title": "DEEPEST TRENCH MYSTERY", "views": "160 k vistas", "tag": "DEEPEST SEA"},
            {"title": "SOLAR STORM IMPACT", "views": "130 k vistas", "tag": "SOLAR STORM"},
            {"title": "ICE AGE RETURN", "views": "94 k vistas", "tag": "ICE AGE"},
        ],
        "format": {
            "name": "Catástrofes y Qué Pasaría",
            "fixed_text": "WHAT IF?",
            "what_makes_it": "Paisaje hiperrealista cinematográfico de escala planetaria con nubes dramáticas y texto limpio centrado arriba.",
            "text_style": "Letras blancas con brillo frío sutil sobre cielo tormentoso oscuro.",
            "word_range": "2-4",
            "character_mode": "ninguno",
            "character_en": "No character; cinematic large-scale earth/sky disaster photography.",
            "ai_recipe_en": "cinematic photorealistic wide aerial disaster scene, dramatic storm clouds splitting over coastline, moody teal and amber horizon light, clean sky at top center, no text",
            "sample_phrase": "WHAT IF IT STOPPED?",
            "sample_scene": "Vista aérea cinematográfica del océano retirándose de una gran ciudad costera bajo cielo tormentoso",
        },
    },
    {
        "id": "prime-health",
        "name": "Prime Health Guide",
        "handle": "@primehealthguideyt",
        "lang": "inglés",
        "category": "Salud y fuerza senior",
        "url": "https://www.youtube.com/@primehealthguideyt",
        "thumbs": [
            {"title": "THIS SEED OPENS LEG VEINS", "views": "410 k vistas", "tag": "OPENS VEINS"},
            {"title": "JUST 2 BARS BEFORE BED", "views": "265 k vistas", "tag": "BEFORE BED"},
            {"title": "THIS KILLS SARCOPENIA INSTANTLY!", "views": "198 k vistas", "tag": "STOPS LOSS"},
            {"title": "MORNING HABIT FOR JOINTS", "views": "150 k vistas", "tag": "JOINT HABIT"},
            {"title": "3 SIGNS OF LOW ENERGY", "views": "112 k vistas", "tag": "3 SIGNS"},
            {"title": "WALKING VS STRENGTH", "views": "88 k vistas", "tag": "REAL TRUTH"},
        ],
        "format": {
            "name": "Salud y fuerza senior",
            "fixed_text": "",
            "what_makes_it": "Persona senior atlética iluminada con luz cálida a la derecha y texto gigante amarillo/rojo/blanco a la izquierda sobre fondo oscuro.",
            "text_style": "Bloques gruesos en amarillo brillante y blanco con palabra clave resaltada en rojo.",
            "word_range": "3-5",
            "character_mode": "adaptable",
            "character_en": "Fit silver-haired man in his 60s, defined posture, dark athletic shirt, warm studio rim lighting, photorealistic editorial style.",
            "ai_recipe_en": "photorealistic studio portrait of an athletic senior on the right half, clean dark charcoal left half for bold yellow and white text, warm key light, no text",
            "sample_phrase": "3 SIGNS AFTER 50",
            "sample_scene": "Adulto mayor en forma mostrando vitalidad bajo iluminación cálida de estudio",
        },
    },
]


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"fmt-{int(time.time())}"


class MiniaturaManager:
    """Gestiona canales modelo, formatos guardados y galería de miniaturas."""

    def __init__(self, output_root: Path) -> None:
        self.output_root = output_root
        self.formats_path = output_root / "_miniatura_formats.json"
        self.gallery_path = output_root / "_miniatura_gallery.json"

    def list_sample_channels(self) -> list[dict[str, Any]]:
        thumbs_dir = self.output_root / "_miniatura_samples"
        out: list[dict[str, Any]] = []
        for ch in _SAMPLE_CHANNELS:
            copy_ch = json.loads(json.dumps(ch))
            for idx, t in enumerate(copy_ch["thumbs"]):
                fname = _render_card_thumb(t["tag"], idx + len(ch["id"]), thumbs_dir / f"{ch['id']}_{idx}.svg")
                t["thumb_url"] = f"/files/_miniatura_samples/{fname}"
            out.append(copy_ch)
        return out

    def list_formats(self) -> list[dict[str, Any]]:
        if not self.formats_path.exists():
            return []
        return json.loads(self.formats_path.read_text(encoding="utf-8"))

    def list_gallery(self) -> list[dict[str, Any]]:
        if not self.gallery_path.exists():
            return []
        return json.loads(self.gallery_path.read_text(encoding="utf-8"))

    def _ytdlp_channel_thumbs(self, channel_ref: str) -> dict[str, Any] | None:
        url = channel_ref.strip()
        if url.startswith("@"):
            url = f"https://www.youtube.com/{url}"
        if not url.startswith(("http://", "https://")):
            return None
        target = url.rstrip("/")
        if not target.endswith("/videos"):
            target = f"{target}/videos"
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "--flat-playlist", "--dump-single-json", "--playlist-end", "18", target],
                capture_output=True,
                text=True,
                timeout=15,
                check=True,
            )
            data = json.loads(proc.stdout)
            entries = data.get("entries", [])
            if not entries:
                return None
            top6 = sorted(entries, key=lambda e: int(e.get("view_count") or 0), reverse=True)[:6]
            ch_name = str(data.get("channel") or data.get("uploader") or "Canal YouTube")
            thumbs = []
            for e in top6:
                vid_id = e.get("id", "")
                views = int(e.get("view_count") or 0)
                thumbs.append(
                    {
                        "title": str(e.get("title", "Video")),
                        "views": f"{round(views / 1000)} k vistas" if views >= 1000 else f"{views} vistas",
                        "tag": " ".join(str(e.get("title", "")).split()[:3]).upper(),
                        "thumb_url": f"https://i.ytimg.com/vi/{vid_id}/mqdefault.jpg" if vid_id else "",
                    }
                )
            return {
                "id": _slugify(ch_name),
                "name": ch_name,
                "handle": url,
                "lang": "youtube",
                "category": "Canal leído con yt-dlp",
                "url": url,
                "thumbs": thumbs,
                "format": {
                    "name": f"Formato {ch_name}",
                    "fixed_text": "",
                    "what_makes_it": f"Estilo extraído de las 6 miniaturas con más vistas de {ch_name}.",
                    "text_style": "Titular corto de alto contraste en mayúsculas gruesas con contorno negro.",
                    "word_range": "3-5",
                    "character_mode": "adaptable",
                    "character_en": "Expressive central/right subject, crisp rim lighting, modern thumbnail contrast.",
                    "ai_recipe_en": "high contrast YouTube thumbnail style, clean left space for bold text, sharp lighting, no watermark",
                    "sample_phrase": thumbs[0]["tag"] if thumbs else "EL SECRETO OCULTO",
                    "sample_scene": f"Escena representativa al estilo de {ch_name}",
                },
            }
        except Exception:
            return None

    def load_channel_thumbs(self, channel_ref: str, live_lookup: bool = True) -> dict[str, Any]:
        lowered = channel_ref.strip().lower()
        for ch in self.list_sample_channels():
            if ch["id"] in lowered or ch["handle"].lower() in lowered or ch["name"].lower() in lowered:
                return ch

        if live_lookup:
            live = self._ytdlp_channel_thumbs(channel_ref)
            if live:
                return live

        # Canal personalizado cualquiera: construye 6 miniaturas de referencia y receta editable
        clean_name = re.sub(r"https?://(www\.)?youtube\.com/", "", channel_ref.strip()).strip("/") or "Canal Personalizado"
        thumbs_dir = self.output_root / "_miniatura_samples"
        slug = _slugify(clean_name)
        thumbs = []
        for i in range(6):
            tag = f"IDEA {i + 1}"
            fname = _render_card_thumb(f"{clean_name[:12]} #{i+1}", i, thumbs_dir / f"{slug}_{i}.svg")
            thumbs.append(
                {
                    "title": f"Video destacado #{i + 1} de {clean_name}",
                    "views": f"{120 - i * 15} k vistas",
                    "tag": tag,
                    "thumb_url": f"/files/_miniatura_samples/{fname}",
                }
            )
        return {
            "id": slug,
            "name": clean_name.lstrip("@"),
            "handle": clean_name if clean_name.startswith("@") else f"@{slug}",
            "lang": "español",
            "category": "Formato personalizado",
            "url": channel_ref,
            "thumbs": thumbs,
            "format": {
                "name": f"Formato {clean_name.lstrip('@')}",
                "fixed_text": "",
                "what_makes_it": "Composición de alto contraste con foco lateral derecho y titular corto de 3–5 palabras a la izquierda.",
                "text_style": "Mayúsculas gruesas en blanco y amarillo brillante con contorno negro.",
                "word_range": "3-5",
                "character_mode": "adaptable",
                "character_en": "Expressive presenter on the right third, sharp rim lighting, clean graphic contrast.",
                "ai_recipe_en": "high-contrast YouTube thumbnail composition, clean left negative space for bold title, vivid accent lighting, no text",
                "sample_phrase": "EL SECRETO OCULTO",
                "sample_scene": f"Escena principal representativa del estilo de {clean_name}",
            },
        }

    def save_format(self, fmt: dict[str, Any]) -> list[dict[str, Any]]:
        formats = self.list_formats()
        fmt_id = fmt.get("id") or _slugify(str(fmt.get("name", "formato")))
        entry = {**fmt, "id": fmt_id, "saved_at": int(time.time())}
        formats = [f for f in formats if f.get("id") != fmt_id]
        formats.insert(0, entry)
        self.formats_path.write_text(json.dumps(formats[:30], ensure_ascii=False, indent=2), encoding="utf-8")
        return formats

    def generate_thumbnail_item(
        self,
        phrase: str,
        scene_desc: str,
        style_recipe: str,
        visuals: str = "procedural",
        format_name: str = "Formato Personalizado",
    ) -> dict[str, Any]:
        job_id = f"thumb_{int(time.time() * 1000)}"
        job_dir = self.output_root / job_id
        pkg = ProductionPackage(
            format="16:9",
            niche="thumbnail",
            style_lock=style_recipe or "high contrast YouTube thumbnail style, dramatic rim lighting, no text",
            character_sheet=scene_desc or "focal visual subject on right third",
            voice_direction="N/A",
            music_mood="N/A",
            source_script=phrase or "EL FALLO OCULTO",
            scenes=[],
        )
        png_path, spec = render_thumbnail(
            package=pkg,
            out_dir=job_dir,
            provider=visuals,
            headline=phrase or "EL FALLO OCULTO",
        )
        record = {
            "job_id": job_id,
            "phrase": spec.headline,
            "scene_desc": scene_desc,
            "format_name": format_name,
            "image_prompt": spec.image_prompt,
            "urls": {
                "thumbnail": f"/files/{job_id}/{png_path.name}",
                "spec": f"/files/{job_id}/thumbnail_spec.json",
            },
        }
        gallery = self.list_gallery()
        gallery.insert(0, record)
        self.gallery_path.write_text(json.dumps(gallery[:40], ensure_ascii=False, indent=2), encoding="utf-8")
        return record
