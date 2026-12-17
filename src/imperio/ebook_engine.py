"""Motor EbookPro: 5 nichos preconfigurados, portada, capítulos ilustrados, PDF/HTML y página de ventas."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class EbookPreset:
    id: str
    niche_tag: str
    title: str
    audience: str
    price_usd: float
    palette: tuple[str, str, str]
    motif: str


EBOOK_PRESETS: tuple[EbookPreset, ...] = (
    EbookPreset(
        id="gatos",
        niche_tag="GATOS",
        title="Cómo entender a tu gato",
        audience="Dueños de gatos primerizos y amantes felinos",
        price_usd=17.0,
        palette=("#1a1510", "#d97706", "#fef3c7"),
        motif="Lenguaje corporal felino, rutinas de calma y convivencia sin estrés",
    ),
    EbookPreset(
        id="finanzas",
        niche_tag="FINANZAS",
        title="Cómo salir de deudas y ahorrar tu primer millón de pesos",
        audience="Personas con ingresos fijos que buscan orden financiero",
        price_usd=24.0,
        palette=("#0b0f17", "#f59e0b", "#fef08a"),
        motif="Método bola de nieve, presupuesto 50/30/20 y fondo de emergencia",
    ),
    EbookPreset(
        id="calma",
        niche_tag="CALMA Y BIENESTAR",
        title="Cómo Recuperar la Calma en 15 Minutos al Día",
        audience="Profesionales con sobrecarga mental y poco tiempo",
        price_usd=19.0,
        palette=("#f3efe6", "#92704a", "#1f2937"),
        motif="Respiración guiada, pausas digitales y cierre nocturno de mente",
    ),
    EbookPreset(
        id="reposteria",
        niche_tag="REPOSTERÍA",
        title="Cómo Vender Postres Desde Casa y Cobrar lo que Valen",
        audience="Emprendedores de cocina y repostería artesanal",
        price_usd=22.0,
        palette=("#211612", "#fb923c", "#fff7ed"),
        motif="Costeo real de recetas, empaque premium y pedidos por WhatsApp",
    ),
    EbookPreset(
        id="fitness",
        niche_tag="FITNESS EN CASA",
        title="Cómo entrenar en casa en 20 minutos al día sin equipo",
        audience="Personas ocupadas que quieren fuerza y energía en casa",
        price_usd=19.0,
        palette=("#ebe6dc", "#b45309", "#18181b"),
        motif="Circuitos de peso corporal, progresión semanal y movilidad",
    ),
)


def _escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _wrap_lines(text: str, max_chars: int = 18) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:5]


def render_cover_svg(title: str, tag: str, palette: tuple[str, str, str], out_svg: Path) -> str:
    """Genera una portada vertical 3:4 nítida para el ebook."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    bg, accent, fg = palette
    lines = _wrap_lines(title, 18)
    text_svg = "".join(
        f'<text x="150" y="{95 + idx * 34}" text-anchor="middle" fill="{fg}" '
        f'font-family="Georgia,serif" font-weight="700" font-size="24">{_escape_xml(ln)}</text>'
        for idx, ln in enumerate(lines)
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 420" width="300" height="420">
  <defs>
    <linearGradient id="bgc" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#09090b"/>
    </linearGradient>
  </defs>
  <rect width="300" height="420" rx="12" fill="url(#bgc)"/>
  <circle cx="150" cy="300" r="78" fill="{accent}" opacity="0.22"/>
  <rect x="28" y="34" width="244" height="2" fill="{accent}" opacity="0.7"/>
  <text x="150" y="56" text-anchor="middle" fill="{accent}" font-family="Arial,sans-serif" font-weight="800" font-size="11" letter-spacing="2">{_escape_xml(tag)}</text>
  {text_svg}
  <rect x="75" y="372" width="150" height="24" rx="12" fill="{accent}" opacity="0.9"/>
  <text x="150" y="388" text-anchor="middle" fill="#09090b" font-family="Arial,sans-serif" font-weight="800" font-size="11">GUÍA PRÁCTICA PDF</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")
    return out_svg.name


def _render_chapter_art_svg(chapter_num: int, title: str, palette: tuple[str, str, str], out_svg: Path) -> str:
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    bg, accent, fg = palette
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 240" width="640" height="240">
  <rect width="640" height="240" rx="10" fill="{bg}"/>
  <circle cx="540" cy="120" r="90" fill="{accent}" opacity="0.18"/>
  <rect x="28" y="36" width="8" height="168" rx="4" fill="{accent}"/>
  <text x="54" y="88" fill="{accent}" font-family="Arial,sans-serif" font-weight="800" font-size="14">CAPÍTULO {chapter_num}</text>
  <text x="54" y="132" fill="{fg}" font-family="Georgia,serif" font-weight="700" font-size="26">{_escape_xml(title[:38])}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")
    return out_svg.name


def list_presets_with_covers(output_root: Path) -> list[dict[str, Any]]:
    """Devuelve los 5 nichos con sus portadas SVG cacheadas listas para mostrar."""
    covers_dir = output_root / "_ebook_covers"
    items: list[dict[str, Any]] = []
    for p in EBOOK_PRESETS:
        fname = render_cover_svg(p.title, p.niche_tag, p.palette, covers_dir / f"{p.id}.svg")
        d = asdict(p)
        d["cover_url"] = f"/files/_ebook_covers/{fname}"
        items.append(d)
    return items


class EbookLibrary:
    """Almacena los ebooks generados para la pestaña Mis ebooks."""

    def __init__(self, output_root: Path) -> None:
        self.output_root = output_root
        self.index_path = output_root / "_ebooks.json"

    def list_ebooks(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def build_ebook(
        self,
        preset_id: str | None = None,
        title: str | None = None,
        audience: str | None = None,
        price_usd: float | None = None,
    ) -> dict[str, Any]:
        preset = next((p for p in EBOOK_PRESETS if p.id == preset_id), None)
        final_title = (title or (preset.title if preset else "Guía Práctica Completa")).strip()
        final_tag = preset.niche_tag if preset else "EBOOK PRO"
        final_aud = (audience or (preset.audience if preset else "Público general")).strip()
        final_price = float(price_usd if price_usd is not None else (preset.price_usd if preset else 19.0))
        palette = preset.palette if preset else ("#111827", "#f97316", "#f8fafc")
        motif = preset.motif if preset else f"Guía accionable paso a paso sobre {final_title}"

        job_id = f"ebook_{int(time.time() * 1000)}"
        job_dir = self.output_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        cover_name = render_cover_svg(final_title, final_tag, palette, job_dir / "cover.svg")
        chapter_specs = [
            ("El punto de partida", f"Por qué la mayoría falla al intentar '{final_title}' y cómo cambiar el enfoque desde el día 1 ({motif})."),
            ("Bases y sistema diario", f"Las 3 reglas simples que {final_aud} pueden sostener sin depender de motivación pasajera."),
            ("Errores costosos a evitar", "Señales tempranas de estancamiento y cómo corregirlas con ajustes de 10 minutos."),
            ("Plan paso a paso de 7 días", "Secuencia concreta día por día con métricas claras y ejemplos aplicados."),
            ("Checklist y siguientes pasos", "Lista de verificación imprimible para mantener resultados a largo plazo."),
        ]

        chapters: list[dict[str, Any]] = []
        chapters_html_parts: list[str] = []
        for idx, (ctitle, cbody) in enumerate(chapter_specs, start=1):
            art_name = _render_chapter_art_svg(idx, ctitle, palette, job_dir / f"chap_{idx}.svg")
            chapters.append(
                {
                    "num": idx,
                    "title": ctitle,
                    "body": cbody,
                    "image_url": f"/files/{job_id}/{art_name}",
                }
            )
            chapters_html_parts.append(
                f"<section class='chapter'>"
                f"<img src='/files/{job_id}/{art_name}' style='width:100%;border-radius:10px;margin-bottom:14px;' />"
                f"<h2>Capítulo {idx}: {ctitle}</h2>"
                f"<p>{cbody}</p>"
                f"<ul><li>Acción clave del capítulo</li><li>Ejemplo práctico aplicado</li><li>Error común a evitar</li></ul>"
                f"</section>"
            )

        ebook_html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{_escape_xml(final_title)} — Ebook PDF</title>
<style>
body{{font-family:Georgia,serif;max-width:780px;margin:36px auto;padding:0 24px;color:#111827;line-height:1.7}}
.cover-box{{display:flex;gap:28px;align-items:center;padding:32px;background:#09090b;color:#f4f4f5;border-radius:14px;margin-bottom:34px}}
.chapter{{border-top:1px solid #e5e7eb;padding:26px 0;page-break-inside:avoid}}
.btn-print{{background:#f97316;color:#fff;border:none;border-radius:8px;padding:10px 18px;font-weight:700;cursor:pointer}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="no-print" style="margin-bottom:16px;"><button class="btn-print" onclick="window.print()">Guardar / Imprimir como PDF</button></div>
<div class="cover-box">
  <img src="/files/{job_id}/{cover_name}" style="width:180px;border-radius:10px;" />
  <div><small style="color:#f59e0b;letter-spacing:.12em;">{_escape_xml(final_tag)}</small><h1>{_escape_xml(final_title)}</h1><p>Para: {_escape_xml(final_aud)}</p></div>
</div>
{''.join(chapters_html_parts)}
</body></html>"""

        sales_html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{_escape_xml(final_title)} — Página de Ventas</title>
<style>
body{{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#070709;color:#f4f4f5;line-height:1.6}}
.wrap{{max-width:860px;margin:0 auto;padding:52px 24px}}
.hero{{display:grid;grid-template-columns:220px 1fr;gap:30px;align-items:center;margin-bottom:32px}}
@media(max-width:700px){{.hero{{grid-template-columns:1fr}}}}
.tag{{color:#f97316;font-size:.78rem;letter-spacing:.12em;text-transform:uppercase;font-weight:700}}
h1{{font-size:2.1rem;line-height:1.15;margin:10px 0}}
.card{{background:#111114;border:1px solid #242429;border-radius:14px;padding:22px;margin:16px 0}}
.cta{{display:inline-block;background:#f97316;color:#fff;font-weight:800;padding:13px 24px;border-radius:10px;text-decoration:none;margin-top:10px}}
</style></head><body><div class="wrap">
<div class="hero">
  <img src="/files/{job_id}/{cover_name}" style="width:100%;border-radius:12px;" />
  <div>
    <div class="tag">{_escape_xml(final_tag)} &bull; GUÍA DIGITAL PDF</div>
    <h1>{_escape_xml(final_title)}</h1>
    <p>Diseñado paso a paso para <strong>{_escape_xml(final_aud)}</strong>.</p>
    <a class="cta" href="#comprar">Obtener ahora por ${final_price:.0f} USD</a>
  </div>
</div>
<div class="card"><h3>Capítulos incluidos</h3><ul>{''.join(f'<li><strong>Capítulo {c["num"]}: {c["title"]}</strong> — {c["body"]}</li>' for c in chapters)}</ul></div>
<div class="card" id="comprar"><h3>Acceso inmediato en PDF</h3><p>Descarga directa + checklist imprimible por <strong>${final_price:.0f} USD</strong>.</p></div>
</div></body></html>"""

        (job_dir / "ebook.html").write_text(ebook_html, encoding="utf-8")
        (job_dir / "sales_page.html").write_text(sales_html, encoding="utf-8")

        entry = {
            "job_id": job_id,
            "title": final_title,
            "niche_tag": final_tag,
            "audience": final_aud,
            "price_usd": final_price,
            "motif": motif,
            "cover_url": f"/files/{job_id}/{cover_name}",
            "chapters": chapters,
            "urls": {
                "ebook": f"/files/{job_id}/ebook.html",
                "sales_page": f"/files/{job_id}/sales_page.html",
                "cover": f"/files/{job_id}/{cover_name}",
            },
        }
        items = self.list_ebooks()
        items.insert(0, entry)
        self.index_path.write_text(json.dumps(items[:30], ensure_ascii=False, indent=2), encoding="utf-8")
        return entry
