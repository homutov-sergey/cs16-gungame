#!/bin/bash
set -euo pipefail
export HLDS_DIR="${HLDS_DIR:-/hlds}" DATA_DIR="${DATA_DIR:-/data}"
cd "$HLDS_DIR"

# Без пароля RCON админка не сможет управлять сервером: создаём случайный
if [ -z "${RCON_PASSWORD:-}" ]; then
  RCON_PASSWORD=$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')
fi
export RCON_PASSWORD

# Проверяет настройки, пишет конфиги игры и печатает: порт, слоты, карта
args=$(python3 /admin/admin.py render)
read -r port slots map <<<"$args"

if [ -n "${ADMIN_PASSWORD:-}" ]; then
  ( while :; do python3 /admin/admin.py serve || true; echo "Админка перезапускается"; sleep 2; done ) &
else
  echo "ADMIN_PASSWORD не задан: веб-админка выключена"
fi

export LD_LIBRARY_PATH=".:${LD_LIBRARY_PATH:-}"
exec env -u ADMIN_PASSWORD ./hlds_linux -game cstrike -strictportbind -ip 0.0.0.0 -port "$port" \
  -pingboost 2 +sys_ticrate 500 +maxplayers "$slots" +map "$map"
