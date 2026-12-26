# syntax=docker/dockerfile:1
# CS 1.6 + GunGame (ReGG) + боты YaPB. Все версии закреплены по коммитам / sha256.

# ---------- 1. Сборка движка, модов и ботов из исходников ----------
FROM ubuntu:24.04 AS builder
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git make cmake \
      gcc g++ gcc-multilib g++-multilib meson ninja-build libc6-dev-i386 \
 && rm -rf /var/lib/apt/lists/*
COPY fetch.sh /usr/local/bin/fetch
RUN chmod +x /usr/local/bin/fetch
WORKDIR /src

RUN fetch rehlds/ReHLDS 196300131858d1e087267fb2fb60cb935f8f8873 rehlds \
 && cmake -S rehlds -B rehlds/build && cmake --build rehlds/build -j"$(nproc)"
RUN fetch rehlds/ReGameDLL_CS 781a68ae1c6fb652cf4fbc894970b4fb4dde19f9 regamedll \
 && cmake -S regamedll -B regamedll/build && cmake --build regamedll/build -j"$(nproc)"
RUN fetch rehlds/Metamod-R 603a2574e937171aa5e737bd5e7b4a07f74e88ee metamod \
 && cmake -S metamod -B metamod/build && cmake --build metamod/build -j"$(nproc)"
RUN fetch rehlds/ReAPI 1c448d06e8c1cebaea061d6b81b94e85f6262649 reapi \
 && cmake -S reapi -B reapi/build && cmake --build reapi/build -j"$(nproc)"
RUN fetch yapb/yapb 9b9d4b655898744dcef1f3dfb87bcd4b4554b41e yapb \
 && cd yapb && git submodule update --init --depth 1 \
 && CC="gcc -m32" CXX="g++ -m32" meson setup build -Dwerror=false \
 && ninja -C build
RUN fetch d3m37r4/regg 4f9a3f443987cf3ef1d23ae0ac575684f5988d89 regg

COPY config/ /src/config/
COPY plugins/ /src/plugins/
COPY assemble.sh /src/
RUN bash /src/assemble.sh

# ---------- 2. Файлы выделенного сервера от Valve (SteamCMD, анонимно) ----------
FROM ubuntu:24.04 AS hlds
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl lib32gcc-s1 lib32stdc++6 \
 && rm -rf /var/lib/apt/lists/*
COPY install-hlds.sh /
RUN bash /install-hlds.sh

# ---------- 3. Итоговый образ ----------
FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates lib32gcc-s1 lib32stdc++6 lib32z1 python3-minimal libpython3-stdlib libarchive-tools tini \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m steam
COPY --from=hlds --chown=steam:steam /hlds /hlds
COPY --from=hlds --chown=steam:steam /steamcmd/linux32/steamclient.so /home/steam/.steam/sdk32/steamclient.so
COPY --from=builder --chown=steam:steam /out /hlds
COPY entrypoint.sh healthcheck.sh /
COPY admin/ /admin/
RUN chmod +x /entrypoint.sh /healthcheck.sh \
 && sed -i 's#^gamedll_linux.*#gamedll_linux "addons/metamod/metamod_i386.so"#' /hlds/cstrike/liblist.gam \
 && grep -q 'metamod_i386.so' /hlds/cstrike/liblist.gam \
 && mkdir -p /data && chown steam:steam /data
VOLUME /data
USER steam
WORKDIR /hlds
EXPOSE 27015/udp 27015/tcp 8080/tcp
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD ["/healthcheck.sh"]
ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
