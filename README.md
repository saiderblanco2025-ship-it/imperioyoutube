# ImperioYouTube — Suite Abierta de Producción Audiovisual Automatizada

Suite modular de código abierto para transformar guiones o grabaciones de audio en paquetes completos de producción audiovisual, miniaturas y videos renderizados con subtítulos quemados para YouTube (`16:9` y `9:16`), sin depender de créditos cerrados ni plataformas propietarias.

## Arquitectura

1. **Motor Director (`src/imperio/director.py`)**:
   - Analiza el guion completo sin recortar ni resumir ninguna palabra.
   - Genera la **Biblia de Estilo (Style Lock)**, ficha de personajes fijos y dirección de voz.
   - Segmenta el guion en escenas de **10 a 22 palabras** (~4 a 8 segundos a 150 PPM).
   - Soporta cualquier LLM compatible con OpenAI/Ollama/Gemini o modo determinista local sin API.
2. **Entrada de Audio STT (`src/imperio/audio_input.py`)**:
   - Transcribe audio con `faster-whisper` local, API Whisper compatible o respaldo alineado por silencios FFmpeg, recortando y sincronizando la voz original escena por escena.
3. **Validador de Continuidad (`src/imperio/validator.py`)**:
   - Verifica que el texto concatenado de todas las escenas coincida al 100% con el guion original.
4. **Generadores Multimedia (`src/imperio/tts.py`, `src/imperio/visual_gen.py`, `src/imperio/thumbnail.py`)**:
   - **Voz:** `edge-tts` (gratuito), Piper local, APIs OpenAI-compatibles o generador offline de prueba.
   - **Imagen:** ComfyUI (Flux/SDXL local), API OpenAI-compatible o fallback visual procedural con FFmpeg.
   - **Miniaturas:** Composición `1280x720` con Style Lock heredado y tipografía de alto contraste (`thumbnail.png`).
5. **Ensamblador FFmpeg + Subtítulos ASS (`src/imperio/assembler.py`, `src/imperio/subtitles.py`)**:
   - Aplica movimientos de cámara (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`), transiciones (`cut`, `crossfade`, `dip_to_black`), `.srt` y quemado opcional de subtítulos `.ass`.
6. **Interfaz Web Local (`src/imperio/web/server.py`)**:
   - Panel visual en navegador (`python -m imperio ui`) con entrada por texto o audio, reproductor MP4 integrado, vista previa de miniatura y descargas.
7. **Orquestación (`n8n/imperio-production-workflow.json`)**:
   - Flujo importable en n8n para automatizar desde webhook hasta el `.mp4` y `thumbnail.png`.

## Uso Rápido

```powershell
$env:PYTHONPATH = "src"

# 1. Interfaz Web Studio local en navegador
python -m imperio ui --port 8765

# 2. Planificar guion (Biblia de Estilo + Tabla Markdown + Payload JSON + SRT)
python -m imperio plan --script examples/guion_ejemplo.txt --format 16:9 --out output/plan

# 3. Renderizar video completo con subtítulos quemados y miniatura
python -m imperio build --script examples/guion_ejemplo.txt --format 16:9 --tts edge --visuals procedural --burn-subs --thumbnail --out output/mi_video

# 4. Flujo Audio -> Video usando tu propia grabación
python -m imperio build --audio mi_voz.mp3 --script examples/guion_ejemplo.txt --format 9:16 --burn-subs --thumbnail --out output/short_audio
```

## Variables de Entorno Opcionales

Copia `.env.example` a `.env` si deseas conectar un LLM externo o ComfyUI local:
- `IMPERIO_LLM_BASE_URL` (ej. `http://localhost:11434/v1` para Ollama o endpoint OpenAI-compatible)
- `IMPERIO_LLM_API_KEY`
- `IMPERIO_LLM_MODEL`
- `IMPERIO_COMFYUI_URL` (ej. `http://127.0.0.1:8188`)
- `IMPERIO_STT_BASE_URL` / `IMPERIO_STT_API_KEY` (opcional si no usas `faster-whisper` local)
