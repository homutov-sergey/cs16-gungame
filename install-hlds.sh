#!/bin/bash
# app 90 известен тем, что ставится не с первого раза, поэтому повторяем.
set -uo pipefail
mkdir -p /steamcmd /hlds
curl -fsSL --retry 5 https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz | tar xz -C /steamcmd || exit 1
for i in $(seq 1 10); do
  echo "== HLDS: попытка $i"
  /steamcmd/steamcmd.sh +force_install_dir /hlds +login anonymous \
    +app_set_config 90 mod cstrike +app_update 90 -beta steam_legacy validate +quit | tee /tmp/log
  if grep -q "Success! App '90' fully installed" /tmp/log \
     && [ -f /hlds/hlds_linux ] && [ -f /hlds/cstrike/liblist.gam ] && [ -f /hlds/cstrike/maps/de_dust2.bsp ]; then
    rm -rf /hlds/steamapps
    exit 0
  fi
  sleep 5
done
echo "Не удалось скачать HLDS из Steam" >&2; exit 1
