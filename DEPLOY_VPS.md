# Despliegue en VPS Linux (Ubuntu / Debian / Docker)

## Opción 1: Instalación automática en 1 comando (sin dominio, abre por IP)
Conéctate por SSH a tu VPS (`ssh root@TU_IP_VPS`) y ejecuta:

```bash
curl -fsSL https://raw.githubusercontent.com/saiderblanco2025-ship-it/imperioyoutube/main/deploy/install_vps.sh | bash
```

Al terminar te imprimirá tu enlace en línea: **`http://TU_IP_VPS:8765`**.

## Opción 2: Con dominio propio y HTTPS automático (Caddy)
Apunta el registro DNS `A` de tu dominio hacia la IP de tu VPS y ejecuta:

```bash
curl -fsSL https://raw.githubusercontent.com/saiderblanco2025-ship-it/imperioyoutube/main/deploy/install_vps.sh | bash -s -- tudominio.com
```

Tu app quedará disponible en **`https://tudominio.com`** con certificado SSL gratuito y renovación automática.

## Puertos del firewall (UFW)
Si tu VPS usa UFW, abre los puertos necesarios:
- Sin dominio: `ufw allow 8765/tcp`
- Con dominio HTTPS: `ufw allow 80,443/tcp`

## Dónde se guardan tus API Keys y videos
- Las claves que configures desde **`⚙️ APIs`** en el navegador se guardan dentro del volumen persistente **`imperio_output`** (`/app/output/.env`), así no se pierden cuando actualices el código.
- Para actualizar el VPS a la última versión de GitHub:
  ```bash
  cd /opt/imperioyoutube && git pull && docker compose up -d --build
  ```
