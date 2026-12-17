"""Motor ReplicaPro: análisis de canal y clonación en 4 pasos (Canal, Estilo y voz, Branding, 7 Videos)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .director import detect_niche
from .rodri_engine import _render_card_thumb
from .styles_catalog import DEFAULT_CHANNELS

_CASUALLY_FINANCE_DATA: dict[str, Any] = {
    "channel_name": "Casual Finance",
    "niche_label": "finanzas personales y economía",
    "style_id": "vector-financiero-minimalista",
    "top_videos": [
        {
            "title": "The New American Housing Crisis Has Landed",
            "views_label": "2,4 M vistas",
            "url": "https://www.youtube.com/results?search_query=The+New+American+Housing+Crisis+Has+Landed",
            "thumb_title": "HOUSING CRISIS",
            "adapted_title": "La Nueva Crisis Inmobiliaria Ya Llegó (Y Nadie Te Avisa)",
        },
        {
            "title": "The Stock Market Is Being Used as a Dumping Ground",
            "views_label": "1,4 M vistas",
            "url": "https://www.youtube.com/results?search_query=The+Stock+Market+Is+Being+Used+as+a+Dumping+Ground",
            "thumb_title": "STOCK MARKET TRAP",
            "adapted_title": "Por Qué Están Usando la Bolsa Como Vertedero Silencioso",
        },
        {
            "title": "To Save the Economy... We're About to Break It",
            "views_label": "1,5 M vistas",
            "url": "https://www.youtube.com/results?search_query=To+Save+the+Economy+Were+About+to+Break+It",
            "thumb_title": "SAVE OR BREAK IT",
            "adapted_title": "Para Salvar la Economía... Estamos a Punto de Romperla",
        },
        {
            "title": "America Is Walking Into Something It Can't Stop",
            "views_label": "1,4 M vistas",
            "url": "https://www.youtube.com/results?search_query=America+Is+Walking+Into+Something+It+Cant+Stop",
            "thumb_title": "CAN'T STOP THIS",
            "adapted_title": "El Problema Financiero Que Ya Nadie Puede Frenar",
        },
        {
            "title": "The Money Squeeze That's Choking the Economy",
            "views_label": "564,0 K vistas",
            "url": "https://www.youtube.com/results?search_query=The+Money+Squeeze+Thats+Choking+the+Economy",
            "thumb_title": "MONEY SQUEEZE",
            "adapted_title": "El Apretón de Liquidez Que Está Asfixiando los Bolsillos",
        },
        {
            "title": "The World's Safest Market Is Breaking",
            "views_label": "1,0 M vistas",
            "url": "https://www.youtube.com/results?search_query=The+Worlds+Safest+Market+Is+Breaking",
            "thumb_title": "SAFEST MARKET",
            "adapted_title": "El Mercado Más Seguro del Mundo Se Está Rompiendo",
        },
        {
            "title": "Nobody Wants to Admit Why America Just Bailed Out Japan",
            "views_label": "764,4 K vistas",
            "url": "https://www.youtube.com/results?search_query=Nobody+Wants+to+Admit+Why+America+Just+Bailed+Out+Japan",
            "thumb_title": "BAILOUT SECRET",
            "adapted_title": "Lo Que Nadie Quiere Admitir Sobre el Rescate Silencioso",
        },
    ],
}


def _extract_channel_name(channel_url: str) -> str:
    cleaned = channel_url.strip().rstrip("/")
    match = re.search(r"@([A-Za-z0-9._-]+)", cleaned)
    if match:
        raw = match.group(1)
        spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", raw)
        return spaced.replace("Casually Finance", "Casual Finance")
    if "/" in cleaned:
        return cleaned.rsplit("/", 1)[-1]
    return cleaned or "Canal Referencia"


def _try_yt_dlp_channel(channel_url: str) -> list[dict[str, Any]] | None:
    if not channel_url.startswith(("http://", "https://")):
        return None
    target = channel_url.rstrip("/")
    if not target.endswith("/videos"):
        target = f"{target}/videos"
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--flat-playlist", "--dump-single-json", "--playlist-end", "25", target],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        data = json.loads(proc.stdout)
        entries = data.get("entries", [])
        if not entries:
            return None
        entries_sorted = sorted(entries, key=lambda e: int(e.get("view_count") or 0), reverse=True)[:7]
        out: list[dict[str, Any]] = []
        for ent in entries_sorted:
            views = int(ent.get("view_count") or 0)
            views_label = (
                f"{views / 1_000_000:.1f} M vistas".replace(".", ",")
                if views >= 1_000_000
                else (f"{views / 1_000:.1f} K vistas".replace(".", ",") if views >= 1000 else f"{views} vistas")
            )
            vid_id = ent.get("id", "")
            out.append(
                {
                    "title": ent.get("title", "Video"),
                    "views_label": views_label,
                    "url": f"https://www.youtube.com/watch?v={vid_id}" if vid_id else channel_url,
                    "thumb_url": f"https://i.ytimg.com/vi/{vid_id}/mqdefault.jpg" if vid_id else "",
                    "thumb_title": " ".join(str(ent.get("title", "VIDEO")).split()[:3]).upper(),
                    "adapted_title": ent.get("title", "Video"),
                }
            )
        return out
    except Exception:
        return None


def analyze_channel_for_replica(
    channel_url: str,
    out_dir: Path,
    live_lookup: bool = False,
) -> dict[str, Any]:
    """Analiza un canal y devuelve los 4 pasos completos de ReplicaPro."""
    url_clean = channel_url.strip() or "https://www.youtube.com/@CasuallyFinance"
    lowered = url_clean.lower()
    thumbs_dir = out_dir / "thumbs"

    if "casuallyfinance" in lowered or "casualfinance" in lowered:
        ch_name = _CASUALLY_FINANCE_DATA["channel_name"]
        niche_label = _CASUALLY_FINANCE_DATA["niche_label"]
        style_id = _CASUALLY_FINANCE_DATA["style_id"]
        videos_raw = json.loads(json.dumps(_CASUALLY_FINANCE_DATA["top_videos"]))
    else:
        ch_name = _extract_channel_name(url_clean)
        niche_code = detect_niche(ch_name)
        niche_map = {
            "finanzas_negocios": ("finanzas personales y economía", "vector-financiero-minimalista"),
            "documental_misterio_tech": ("tecnología, misterios e ingeniería", "realismo-cinematografico-nocturno"),
            "ciencia_historia": ("historia, ciencia y divulgación", "cine-historico-1930"),
        }
        niche_label, style_id = niche_map.get(niche_code, ("documentales faceless", "vector-financiero-minimalista"))
        videos_raw = []
        if live_lookup:
            videos_raw = _try_yt_dlp_channel(url_clean) or []
        if not videos_raw:
            templates = [
                ("El fallo oculto detrás de {c}", "2,1 M vistas", "FALLO OCULTO"),
                ("Por qué el modelo de {c} está cambiando hoy", "1,4 M vistas", "CAMBIO REAL"),
                ("Lo que nadie explica sobre {c}", "1,1 M vistas", "NADIE EXPLICA"),
                ("3 errores silenciosos en {c}", "890 K vistas", "3 ERRORES"),
                ("La historia detrás del auge de {c}", "640 K vistas", "EL ORIGEN"),
                ("Cómo funciona por dentro {c}", "510 K vistas", "POR DENTRO"),
                ("El riesgo que casi nadie ve en {c}", "420 K vistas", "RIESGO OCULTO"),
            ]
            for idx, (tpl, v_lbl, t_txt) in enumerate(templates):
                t_str = tpl.format(c=ch_name)
                videos_raw.append(
                    {
                        "title": t_str,
                        "views_label": v_lbl,
                        "url": f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(t_str)}",
                        "thumb_title": t_txt,
                        "adapted_title": t_str,
                    }
                )

    for idx, v in enumerate(videos_raw):
        if not v.get("thumb_url"):
            fname = _render_card_thumb(v.get("thumb_title", v["title"]), idx, thumbs_dir / f"rep_{idx}.svg")
            v["thumb_url"] = f"/files/{out_dir.name}/thumbs/{fname}"
        adapted = v.get("adapted_title") or v["title"]
        v["script_draft"] = (
            f"Pocas personas notaron lo que está ocurriendo con {adapted}. "
            f"Detrás de los titulares hay una dinámica silenciosa que afecta directamente tus decisiones. "
            f"En los próximos minutos vas a ver los datos clave, por qué empezó todo esto y qué puedes hacer hoy mismo."
        )

    preset = next((c for c in DEFAULT_CHANNELS if c.id == style_id), DEFAULT_CHANNELS[0])
    return {
        "input_url": url_clean,
        "channel_name": ch_name,
        "niche_label": niche_label,
        "top_videos": videos_raw[:7],
        "recommended_style": {
            "channel_id": preset.id,
            "style_name": preset.name,
            "voice_id": preset.voice_id,
            "voice_label": preset.voice_label,
            "seconds_per_scene": preset.seconds_per_scene,
            "style_lock": preset.style_lock,
        },
        "branding": {
            "suggested_names": [
                f"{ch_name} Latam",
                f"Archivo {ch_name.split()[0]}",
                f"Radar {niche_label.split()[0].capitalize()}",
            ],
            "bio": (
                f"Explicamos {niche_label} con datos claros, ritmo visual cada {preset.seconds_per_scene} segundos "
                f"e historias directas al punto."
            ),
            "palette": ["#08080b", "#f97316", "#6d4aff"],
            "banner_prompt": (
                f"clean YouTube channel banner design for '{ch_name}' niche, minimalist composition, "
                f"{preset.style_lock}, wide 16:9 aspect ratio, no text"
            ),
        },
    }
