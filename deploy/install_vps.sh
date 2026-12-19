#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${IMPERIO_DIR:-/opt/imperioyoutube}"
REPO_URL="https://github.com/saiderblanco2025-ship-it/imperioyoutube.git"
DOMAIN="${1:-}"

echo "=== Instalador VPS Tu Imperio YouTube ==="

if ! command -v docker >/dev/null 2>&1; then
  echo "[1/4] Instalando Docker Engine..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

if [ ! -d "$APP_DIR/.git" ]; then
  echo "[2/4] Clonando repositorio en $APP_DIR..."
  git clone "$REPO_URL" "$APP_DIR"
else
  echo "[2/4] Actualizando repositorio en $APP_DIR..."
  git -C "$APP_DIR" pull --ff-only
fi

cd "$APP_DIR"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Archivo .env inicial creado. Puedes pegar tus API keys en la web (⚙️ APIs) o editar $APP_DIR/.env."
fi

echo "[3/4] Construyendo imagen y levantando contenedor..."
if [ -n "$DOMAIN" ]; then
  export IMPERIO_DOMAIN="$DOMAIN"
  DOCKER_BUILDKIT=1 docker compose --profile https up -d --build
  echo "=== Listo con HTTPS automático: https://$DOMAIN ==="
else
  DOCKER_BUILDKIT=1 docker compose up -d --build
  PUBLIC_IP="$(curl -fsSL https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')"
  echo "=== Listo en línea: http://${PUBLIC_IP}:8765 ==="
fi
