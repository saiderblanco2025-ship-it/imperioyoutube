"""Clona de forma exacta todo el proyecto ImperioYouTube a una carpeta destino."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

IGNORE_NAMES = {"__pycache__", ".pytest_cache", "output", ".git", ".venv"}


def clone_suite(target_dir: Path, overwrite: bool = False) -> Path:
    """Copia la plantilla íntegra de ImperioYouTube al directorio destino."""
    skill_root = Path(__file__).resolve().parents[1]
    template_dir = skill_root / "template"
    if not template_dir.exists():
        raise FileNotFoundError(f"No se encontró la plantilla en {template_dir}")

    if target_dir.exists() and any(target_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"La carpeta destino {target_dir} no está vacía. Usa --overwrite para reemplazar archivos."
        )

    shutil.copytree(
        template_dir,
        target_dir,
        dirs_exist_ok=overwrite,
        ignore=shutil.ignore_patterns(*IGNORE_NAMES),
    )
    (target_dir / "output").mkdir(parents=True, exist_ok=True)
    return target_dir


def verify_clone(target_dir: Path) -> None:
    """Ejecuta las pruebas unitarias e integración FFmpeg sobre el clon."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(target_dir / "src")
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(target_dir / "tests"), "-v"],
        cwd=str(target_dir),
        env=env,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "imperio",
            "plan",
            "--script",
            str(target_dir / "examples" / "guion_ejemplo.txt"),
            "--format",
            "16:9",
            "--mode",
            "deterministic",
            "--out",
            str(target_dir / "output" / "verify_demo"),
        ],
        cwd=str(target_dir),
        env=env,
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clona el proyecto ImperioYouTube completo.")
    parser.add_argument("--target", required=True, help="Carpeta destino del clon.")
    parser.add_argument("--overwrite", action="store_true", help="Permite copiar sobre carpeta existente.")
    parser.add_argument("--verify", action="store_true", help="Ejecuta tests y plan de verificación tras clonar.")
    args = parser.parse_args(argv)

    dest = clone_suite(Path(args.target).resolve(), overwrite=args.overwrite)
    print(f"Clon creado exactamente en: {dest}")
    if args.verify:
        verify_clone(dest)
        print("Verificación completa: 100% operativa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
