#!/usr/bin/env bash
# Compute Engine startup script. Runs on every boot: installs Docker once, fetches the
# latest source bundle from Cloud Storage, keeps secrets in /opt/ams/.env, and (re)starts
# the stack. To redeploy, upload a new bundle and reset the VM (deploy/gcp/deploy.sh does both).
set -euo pipefail
exec > >(tee -a /var/log/ams-startup.log) 2>&1
echo "== AI Music Studio startup $(date -u)"

meta() { curl -fsS -H "Metadata-Flavor: Google" \
  "http://metadata.google.internal/computeMetadata/v1/instance/attributes/$1"; }
APP_DOMAIN="$(meta app-domain)"
SOURCE_URI="$(meta source-uri)"
LYRICS_PROVIDER="$(meta lyrics-provider 2>/dev/null || echo local)"

# Swap: headroom for Whisper + Basic Pitch on a small machine.
if ! swapon --show | grep -q /swapfile; then
  [ -f /swapfile ] || { fallocate -l 4G /swapfile; chmod 600 /swapfile; mkswap /swapfile; }
  swapon /swapfile
fi

if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi

mkdir -p /opt/ams
if [ ! -f /opt/ams/.env ]; then
  umask 077
  cat > /opt/ams/.env <<ENV
POSTGRES_USER=ams
POSTGRES_PASSWORD=$(openssl rand -hex 24)
POSTGRES_DB=ams
ENVIRONMENT=production
JWT_SECRET=$(openssl rand -hex 32)
COOKIE_SECURE=true
S3_ACCESS_KEY_ID=ams
S3_SECRET_ACCESS_KEY=$(openssl rand -hex 24)
LYRICS_PROVIDER=${LYRICS_PROVIDER}
ENV
fi
# Domain can change if the IP changes; keep it in sync with the VM metadata.
sed -i '/^APP_DOMAIN=/d;/^PUBLIC_APP_URL=/d' /opt/ams/.env
printf 'APP_DOMAIN=%s\nPUBLIC_APP_URL=https://%s\n' "$APP_DOMAIN" "$APP_DOMAIN" >> /opt/ams/.env

rm -rf /opt/ams/src.new && mkdir -p /opt/ams/src.new
gcloud storage cp "$SOURCE_URI" /opt/ams/source.tar.gz
tar -xzf /opt/ams/source.tar.gz -C /opt/ams/src.new
rm -rf /opt/ams/src && mv /opt/ams/src.new /opt/ams/src

cd /opt/ams/src
# Fixed project name so volumes (database, audio, models) survive redeploys.
docker compose -p ams --env-file /opt/ams/.env \
  -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build --remove-orphans
docker image prune -f
echo "== Up: https://${APP_DOMAIN}"
