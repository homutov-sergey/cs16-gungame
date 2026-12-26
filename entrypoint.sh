#!/bin/bash
set -euo pipefail
export HLDS_DIR="${HLDS_DIR:-/hlds}" DATA_DIR="${DATA_DIR:-/data}"
cd "$HLDS_DIR"

# Без пароля RCON админка не сможет управлять сервером: создаём случайный
if [ -z "${RCON_PASSWORD:-}" ]; then
  RCON_PASSWORD=$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')
fi
export RCON_PASSWORD

if [ -n "${ADMIN_PASSWORD:-}" ]; then
  ADMIN=1
else
  ADMIN=
  echo "ADMIN_PASSWORD не задан: веб-админка выключена"
fi

# Проверяет настройки, пишет конфиги игры и печатает: порт, слоты, карта
args=$(python3 /admin/admin.py render)

if [ -n "$ADMIN" ]; then
  ( while :; do python3 /admin/admin.py serve || true; echo "Админка перезапускается"; sleep 2; done ) &
fi

game=
trap 'trap - TERM INT; [ -z "$game" ] || kill "$game" 2>/dev/null || true; exit 0' TERM INT

# Игра перезапускается внутри контейнера, чтобы админка оставалась доступной.
# Три падения подряд быстрее чем за минуту: отключаем дополнения.
crashes=0
while :; do
  read -r port slots map <<<"$args"
  started=$SECONDS
  LD_LIBRARY_PATH=".:${LD_LIBRARY_PATH:-}" env -u ADMIN_PASSWORD ./hlds_linux -game cstrike -strictportbind \
    -ip 0.0.0.0 -port "$port" -pingboost 2 +sys_ticrate 500 +maxplayers "$slots" +map "$map" <&0 &
  game=$!
  code=0; wait "$game" || code=$?
  game=
  if (( SECONDS - started < 60 )); then crashes=$((crashes + 1)); else crashes=0; fi
  echo "Игровой сервер остановился (код $code)"
  if (( crashes == 3 )); then
    echo "Три падения подряд: запускаю без дополнений"
    python3 /admin/admin.py safe
  elif (( crashes >= 6 )); then
    echo "Сервер не запускается даже без дополнений" >&2
    exit 1
  fi
  sleep 2
  args=$(python3 /admin/admin.py render)
done
