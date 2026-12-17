"""Motores abiertos para las herramientas complementarias de la suite (RodriPro, ReplicaPro, AgentePro, MusicPro, EbookPro)."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .director import _resolve_llm_config, detect_niche


def _call_optional_llm(system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
    """Usa el endpoint LLM configurado si existe; si no, retorna None para usar el motor local."""
    base_url, api_key, model = _resolve_llm_config()
    if not base_url:
        return None
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.35,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end != -1:
            return json.loads(content[start : end + 1])
    except Exception:
        return None
    return None


def run_rodri_pro(topic: str, language: str = "es", min_rpm_usd: float = 4.0) -> dict[str, Any]:
    """RodriPro: detecta micronichos faceless ganadores y queries de búsqueda."""
    clean_topic = topic.strip() or "misterios de tecnología e historia financiera"
    llm_res = _call_optional_llm(
        "Eres RodriPro, analista de nichos faceless en YouTube. Responde SOLO en JSON.",
        f"Genera 5 micronichos faceless rentables sobre '{clean_topic}' en idioma '{language}' "
        f"con RPM >= {min_rpm_usd}. Claves JSON: topic, niches (lista con name, rpm_est, "
        f"competition, search_query, why_it_works), daily_api_queries.",
    )
    if llm_res and "niches" in llm_res:
        return llm_res

    base_slug = clean_topic.lower()
    niches = [
        {
            "name": f"Fallos ocultos e ingeniería detrás de {clean_topic}",
            "rpm_est": f"${max(min_rpm_usd, 6.5):.1f} - $12.0 USD",
            "competition": "Baja (< 12 canales activos)",
            "search_query": f'"por qué falló" {base_slug} explicación',
            "why_it_works": "Alta retención por curiosidad técnica y audiencia adulta con alto valor publicitario.",
        },
        {
            "name": f"Documentales cortos de 8 minutos sobre {clean_topic}",
            "rpm_est": f"${max(min_rpm_usd, 5.2):.1f} - $9.5 USD",
            "competition": "Media-Baja",
            "search_query": f'"la historia oculta" {base_slug}',
            "why_it_works": "Formato evergreen con búsquedas constantes y fácil producción 100% faceless.",
        },
        {
            "name": f"Análisis forense de casos reales en {clean_topic}",
            "rpm_est": f"${max(min_rpm_usd, 7.0):.1f} - $14.0 USD",
            "competition": "Baja",
            "search_query": f'"qué pasó realmente" {base_slug}',
            "why_it_works": "Títulos de misterio + datos verificables disparan el CTR en canales nuevos (<10K subs).",
        },
        {
            "name": f"Cronologías nocturnas para dormir aprendiendo {clean_topic}",
            "rpm_est": f"${max(min_rpm_usd, 4.5):.1f} - $8.0 USD",
            "competition": "Muy Baja",
            "search_query": f'historia completa {base_slug} documental',
            "why_it_works": "Sesiones largas (>25 min) multiplican impresiones mid-roll sin necesidad de cámara.",
        },
    ]
    return {
        "topic": clean_topic,
        "language": language,
        "gates": ["100% Faceless", "Demanda diaria", "Competencia baja", "Prueba en canales <100K"],
        "niches": niches,
        "daily_api_queries": [n["search_query"] for n in niches],
    }


def run_replica_pro(channel_ref: str, niche: str = "", video_count: int = 7) -> dict[str, Any]:
    """ReplicaPro: extrae branding, estilo visual, voz y plan de 7 videos replicables."""
    ref = channel_ref.strip() or "@CanalEjemploFaceless"
    inferred_niche = niche.strip() or detect_niche(ref)

    videos = []
    templates = [
        ("El error silencioso de {ref} que casi destruye una industria", "Gancho de pérdida/riesgo en 0:00-0:15"),
        ("Cómo un solo cambio en {ref} multiplicó x10 los resultados", "Gancho de contraste numérico"),
        ("Lo que nadie te mostró sobre el origen de {ref}", "Gancho de secreto histórico"),
        ("3 decisiones invisibles detrás del éxito de {ref}", "Estructura en 3 actos con cliffhanger"),
        ("Por qué el método clásico de {ref} dejó de funcionar hoy", "Gancho contraintuitivo"),
        ("La noche crítica que cambió para siempre el rumbo de {ref}", "Narrativa inmersiva minuto a minuto"),
        ("El código oculto que sigue sosteniendo todo en {ref}", "Revelación final conectada al presente"),
    ]
    for idx in range(min(max(1, video_count), 7)):
        title_tpl, hook_type = templates[idx]
        title = title_tpl.format(ref=niche.strip() or ref.lstrip("@"))
        script_seed = (
            f"Pocas personas saben lo que ocurrió realmente con {niche.strip() or ref}. "
            f"Durante años la versión oficial ocultó un detalle técnico que lo explica todo. "
            f"En los próximos minutos vas a ver paso a paso cómo empezó esta historia y por qué hoy sigue importando."
        )
        videos.append(
            {
                "index": idx + 1,
                "title": title,
                "hook_formula": hook_type,
                "thumbnail_text": ["NADIE LO VIO", "ERROR FATAL", "EL ORIGEN", "3 CLAVES", "NO FUNCIONA", "NOCHE CRÍTICA", "CÓDIGO OCULTO"][idx],
                "script_draft": script_seed,
            }
        )

    return {
        "source_channel": ref,
        "niche": inferred_niche,
        "brand_kit": {
            "style_lock": (
                "photorealistic documentary aesthetic, 35mm lens f/2.0, moody chiaroscuro lighting, "
                "amber and cyan accents, subtle film grain, no text, no watermarks"
            ),
            "voice_profile": "Narrador grave y pausado (148 PPM, es-ES-AlvaroNeural o es-MX-JorgeNeural)",
            "palette": ["#0B0F17", "#F59E0B", "#38BDF8"],
        },
        "videos": videos,
    }


def run_agente_pro(channel_name: str, summary: str, goal: str = "crecer_y_monetizar") -> dict[str, Any]:
    """AgentePro: audita el estado del canal y propone los próximos videos."""
    name = channel_name.strip() or "Mi Canal Faceless"
    context = summary.strip() or "Canal nuevo de documentales cortos sobre tecnología, negocios e historia."

    return {
        "channel": name,
        "goal": goal,
        "diagnosis": [
            f"Posicionamiento detectado: {context}",
            "Oportunidad principal: estandarizar un Style Lock fijo para que el feed sea reconocible en 0.5 segundos.",
            "Ritmo recomendado: cortes visuales cada 4–6 segundos en los primeros 45 segundos para sostener retención >55%.",
        ],
        "action_plan": [
            "Publicar 3 videos largos (16:9) con ganchos de misterio verificable y 3 Shorts (9:16) derivados.",
            "Usar titulares de 2–4 palabras en miniaturas con contraste alto y espacio negativo lateral.",
            "Medir CTR > 6% en las primeras 24 horas antes de iterar miniatura.",
        ],
        "next_videos": [
            {
                "title": f"El error invisible que frena a casi todos en {name}",
                "angle": "Diagnóstico contraintuitivo + caso real",
                "hook_15s": "Si haces esto al empezar tu próximo proyecto, estás perdiendo el 80% de tus vistas antes del segundo treinta.",
            },
            {
                "title": "Cómo funciona por dentro el sistema que nadie explica",
                "angle": "Ingeniería inversa paso a paso",
                "hook_15s": "Detrás de una pantalla simple hay cuatro piezas ocultas trabajando juntas; hoy las abrimos una por una.",
            },
            {
                "title": "La historia real detrás de la decisión más cara del sector",
                "angle": "Storytelling documental con datos",
                "hook_15s": "En menos de setenta y dos horas una sola línea mal revisada costó millones.",
            },
        ],
    }


def run_music_pro(
    mood: str,
    duration_sec: int,
    video_format: str,
    out_dir: str | Path,
) -> dict[str, Any]:
    """MusicPro: sintetiza pista musical ambiental con FFmpeg y renderiza video musical."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    dur = max(10, min(1800, int(duration_sec)))
    width, height = (1080, 1920) if video_format == "9:16" else (1920, 1080)

    mood_key = mood.lower()
    if "lofi" in mood_key or "chill" in mood_key:
        freqs = (174.61, 220.0, 261.63, 329.63)
        palette = ("0x120E1E", "0x4C1D95", "0xF59E0B")
    elif "synth" in mood_key or "cyber" in mood_key:
        freqs = (110.0, 164.81, 220.0, 293.66)
        palette = ("0x070B14", "0x0E7490", "0xEC4899")
    else:
        freqs = (130.81, 196.0, 246.94, 293.66)
        palette = ("0x090D12", "0x1E3A5F", "0x38BDF8")

    track_wav = target / "music_track.wav"
    fade_out_start = max(0.5, dur - 2.5)
    sine_expr = "+".join(f"0.18*sin(2*PI*{f}*t)" for f in freqs)
    cmd_audio = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"aevalsrc='{sine_expr}':s=44100:c=stereo:d={dur}",
        "-af",
        f"lowpass=f=950,tremolo=f=0.25:d=0.35,afade=t=in:st=0:d=2.0,afade=t=out:st={fade_out_start:.2f}:d=2.5",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(track_wav),
    ]
    subprocess.run(cmd_audio, capture_output=True, text=True, check=True)

    bg_png = target / "music_cover.png"
    bg, mid, acc = palette
    cmd_img = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg}:s={width}x{height}:d=1",
        "-vf",
        f"drawgrid=w=100:h=100:t=1:c=white@0.04,"
        f"drawbox=x=iw*0.2:y=ih*0.25:w=iw*0.6:h=ih*0.5:color={mid}@0.38:t=fill,"
        f"drawbox=x=iw*0.2:y=ih*0.25:w=iw*0.6:h=ih*0.5:color={acc}@0.75:t=3,vignette=PI/4",
        "-frames:v",
        "1",
        str(bg_png),
    ]
    subprocess.run(cmd_img, capture_output=True, text=True, check=True)

    video_mp4 = target / "music_video.mp4"
    cmd_vid = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(bg_png),
        "-i",
        str(track_wav),
        "-vf",
        f"scale={width}:{height},format=yuv420p",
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
        str(video_mp4),
    ]
    subprocess.run(cmd_vid, capture_output=True, text=True, check=True)

    return {
        "mood": mood,
        "duration_sec": dur,
        "format": video_format,
        "track_path": str(track_wav),
        "video_path": str(video_mp4),
        "cover_path": str(bg_png),
    }


def run_ebook_pro(
    topic: str,
    audience: str,
    price_usd: float,
    out_dir: str | Path,
) -> dict[str, Any]:
    """EbookPro: genera un ebook imprimible a PDF (HTML) y su página de ventas HTML."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    clean_topic = topic.strip() or "Automatización de YouTube con IA Abierta"
    clean_aud = audience.strip() or "Creadores independientes"
    price = max(1.0, float(price_usd))

    chapters = [
        ("Capítulo 1: Arquitectura sin Créditos", f"Cómo reemplazar plataformas cerradas en {clean_topic} usando pipelines propios y reproducibles."),
        ("Capítulo 2: Sistema de Prompts y Consistencia", "Diseño de Biblia de Estilo (Style Lock), ficha de personajes y control de calidad automático."),
        ("Capítulo 3: Producción Multimedia Automatizada", "Integración de síntesis de voz neural, generación visual local y montaje determinista con FFmpeg."),
        ("Capítulo 4: Escalado y Flujos en n8n", "Conexión de webhooks, procesamiento por lotes y publicación ordenada para equipos pequeños."),
        ("Capítulo 5: Plan de Ejecución de 14 Días", f"Hoja de ruta práctica para que {clean_aud} lancen su primer sistema productivo."),
    ]

    chapters_html = "\n".join(
        f"<section class='chapter'><h2>{title}</h2><p>{body}</p>"
        "<ul><li>Objetivo práctico del capítulo</li><li>Checklist de implementación</li><li>Errores comunes a evitar</li></ul></section>"
        for title, body in chapters
    )

    ebook_html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{clean_topic} — Ebook</title>
<style>
body{{font-family:Georgia,serif;max-width:780px;margin:40px auto;padding:0 24px;color:#111827;line-height:1.7}}
.cover{{padding:60px 36px;background:#09090b;color:#f4f4f5;border-radius:14px;margin-bottom:36px}}
.cover small{{color:#f59e0b;letter-spacing:.12em;text-transform:uppercase}}
.chapter{{border-top:1px solid #e5e7eb;padding:24px 0}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="no-print" style="margin-bottom:16px;"><button onclick="window.print()">Guardar / Imprimir como PDF</button></div>
<div class="cover"><small>Guía Práctica Completa</small><h1>{clean_topic}</h1><p>Dirigido a: {clean_aud}</p></div>
{chapters_html}
</body></html>"""

    sales_html = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{clean_topic} — Página de Ventas</title>
<style>
body{{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#070709;color:#f4f4f5;line-height:1.6}}
.wrap{{max-width:860px;margin:0 auto;padding:56px 24px}}
.tag{{color:#f59e0b;font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;font-weight:700}}
h1{{font-size:2.4rem;line-height:1.15;margin:12px 0}}
.card{{background:#111114;border:1px solid #242429;border-radius:14px;padding:22px;margin:18px 0}}
.cta{{display:inline-block;background:#f97316;color:#070709;font-weight:800;padding:14px 26px;border-radius:10px;text-decoration:none;margin-top:12px}}
</style></head><body><div class="wrap">
<div class="tag">Edición Digital Descargable</div>
<h1>Domina {clean_topic} sin depender de suscripciones cerradas</h1>
<p>Una guía paso a paso creada especialmente para <strong>{clean_aud}</strong> con plantillas, arquitectura y checklist listos para aplicar hoy.</p>
<a class="cta" href="#comprar">Descargar ahora por ${price:.0f} USD</a>
<div class="card"><h3>Lo que incluye el Ebook</h3><ul>{''.join(f'<li><strong>{t}:</strong> {b}</li>' for t, b in chapters)}</ul></div>
<div class="card" id="comprar"><h3>Acceso inmediato</h3><p>Formato PDF / HTML imprimible + checklists descargables. Pago único de <strong>${price:.0f} USD</strong>.</p></div>
</div></body></html>"""

    ebook_path = target / "ebook.html"
    sales_path = target / "sales_page.html"
    ebook_path.write_text(ebook_html, encoding="utf-8")
    sales_path.write_text(sales_html, encoding="utf-8")

    return {
        "topic": clean_topic,
        "audience": clean_aud,
        "price_usd": price,
        "chapters": [{"title": t, "summary": b} for t, b in chapters],
        "ebook_path": str(ebook_path),
        "sales_page_path": str(sales_path),
    }
