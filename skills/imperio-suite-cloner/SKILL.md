---
name: imperio-suite-cloner
description: Clona de manera exacta e inmediata todo el programa y contexto de ImperioYouTube (motor Director Audiovisual, validador de continuidad, TTS Edge/Piper/OpenAI, generadores visuales ComfyUI/OpenAI/Procedural, ensamblador FFmpeg, workflow n8n, prompts, skills y pruebas) en cualquier carpeta destino. Úsala cuando el usuario pida clonar, replicar o desplegar todo este sistema igualito en un nuevo proyecto o sesión simultánea.
---

# Imperio Suite Cloner — Réplica Completa e Idéntica

## Cuándo usar esta Skill
Úsala cuando el usuario quiera:
- Clonar **todo este programa y contexto** (`imperioyoutube`) de forma exacta en otra carpeta o repositorio.
- Trabajar en **sesiones simultáneas** manteniendo exactamente el mismo motor creativo (`imperio-director`), arquitectura (`saas-reverse-engineer`), pipeline Python/FFmpeg y flujo `n8n`.

## Clonado Instantáneo (1 Comando)
Ejecuta el script clonador incluido en esta skill para copiar la plantilla completa y verificar que todas las pruebas pasen en la copia nueva:

```powershell
python "C:\Users\ACER\.gemini\config\skills\imperio-suite-cloner\scripts\clone_suite.py" --target "<RUTA_DESTINO>" --verify
```

### Opciones del Script
- `--target <ruta>`: Carpeta destino donde se creará el clon idéntico (se crea si no existe).
- `--overwrite`: Sobrescribe archivos existentes en destino si ya había archivos previos.
- `--verify`: Ejecuta `unittest discover` (incluyendo renderizado FFmpeg 1080p) e `imperio plan` en el nuevo clon para confirmar que quedó 100% operativo.

## Qué se clona exactamente
1. `src/imperio/`: `models.py`, `director.py`, `validator.py`, `exporters.py`, `tts.py`, `visual_gen.py`, `assembler.py`, `cli.py`, `__main__.py`.
2. `prompts/`: `director_audiovisual.md`, `reverse_engineer_saas.md`.
3. `skills/`: `imperio-director`, `saas-reverse-engineer`, `imperio-suite-cloner`.
4. `schemas/`: `production_package.schema.json`.
5. `n8n/`: `imperio-production-workflow.json`.
6. `examples/` y `tests/`: `guion_ejemplo.txt` y `test_pipeline.py`.
7. Configuración base: `README.md`, `requirements.txt`, `.env.example`.

## Skills Complementarias Instaladas Globalmente
- `imperio-director`: Motor creativo Style Lock + Guion Técnico + Payload JSON.
- `saas-reverse-engineer`: Desconstrucción funcional de herramientas SaaS de IA.
- `ffmpeg` (`digitalsamba/agent-video-toolkit`): Referencia avanzada de filtros y pipelines FFmpeg.
- `video-editing` y `content-engine` (`affaan-m/ecc`): Edición, montaje y sistemas de contenido multiplataforma.
- `yt-dlp` (`lwmxiaobei/yt-dlp-skill`): Descarga/extracción de audio, video y subtítulos de YouTube.
- `n8n-workflow-patterns` y `n8n-code-python` (`czlonkowski/n8n-skills`): Patrones y nodos Python para automatización en n8n.
