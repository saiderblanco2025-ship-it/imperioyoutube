"""Módulo 8 — Branding / eBranding: 3 logos, 3 banners con zonas seguras, bio SEO y tags."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any


def _esc_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _initials(name: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9ÁÉÍÓÚÑáéíóúñ]+", name) if w]
    if not words:
        return "IY"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _render_logo_svg(name: str, variant: int, palette: tuple[str, str], out_svg: Path) -> str:
    bg, accent = palette
    ini = _esc_xml(_initials(name))
    clean = _esc_xml(name[:18].upper())
    if variant == 1:
        shape = f'<circle cx="400" cy="360" r="190" fill="none" stroke="{accent}" stroke-width="24"/><text x="400" y="405" text-anchor="middle" fill="#ffffff" font-family="Arial,sans-serif" font-weight="900" font-size="160">{ini}</text>'
    elif variant == 2:
        shape = f'<rect x="210" y="170" width="380" height="380" rx="68" fill="{accent}"/><text x="400" y="405" text-anchor="middle" fill="#08080b" font-family="Arial,sans-serif" font-weight="900" font-size="165">{ini}</text>'
    else:
        shape = f'<polygon points="400,150 610,510 190,510" fill="none" stroke="{accent}" stroke-width="24"/><text x="400" y="445" text-anchor="middle" fill="#ffffff" font-family="Arial,sans-serif" font-weight="900" font-size="115">{ini}</text>'

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800">
  <rect width="800" height="800" rx="120" fill="{bg}"/>
  {shape}
  <text x="400" y="670" text-anchor="middle" fill="{accent}" font-family="Arial,sans-serif" font-weight="800" font-size="40" letter-spacing="6">{clean}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")
    return out_svg.name


def _render_banner_svg(
    name: str,
    tagline: str,
    variant: int,
    palette: tuple[str, str],
    out_svg: Path,
    show_safe_guides: bool = True,
) -> str:
    """Genera banner oficial 2560x1440 con zonas seguras TV / Desktop / Mobile."""
    bg, accent = palette
    title_x = 1280
    guides = ""
    if show_safe_guides:
        guides = (
            '<rect x="0" y="508" width="2560" height="423" fill="none" stroke="rgba(255,255,255,0.14)" stroke-dasharray="14 10" stroke-width="3"/>'
            '<rect x="507" y="508" width="1546" height="423" fill="none" stroke="rgba(249,115,22,0.45)" stroke-dasharray="10 8" stroke-width="3"/>'
            '<text x="525" y="544" fill="rgba(253,186,116,0.75)" font-family="Arial,sans-serif" font-size="22">ZONA SEGURA MÓVIL Y ESCRITORIO (1546×423)</text>'
        )

    accent_bar = (
        f'<rect x="560" y="645" width="1440" height="150" rx="20" fill="{bg}" stroke="{accent}" stroke-width="5"/>'
        if variant == 2
        else f'<circle cx="{520 + variant * 280}" cy="720" r="240" fill="{accent}" opacity="0.16"/>'
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2560 1440" width="2560" height="1440">
  <defs>
    <linearGradient id="bn{variant}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#050507"/>
    </linearGradient>
  </defs>
  <rect width="2560" height="1440" fill="url(#bn{variant})"/>
  {accent_bar}
  {guides}
  <text x="{title_x}" y="715" text-anchor="middle" fill="#ffffff" font-family="Arial,sans-serif" font-weight="900" font-size="92" letter-spacing="4">{_esc_xml(name.upper()[:28])}</text>
  <text x="{title_x}" y="795" text-anchor="middle" fill="{accent}" font-family="Arial,sans-serif" font-weight="700" font-size="40" letter-spacing="2">{_esc_xml(tagline[:52])}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")
    return out_svg.name


def generate_channel_branding(
    channel_name: str,
    topic: str,
    out_dir: Path,
    show_safe_guides: bool = True,
) -> dict[str, Any]:
    """Genera 3 logos, 3 banners 2560x1440, descripción SEO y paquete de etiquetas."""
    clean_name = channel_name.strip() or "Tu Imperio"
    clean_topic = topic.strip() or "historias, finanzas y tecnología faceless"
    out_dir.mkdir(parents=True, exist_ok=True)
    job_id = out_dir.name

    palettes = [
        ("#0b0d13", "#f97316"),
        ("#120f1f", "#8b5cf6"),
        ("#081416", "#10b981"),
    ]
    tagline = f"{clean_topic.split(',')[0].strip().capitalize()} en minutos"

    logos: list[dict[str, Any]] = []
    banners: list[dict[str, Any]] = []
    for idx in range(1, 4):
        pal = palettes[idx - 1]
        l_name = _render_logo_svg(clean_name, idx, pal, out_dir / f"logo_{idx}.svg")
        b_name = _render_banner_svg(clean_name, tagline, idx, pal, out_dir / f"banner_{idx}.svg", show_safe_guides)
        logos.append({"id": idx, "label": f"Opción {idx}", "url": f"/files/{job_id}/{l_name}"})
        banners.append({"id": idx, "label": f"Banner {idx} (2560×1440)", "url": f"/files/{job_id}/{b_name}"})

    topic_words = [w.lower() for w in re.findall(r"[A-Za-z0-9ÁÉÍÓÚÑáéíóúñ]{4,}", clean_topic)]
    base_tags = [
        clean_name.lower(),
        clean_topic.lower(),
        f"{clean_name.lower()} youtube",
        "documentales cortos",
        "historias reales",
        "explicado en minutos",
        "canal educativo",
        "curiosidades",
    ]
    for w in topic_words[:7]:
        if w not in base_tags:
            base_tags.append(w)

    description = (
        f"Bienvenido a {clean_name}.\n\n"
        f"Aquí exploramos {clean_topic} con investigaciones directas, narración clara y ritmo visual dinámico.\n"
        f"Suscríbete para nuevos episodios cada semana."
    )

    spec = {
        "job_id": job_id,
        "channel_name": clean_name,
        "topic": clean_topic,
        "logos": logos,
        "banners": banners,
        "safe_zones": {
            "tv": "2560×1440 px",
            "desktop": "2560×423 px",
            "mobile_safe": "1546×423 px (centro)",
        },
        "seo_description": description,
        "tags": base_tags[:15],
        "created_at": int(time.time()),
        "urls": {
            "logo_1": logos[0]["url"],
            "logo_2": logos[1]["url"],
            "logo_3": logos[2]["url"],
            "banner_1": banners[0]["url"],
            "banner_2": banners[1]["url"],
            "banner_3": banners[2]["url"],
        },
    }
    (out_dir / "branding.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return spec
