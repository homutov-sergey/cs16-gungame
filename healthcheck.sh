#!/bin/bash
# Админка должна быть доступна, даже когда игра перезапускается
if [ -n "${ADMIN_PASSWORD:-}" ]; then
  exec python3 -c 'import urllib.request as u; u.build_opener(u.ProxyHandler({})).open("http://127.0.0.1:8080/", timeout=3)'
fi
# Запрос A2S_INFO: живой сервер отвечает пакетом, начинающимся с FF FF FF FF
exec 3<>"/dev/udp/127.0.0.1/${PORT:-27015}" || exit 1
printf '\xff\xff\xff\xffTSource Engine Query\0' >&3
r=$(timeout 3 dd bs=1400 count=1 <&3 2>/dev/null | od -An -tx1 -N4 | tr -d ' \n')
[ "$r" = ffffffff ]
