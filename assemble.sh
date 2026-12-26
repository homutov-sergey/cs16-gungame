#!/bin/bash
# Собирает итоговое дерево /out, которое накладывается поверх HLDS.
set -euo pipefail
AMXX=https://www.amxmodx.org/amxxdrop/1.10
GRAPHS=https://raw.githubusercontent.com/yapb/graph/fb07ea45cc165b05c8d50fd69a939f08db55167e/graph
CS=/out/cstrike; AX=$CS/addons/amxmodx
one() { local f; f=$(find "$1" -name "$2" -type f | head -1); [ -n "$f" ] || { echo "не найден $2" >&2; exit 1; }; echo "$f"; }

mkdir -p $CS/dlls $CS/addons/metamod $CS/addons/yapb/bin $CS/addons/yapb/data/graph
curl -fsSL --retry 5 -o /tmp/base.tgz $AMXX/amxmodx-1.10.0-git5491-base-linux.tar.gz
curl -fsSL --retry 5 -o /tmp/cs.tgz   $AMXX/amxmodx-1.10.0-git5491-cstrike-linux.tar.gz
sha256sum -c - <<S
7f99cd07651eeaed15280ea99948b06798157ea96a4be3698919666f59a6c392  /tmp/base.tgz
b1a6f71066e10d9799f3bd83a80ac1d11926967616758fd928b2fd1d2d49c71d  /tmp/cs.tgz
S
tar xzf /tmp/base.tgz -C $CS; tar xzf /tmp/cs.tgz -C $CS

cp "$(one rehlds/build engine_i486.so)" /out/
cp "$(one regamedll/build cs.so)" $CS/dlls/cs.so
cp regamedll/dist/{delta.lst,game.cfg,game_init.cfg} $CS/
cp "$(one metamod/build metamod_i386.so)" $CS/addons/metamod/
cp "$(one reapi/build reapi_amxx_i386.so)" $AX/modules/

cp -r yapb/cfg/addons/yapb/. $CS/addons/yapb/
cp "$(one yapb/build yapb.so)" $CS/addons/yapb/bin/
while read -r m; do
  curl -fsSL --retry 5 -o "$CS/addons/yapb/data/graph/$m.graph" "$GRAPHS/$m.graph"
done < config/maps.txt

# GunGame: компиляция плагинов ReGG
cp -r regg/cstrike/. $CS/
# regg-main.cfg ставится в очередь команд и иначе не успевает примениться на первой карте
sed -i 's/^\tReGG_Start(getMode());/\tserver_exec();\n&/' $AX/scripting/regg_controller.sma
grep -q server_exec $AX/scripting/regg_controller.sma
cp -r reapi/reapi/extra/amxmodx/scripting/include/. $AX/scripting/include/
cp reapi/reapi/version/reapi_version.inc $AX/scripting/include/
cd $AX/scripting; chmod +x amxxpc
build() { # build ИСХОДНИК ИМЯ: amxxpc возвращает 0 даже при ошибке, поэтому проверяем вывод
  local log; log=$(./amxxpc "$1" -iinclude -o../plugins/"$2".amxx 2>&1) || true
  echo "$log"
  if grep -qE 'error [0-9]+|Compilation aborted' <<<"$log" || ! grep -q '^Done' <<<"$log"; then
    echo "$2 не скомпилирован" >&2; exit 1
  fi
}
for p in core balancer controller informer leader map_cleaner notify warmup show_winner mapmanager; do
  build regg_$p.sma regg_$p
done
build /src/plugins/admin_content.sma admin_content
cd /src
printf '\nregg_mapmanager.amxx\n' >> $AX/configs/plugins-regg.ini
printf '\nreapi\n' >> $AX/configs/modules.ini
cp config/levels.ini $AX/configs/regg/regg-levels.ini
cp $AX/configs/plugins-regg.ini $AX/configs/regg/plugins.list   # в классике и DM плагины GunGame отключаются
cp config/maps.txt $CS/default_maps.txt
printf '\nexec mode.cfg\n' >> $CS/game.cfg                        # game.cfg выполняется перед каждой картой
cp config/server.cfg $CS/server.cfg
printf '%s\n' 'linux addons/amxmodx/dlls/amxmodx_mm_i386.so' 'linux addons/yapb/bin/yapb.so' > $CS/addons/metamod/plugins.ini
# Компилятор остаётся: админка собирает им загруженные .sma
find $AX/scripting -mindepth 1 -maxdepth 1 ! -name include ! -name 'amxxpc*' -exec rm -rf {} +
