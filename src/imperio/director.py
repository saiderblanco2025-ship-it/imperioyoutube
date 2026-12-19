"""Motor Director Audiovisual: segmentación rítmica, Style Lock y generación de prompts."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .models import CAMERA_MOTIONS, ProductionPackage, Scene
from .validator import estimate_duration_sec, validate_package

_NICHE_PROFILES: dict[str, dict[str, str]] = {
    "documental_misterio_tech": {
        "style_lock": (
            "photorealistic neo-noir documentary still, shot on 35mm anamorphic lens f/2.0, "
            "low-key chiaroscuro lighting with cold cyan CRT glow and amber tungsten accents, "
            "deep slate shadows, fine 35mm film grain, shallow depth of field, high contrast color grade, "
            "no text, no watermarks, no captions"
        ),
        "voice_direction": (
            "Voz masculina o femenina grave, pausada e inmersiva; 145-155 PPM, "
            "énfasis dramático controlado en cifras y giros narrativos."
        ),
        "music_mood": "Dark ambient synth pulse con bajos tensos y ticks rítmicos sutiles",
    },
    "finanzas_negocios": {
        "style_lock": (
            "editorial cinematic photography, shot on 50mm prime lens f/2.8, "
            "dramatic rim lighting in emerald green and warm gold against charcoal shadows, "
            "crisp architectural geometry, natural film texture, shallow depth of field, "
            "no text, no watermarks, no captions"
        ),
        "voice_direction": (
            "Tono autoritativo, analítico y claro; 150-160 PPM, articulación precisa "
            "y micro-pausas antes de cada dato clave."
        ),
        "music_mood": "Minimal corporate tension pulse con percusión electrónica limpia",
    },
    "ciencia_historia": {
        "style_lock": (
            "cinematic historical documentary photography, shot on 35mm spherical lens f/2.4, "
            "volumetric dust rays in warm sepia and muted cobalt shadows, tactile analog textures, "
            "balanced rule-of-thirds composition, subtle film grain, "
            "no text, no watermarks, no captions"
        ),
        "voice_direction": (
            "Narrador documental reflexivo, timbre cálido, 145-150 PPM, "
            "transiciones suaves entre tensión y revelación."
        ),
        "music_mood": "Orquestal minimalista con cuerdas sostenidas y piano grave",
    },
}

_VISUAL_MOTIF_RULES: list[tuple[tuple[str, ...], str]] = [
    (
        ("ingeniero", "programador", "engineer", "developer", "solitario", "trabajó", "trabajando"),
        "focused software engineer seated at an old steel desk, illuminated from below by phosphor monitors",
    ),
    (
        ("servidor", "servidores", "server", "cintas", "magnéticas", "sótano", "sala", "datacenter"),
        "narrow underground server room packed with towering magnetic tape racks, blinking status LEDs, heavy cables on concrete floor",
    ),
    (
        ("monitor", "crt", "pantalla", "código", "code", "fallo", "bug", "error"),
        "close-up over-the-shoulder framing of a curved cathode-ray monitor reflecting glowing lines of terminal logic in eyeglasses",
    ),
    (
        ("banco", "bancarios", "financieros", "economía", "transferencias", "dinero", "millones", "global"),
        "wide architectural view of a glass financial district skyline at night with cold reflections on wet asphalt and fiber-optic light trails",
    ),
    (
        ("apagón", "noche", "irreversible", "peligro", "amenazaba", "milenio", "1999"),
        "high-angle wide shot of a dim control room during power fluctuation, emergency amber strobe casting long shadows across steel consoles",
    ),
    (
        ("teléfono", "telefono", "hoy", "semana", "móvil", "phone", "actual"),
        "macro close-up of a person holding a sleek modern smartphone in a dimly lit commuter train, subtle city bokeh behind",
    ),
    (
        ("azúcar", "azucar", "gaseosa", "dulce", "dulces", "cucharaditas", "refresco", "fruta", "postre"),
        "macro tabletop close-up of sugar cubes stacked beside a clear glass measuring cup and fresh berries on a bright kitchen counter",
    ),
    (
        ("sangre", "cuerpo", "corazón", "corazon", "caminar", "caminando", "energía", "energia", "músculos", "musculos"),
        "clean visual metaphor of an energetic runner stepping into bright morning sunlight along a tree-lined park path, crisp shallow depth",
    ),
    (
        ("cerebro", "mente", "hábito", "habito", "dormir", "sueño", "sueno", "dopamina", "memoria", "estrés", "estres"),
        "stylized glowing neural network and calm bedroom window at dawn with soft light streaming over an open notebook",
    ),
    (
        ("carro", "carros", "motor", "eléctrico", "electrico", "frenas", "abs", "llantas", "volante"),
        "clean cutaway workshop view of a precision car engine and shining brake rotor illuminated under warm overhead studio lamps",
    ),
    (
        ("viaje", "viajar", "avión", "avion", "tren", "japón", "japon", "islandia", "camino"),
        "panoramic scenic composition of a sleek passenger train gliding past coastal mountains at golden hour",
    ),
]


def detect_niche(script: str) -> str:
    """Infiere el nicho más efectivo a partir del vocabulario del guion."""
    lowered = script.lower()
    if any(k in lowered for k in ("servidor", "código", "crt", "digital", "fallo", "hack", "ia", "datos")):
        return "documental_misterio_tech"
    if any(k in lowered for k in ("dinero", "mercado", "inversión", "empresa", "millones", "banco", "rentabilidad")):
        return "finanzas_negocios"
    return "ciencia_historia"


def detect_character_sheet(script: str, character_sheet_override: str | None = None) -> str:
    """Extrae una ficha física inmutable si hay un protagonista recurrente claro o usa el override del usuario."""
    if character_sheet_override and character_sheet_override.strip():
        return character_sheet_override.strip()
    lowered = script.lower()
    if any(k in lowered for k in ("ingeniero", "programador", "técnico", "engineer")):
        return (
            "Lean male systems engineer in his late 30s, short tousled dark hair, "
            "thin wire-rimmed glasses, rolled-up olive flannel shirt over a faded charcoal t-shirt, "
            "subtle under-eye fatigue shadows"
        )
    if any(k in lowered for k in ("detective", "investigador", "periodista")):
        return (
            "Seasoned investigative journalist in her early 40s, shoulder-length dark hair tied back, "
            "structured navy trench coat over a cream knit sweater, sharp observant posture"
        )
    return "N/A"


def segment_script(script: str, min_words: int = 10, max_words: int = 22) -> list[str]:
    """Divide el guion en escenas de 10-22 palabras sin omitir ni alterar ninguna palabra."""
    words = script.strip().split()
    if not words:
        return []
    if len(words) <= max_words:
        return [" ".join(words)]

    chunks: list[str] = []
    idx = 0
    total = len(words)
    target = (min_words + max_words) // 2

    while idx < total:
        remaining = total - idx
        if remaining <= max_words:
            chunks.append(" ".join(words[idx:]))
            break

        # Evita dejar un último fragmento huérfano por debajo de min_words
        if remaining < min_words + max_words and remaining >= min_words * 2:
            split_at = idx + (remaining // 2)
            chunks.append(" ".join(words[idx:split_at]))
            chunks.append(" ".join(words[split_at:]))
            break

        # Busca límite natural de oración o cláusula dentro de [min_words, max_words]
        best_end = min(idx + target, total)
        punct_candidates: list[tuple[int, int]] = []
        upper = min(idx + max_words, total)
        for pos in range(idx + min_words, upper + 1):
            last_char = words[pos - 1][-1]
            if last_char in ".!?":
                punct_candidates.append((0, abs(pos - (idx + target))))
                best_end = pos
                break
            if last_char in ";,:":
                punct_candidates.append((pos, abs(pos - (idx + target))))

        if not words[best_end - 1].endswith((".", "!", "?")) and punct_candidates:
            punct_candidates.sort(key=lambda item: item[1])
            best_end = punct_candidates[0][0]

        # Asegura que el remanente no quede menor que min_words si es posible ajustar
        rem_after = total - best_end
        if 0 < rem_after < min_words and best_end - idx > min_words:
            shift = min(min_words - rem_after, (best_end - idx) - min_words)
            best_end -= shift

        chunks.append(" ".join(words[idx:best_end]))
        idx = best_end

    return chunks


def _build_scene_visual(
    chunk: str,
    scene_idx: int,
    style_lock: str,
    character_sheet: str,
    aspect_ratio: str,
) -> tuple[str, str]:
    """Construye un prompt visual técnico en inglés y un SFX coherente para la escena."""
    lowered = chunk.lower()
    word_tokens = set(re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ0-9]+", lowered))
    matched_action = None
    for keywords, motif in _VISUAL_MOTIF_RULES:
        if any(word in word_tokens for word in keywords):
            matched_action = motif
            break

    if matched_action is None:
        framing_cycle = (
            "wide establishing composition with leading architectural lines and atmospheric haze",
            "medium tracking shot focusing on tactile physical objects and warm-cool light contrast",
            "tight macro detail shot with crisp foreground focus and soft background bokeh",
        )
        matched_action = framing_cycle[(scene_idx - 1) % len(framing_cycle)]

    if character_sheet != "N/A":
        character_triggers = {"ingeniero", "trabajó", "él", "ella", "solitario", "su", "engineer", "cuerpo", "persona", "tú", "tu", "mente", "cerebro"}
        uses_character = bool(word_tokens & character_triggers) or (scene_idx % 2 == 1)
    else:
        uses_character = False
    parts = [matched_action]
    if uses_character:
        parts.append(character_sheet)
    parts.append(style_lock)
    parts.append(f"aspect ratio {aspect_ratio}")

    sfx = "low digital hum and subtle tape click"
    if word_tokens & {"fallo", "borrar", "apagón", "amenazaba", "peligro"}:
        sfx = "deep sub-bass tension swell with distant relay click"
    elif word_tokens & {"teléfono", "telefono", "hoy", "transferencias", "actual"}:
        sfx = "crisp modern UI chime layered over soft room tone"
    elif scene_idx == 1:
        sfx = "cinematic low-end whoosh into quiet room tone"

    return ", ".join(parts), sfx


def words_bounds_for_scene_seconds(seconds_per_scene: int = 4) -> tuple[int, int]:
    """Calcula el rango óptimo de palabras por escena a 150 PPM según el ritmo configurado."""
    sec = max(4, min(15, int(seconds_per_scene)))
    if sec <= 5:
        return (10, 22)
    target = round(sec * 2.5)
    min_w = max(10, target - 4)
    max_w = max(min_w + 6, min(40, target + 5))
    return (min_w, max_w)


def generate_package_deterministic(
    script: str,
    video_format: str = "16:9",
    style_override: str | None = None,
    seconds_per_scene: int = 4,
    character_sheet_override: str | None = None,
) -> ProductionPackage:
    """Genera el paquete completo de producción sin llamadas externas a LLM."""
    niche = detect_niche(script)
    profile = _NICHE_PROFILES[niche]
    style_lock = style_override.strip() if style_override else profile["style_lock"]
    character_sheet = detect_character_sheet(script, character_sheet_override=character_sheet_override)
    min_w, max_w = words_bounds_for_scene_seconds(seconds_per_scene)
    chunks = segment_script(script, min_words=min_w, max_words=max_w)

    scenes: list[Scene] = []
    total_chunks = len(chunks)
    max_dur = max(9.5, min(15.0, float(seconds_per_scene) * 1.6))
    for idx, chunk in enumerate(chunks, start=1):
        duration = max(3.5, min(max_dur, estimate_duration_sec(chunk, wpm=150)))
        image_prompt, sfx = _build_scene_visual(
            chunk=chunk,
            scene_idx=idx,
            style_lock=style_lock,
            character_sheet=character_sheet,
            aspect_ratio=video_format,
        )
        camera_motion = CAMERA_MOTIONS[(idx - 1) % len(CAMERA_MOTIONS)]
        if idx == total_chunks:
            transition = "dip_to_black"
        elif idx % 3 == 0:
            transition = "crossfade"
        else:
            transition = "cut"

        scenes.append(
            Scene(
                scene_id=idx,
                duration_sec=duration,
                narration_text=chunk,
                image_prompt=image_prompt,
                camera_motion=camera_motion,
                transition=transition,
                sfx=sfx,
                music_cue=profile["music_mood"] if idx == 1 else "",
            )
        )

    return ProductionPackage(
        format=video_format,
        niche=niche,
        style_lock=style_lock,
        character_sheet=character_sheet,
        voice_direction=profile["voice_direction"],
        music_mood=profile["music_mood"],
        source_script=script.strip(),
        scenes=scenes,
    )


def _extract_json_block(raw_text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    candidate = fenced.group(1) if fenced else raw_text.strip()
    return json.loads(candidate)


def _resolve_llm_config(
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[str, str, str]:
    """Resuelve endpoint/key/modelo desde argumentos o DEEPINFRA / GEMINI / OPENROUTER / OPENAI / IMPERIO_LLM."""
    endpoint = (base_url or os.getenv("IMPERIO_LLM_BASE_URL", "")).strip().rstrip("/")
    key = (api_key or os.getenv("IMPERIO_LLM_API_KEY", "")).strip()
    llm_model = (model or os.getenv("IMPERIO_LLM_MODEL", "")).strip()

    if not endpoint:
        if os.getenv("DEEPINFRA_API_KEY"):
            return (
                "https://api.deepinfra.com/v1/openai",
                os.environ["DEEPINFRA_API_KEY"].strip(),
                llm_model or os.getenv("IMPERIO_DEEPINFRA_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
            )
        if os.getenv("GEMINI_API_KEY"):
            return (
                "https://generativelanguage.googleapis.com/v1beta/openai",
                os.environ["GEMINI_API_KEY"].strip(),
                llm_model or "gemini-3.5-flash-lite",
            )
        if os.getenv("OPENROUTER_API_KEY"):
            return (
                "https://openrouter.ai/api/v1",
                os.environ["OPENROUTER_API_KEY"].strip(),
                llm_model or "google/gemini-2.5-flash",
            )
        if os.getenv("OPENAI_API_KEY"):
            return (
                "https://api.openai.com/v1",
                os.environ["OPENAI_API_KEY"].strip(),
                llm_model or "gpt-4.1-mini",
            )
    return endpoint, (key or "ollama"), (llm_model or "qwen2.5:14b")


def _post_chat_completion(
    endpoint: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.35,
    timeout: int = 120,
) -> str:
    """Ejecuta chat/completions con reintento automático ante saturación 429/503."""
    body = json.dumps(
        {
            "model": model,
            "temperature": temperature,
            "messages": messages,
        }
    ).encode("utf-8")
    last_exc: Exception | None = None
    for attempt in range(3):
        req = urllib.request.Request(
            f"{endpoint}/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                response_json = json.loads(resp.read().decode("utf-8"))
            return str(response_json["choices"][0]["message"]["content"])
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"Error conectando con el LLM en {endpoint}: {exc}") from exc
        except urllib.error.URLError as exc:
            last_exc = exc
            raise RuntimeError(f"Error conectando con el LLM en {endpoint}: {exc}") from exc
    raise RuntimeError(f"Error conectando con el LLM en {endpoint}: {last_exc}")


def generate_package_llm(
    script: str,
    video_format: str = "16:9",
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    style_override: str | None = None,
    seconds_per_scene: int = 4,
    character_sheet_override: str | None = None,
) -> ProductionPackage:
    """Genera el paquete usando Gemini, OpenRouter, OpenAI, Ollama o cualquier endpoint compatible.

    Soporta guiones largos (20–60+ minutos) procesándolos por bloques manteniendo Style Lock fijo
    y conservando palabra por palabra cada escena del guion original.
    """
    endpoint, key, llm_model = _resolve_llm_config(base_url, api_key, model)
    if not endpoint:
        raise ValueError("No hay ningún LLM configurado (GEMINI_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY o IMPERIO_LLM_BASE_URL).")

    prompt_path = Path(__file__).resolve().parents[2] / "prompts" / "director_audiovisual.md"
    system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

    min_w, max_w = words_bounds_for_scene_seconds(seconds_per_scene)
    all_chunks = segment_script(script, min_words=min_w, max_words=max_w)
    block_size = 16
    chunk_blocks = [all_chunks[i : i + block_size] for i in range(0, max(1, len(all_chunks)), block_size)]

    master_meta: dict[str, Any] | None = None
    all_scenes: list[dict[str, Any]] = []
    niche_guess = detect_niche(script)
    fallback_profile = _NICHE_PROFILES[niche_guess]
    forced_char = (character_sheet_override or "").strip()

    for b_idx, block_chunks in enumerate(chunk_blocks):
        numbered_lines = "\n".join(f"[{idx + 1}] {ch}" for idx, ch in enumerate(block_chunks))
        locked_instruction = ""
        if style_override:
            locked_instruction += f"\nUsa OBLIGATORIAMENTE este style_lock en cada image_prompt: {style_override.strip()}"
        if forced_char:
            locked_instruction += f"\nUsa OBLIGATORIAMENTE este character_sheet cuando aparezca el personaje: {forced_char}"
        if master_meta is not None:
            locked_instruction += (
                f"\nMantén EXACTAMENTE este style_lock: {master_meta['style_lock']}"
                f"\nMantén EXACTAMENTE este character_sheet: {master_meta['character_sheet']}"
            )
        user_message = (
            f"Formato solicitado: {video_format}. Ritmo objetivo: ~{seconds_per_scene}s por escena. "
            f"Debes devolver exactamente {len(block_chunks)} objetos en 'scenes', uno por cada línea numerada [1]..[{len(block_chunks)}]."
            f"{locked_instruction}\n"
            "En cada escena escribe un 'image_prompt' en inglés concreto, visual y específico para su frase (prohibido texto dentro de la imagen o palabras vagas).\n"
            "Devuelve EXCLUSIVAMENTE un objeto JSON válido con las claves: "
            "format, niche, style_lock, character_sheet, voice_direction, music_mood, scenes "
            "(cada objeto: scene_id, duration_sec, narration_text, image_prompt, camera_motion, transition, sfx).\n\n"
            f"ESCENAS EXACTAS DEL BLOQUE:\n{numbered_lines}"
        )
        parsed: dict[str, Any] = {}
        try:
            content = _post_chat_completion(
                endpoint=endpoint,
                api_key=key,
                model=llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.35,
            )
            parsed = _extract_json_block(content)
        except Exception:
            parsed = {}

        if master_meta is None:
            master_meta = {
                "format": video_format,
                "niche": parsed.get("niche") or niche_guess,
                "style_lock": style_override.strip() if style_override else (parsed.get("style_lock") or fallback_profile["style_lock"]),
                "character_sheet": forced_char or parsed.get("character_sheet") or detect_character_sheet(script),
                "voice_direction": parsed.get("voice_direction") or fallback_profile["voice_direction"],
                "music_mood": parsed.get("music_mood") or fallback_profile["music_mood"],
            }

        llm_scenes = list(parsed.get("scenes") or [])
        for local_idx, exact_chunk in enumerate(block_chunks):
            cand = llm_scenes[local_idx] if local_idx < len(llm_scenes) and isinstance(llm_scenes[local_idx], dict) else {}
            global_idx = len(all_scenes) + 1
            raw_prompt = str(cand.get("image_prompt") or "").strip()
            if not raw_prompt or len(raw_prompt) < 18:
                raw_prompt, fallback_sfx = _build_scene_visual(
                    chunk=exact_chunk,
                    scene_idx=global_idx,
                    style_lock=master_meta["style_lock"],
                    character_sheet=master_meta["character_sheet"],
                    aspect_ratio=video_format,
                )
            else:
                # Garantiza style_lock presente si el LLM lo recortó y limpia menciones vagas
                if style_override and style_override.strip()[:24].lower() not in raw_prompt.lower():
                    raw_prompt = f"{raw_prompt}, {master_meta['style_lock']}, aspect ratio {video_format}"
                fallback_sfx = str(cand.get("sfx") or "subtle ambient whoosh")

            motion = str(cand.get("camera_motion") or CAMERA_MOTIONS[(global_idx - 1) % len(CAMERA_MOTIONS)])
            if motion not in CAMERA_MOTIONS:
                motion = CAMERA_MOTIONS[(global_idx - 1) % len(CAMERA_MOTIONS)]
            trans = str(cand.get("transition") or ("crossfade" if global_idx % 3 == 0 else "cut"))
            if trans not in ("cut", "crossfade", "dip_to_black"):
                trans = "cut"

            all_scenes.append(
                {
                    "scene_id": global_idx,
                    "duration_sec": max(3.5, round(estimate_duration_sec(exact_chunk, wpm=150), 2)),
                    "narration_text": exact_chunk,
                    "image_prompt": raw_prompt,
                    "camera_motion": motion,
                    "transition": trans,
                    "sfx": str(cand.get("sfx") or fallback_sfx),
                    "music_cue": master_meta["music_mood"] if global_idx == 1 else "",
                }
            )

    if not all_scenes:
        raise ValueError("El LLM no devolvió escenas utilizables.")

    merged = {
        **(master_meta or {}),
        "source_script": script.strip(),
        "scenes": all_scenes,
    }
    package = ProductionPackage.from_dict(merged)
    validation = validate_package(package, min_words=min_w, max_words=max_w)
    if not validation.is_valid:
        raise ValueError("El paquete devuelto por el LLM falló la validación: " + "; ".join(validation.errors))
    return package


def expand_long_script(
    topic: str,
    target_minutes: int = 20,
    language: str = "es",
    style_hint: str = "",
    mode: str = "auto",
) -> dict[str, Any]:
    """Genera un guion largo de narración continua (20, 30, 45, 60+ min a ~150 PPM)."""
    clean_topic = topic.strip() or "Cómo funcionan los sistemas invisibles detrás de la economía moderna"
    minutes = max(1, min(120, int(target_minutes)))
    target_words = minutes * 150
    num_chapters = max(2, min(24, round(minutes / 3)))
    words_per_chapter = max(120, round(target_words / num_chapters))

    endpoint, key, llm_model = _resolve_llm_config()
    if mode != "deterministic" and endpoint:
        try:
            lang_label = {"es": "español neutro", "en": "English", "pt": "português"}.get(language, language)
            outline_msg = (
                f"Crea una escaleta narrativa de exactamente {num_chapters} capítulos para un documental/video de YouTube "
                f"de {minutes} minutos en {lang_label} sobre: '{clean_topic}'. "
                f"{('Enfoque visual/estilo: ' + style_hint + '. ') if style_hint else ''}"
                "Devuelve SOLO un JSON válido con clave 'title' y 'chapters' (lista de objetos con 'chapter' y 'angle')."
            )
            raw_outline = _post_chat_completion(
                endpoint=endpoint,
                api_key=key,
                model=llm_model,
                messages=[
                    {"role": "system", "content": "Eres un guionista jefe de canales faceless de alta retención en YouTube."},
                    {"role": "user", "content": outline_msg},
                ],
                temperature=0.6,
                timeout=90,
            )
            outline_data = _extract_json_block(raw_outline)
            video_title = str(outline_data.get("title") or clean_topic).strip()
            chapters = list(outline_data.get("chapters") or [])[:num_chapters]
            if len(chapters) >= 2:
                parts: list[str] = []
                prev_tail = ""
                for idx, ch in enumerate(chapters, start=1):
                    ch_title = str(ch.get("chapter") or f"Parte {idx}")
                    ch_angle = str(ch.get("angle") or clean_topic)
                    ch_msg = (
                        f"Escribe ÚNICAMENTE la narración hablada (sin títulos, sin corchetes, sin acotaciones ni listas) "
                        f"del bloque {idx} de {len(chapters)} para el video '{video_title}' en {lang_label}.\n"
                        f"Tema del bloque: {ch_title} — {ch_angle}.\n"
                        f"Extensión estricta requerida: aproximadamente {words_per_chapter} palabras de narración fluida.\n"
                        f"{('Continúa naturalmente después de: ' + prev_tail) if prev_tail else 'Empieza con un gancho magnético en los primeros 15 segundos.'}"
                    )
                    seg = _post_chat_completion(
                        endpoint=endpoint,
                        api_key=key,
                        model=llm_model,
                        messages=[
                            {"role": "system", "content": "Escribes guiones hablados continuos listos para TTS profesional sin encabezados ni etiquetas."},
                            {"role": "user", "content": ch_msg},
                        ],
                        temperature=0.65,
                        timeout=90,
                    )
                    cleaned_seg = re.sub(r"\[[^\]]+\]|\*\*|#+\s*", "", seg).strip()
                    cleaned_seg = re.sub(r"\s+", " ", cleaned_seg)
                    parts.append(cleaned_seg)
                    prev_tail = " ".join(cleaned_seg.split()[-35:])
                full_script = " ".join(p for p in parts if p)
                wc = len(full_script.split())
                # Bucle de extensión si el LLM generó menos del 95% del tiempo programado
                extra_rounds = 0
                while wc < int(target_words * 0.95) and extra_rounds < 4:
                    extra_rounds += 1
                    missing_words = max(180, min(750, target_words - wc))
                    ext_msg = (
                        f"Continúa EXACTAMENTE la narración anterior sobre '{video_title}' en {lang_label} "
                        f"sin repetir ideas ni añadir encabezados.\n"
                        f"Aporta un nuevo desarrollo profundo de aproximadamente {missing_words} palabras "
                        f"continuando desde: {prev_tail}"
                    )
                    ext_seg = _post_chat_completion(
                        endpoint=endpoint,
                        api_key=key,
                        model=llm_model,
                        messages=[
                            {"role": "system", "content": "Escribes continuación hablada continua lista para TTS sin títulos ni viñetas."},
                            {"role": "user", "content": ext_msg},
                        ],
                        temperature=0.65,
                        timeout=90,
                    )
                    cleaned_ext = re.sub(r"\[[^\]]+\]|\*\*|#+\s*", "", ext_seg).strip()
                    cleaned_ext = re.sub(r"\s+", " ", cleaned_ext)
                    if not cleaned_ext or len(cleaned_ext.split()) < 30:
                        break
                    parts.append(cleaned_ext)
                    prev_tail = " ".join(cleaned_ext.split()[-35:])
                    full_script = " ".join(p for p in parts if p)
                    wc = len(full_script.split())

                if wc >= max(100, int(target_words * 0.50)):
                    # Si aún falta un pequeño tramo (<95%) tras las rondas LLM, completar con cierre estructurado
                    if wc < int(target_words * 0.95):
                        pad_idx = 0
                        while wc < int(target_words * 0.96):
                            pad_idx += 1
                            para = (
                                f"Profundizando aún más en este punto clave sobre {video_title}, conviene analizar las consecuencias prácticas a mediano plazo. "
                                f"Cuando observamos los datos con perspectiva completa, cada decisión aparentemente pequeña termina acumulando un impacto decisivo en el resultado final, "
                                f"especialmente cuando mantenemos constancia, medimos cada avance con criterio y evitamos los atajos improvisados que suelen frenar el progreso real."
                            )
                            parts.append(para)
                            full_script = " ".join(p for p in parts if p)
                            wc = len(full_script.split())
                    return {
                        "title": video_title,
                        "script": full_script,
                        "word_count": wc,
                        "estimated_minutes": round(wc / 150.0, 1),
                        "target_minutes": minutes,
                        "provider": llm_model,
                    }
        except Exception:
            pass

    # Fallback determinista estructurado por actos que garantiza la duración objetivo (~150 PPM)
    pillars = [
        ("El origen oculto del fenómeno", "cómo pequeños cambios acumulados terminan redefiniendo reglas enteras sin que casi nadie lo note al principio"),
        ("La mecánica invisible", "qué incentivos silenciosos mueven cada decisión cotidiana cuando analizamos los datos reales detrás del telón"),
        ("El error que cuesta años", "por qué la mayoría interpreta mal las señales tempranas y cae en soluciones rápidas que empeoran el problema"),
        ("El caso que lo cambió todo", "qué ocurre cuando una sola pieza del sistema se tensa al límite durante setenta y dos horas críticas"),
        ("Señales que casi nadie mide", "cuáles indicadores muestran antes que nadie hacia dónde se desplaza la ventaja real en los próximos meses"),
        ("La estrategia paso a paso", "cómo aplicar este marco práctico de manera ordenada, sostenible y verificable sin depender de la suerte"),
        ("Lo que viene después", "por qué quienes entienden esta arquitectura hoy toman mejores decisiones mientras el resto sigue reaccionando tarde"),
    ]
    blocks: list[str] = []
    idx = 0
    while len(" ".join(blocks).split()) < target_words:
        heading, angle = pillars[idx % len(pillars)]
        act_num = idx + 1
        para = (
            f"En esta parte número {act_num} sobre {clean_topic}, nos enfocamos en {heading.lower()}. "
            f"Cuando observamos {angle}, descubrimos que cada detalle aparentemente menor responde a una lógica más profunda. "
            f"Primero conviene revisar qué suposiciones damos por hechas sin comprobar la evidencia real, porque ahí es donde nacen las brechas más costosas. "
            f"A medida que conectamos los hechos históricos con las métricas actuales, aparece un patrón claro: quienes documentan el proceso completo, comparan alternativas con calma y ejecutan con disciplina constante multiplican sus resultados sin quemar recursos innecesarios. "
            f"Si analizamos el contexto completo alrededor de {clean_topic}, entendemos exactamente qué palancas conviene ajustar hoy, qué trampas conviene evitar desde el primer minuto y cómo sostener el ritmo durante todo el recorrido."
        )
        blocks.append(para)
        idx += 1

    words = " ".join(blocks).split()
    if len(words) > target_words + 60:
        words = words[: target_words + 30]
    full_script = " ".join(words)
    if full_script and full_script[-1] not in ".!?":
        full_script += "."
    wc = len(full_script.split())
    return {
        "title": clean_topic[:90],
        "script": full_script,
        "word_count": wc,
        "estimated_minutes": round(wc / 150.0, 1),
        "target_minutes": minutes,
        "provider": "deterministic",
    }


def create_production_package(
    script: str,
    video_format: str = "16:9",
    mode: str = "auto",
    style_override: str | None = None,
    seconds_per_scene: int = 4,
    character_sheet_override: str | None = None,
) -> ProductionPackage:
    """Punto de entrada principal: usa LLM si está configurado en modo llm/auto, o motor local."""
    if mode == "llm":
        return generate_package_llm(
            script=script,
            video_format=video_format,
            style_override=style_override,
            seconds_per_scene=seconds_per_scene,
            character_sheet_override=character_sheet_override,
        )
    if mode == "auto" and any(
        os.getenv(k) for k in ("IMPERIO_LLM_BASE_URL", "DEEPINFRA_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY")
    ):
        try:
            return generate_package_llm(
                script=script,
                video_format=video_format,
                style_override=style_override,
                seconds_per_scene=seconds_per_scene,
                character_sheet_override=character_sheet_override,
            )
        except Exception:
            return generate_package_deterministic(
                script=script,
                video_format=video_format,
                style_override=style_override,
                seconds_per_scene=seconds_per_scene,
                character_sheet_override=character_sheet_override,
            )
    return generate_package_deterministic(
        script=script,
        video_format=video_format,
        style_override=style_override,
        seconds_per_scene=seconds_per_scene,
        character_sheet_override=character_sheet_override,
    )
