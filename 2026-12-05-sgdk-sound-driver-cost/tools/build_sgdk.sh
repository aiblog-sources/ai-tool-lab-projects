#!/bin/sh
# Copies SGDK out of the official image twice under sgdk/ (gitignored) and rebuilds libmd.a:
#   sgdk/rebuilt  the image's own sources, rebuilt (control: must give the same numbers as the shipped libmd.a)
#   sgdk/nohalt   the same sources with HALT_Z80_ON_DMA set to 0 in inc/config.h (DMA no longer halts the Z80;
#                 the sound driver's own bus protection keeps the Z80 off the 68000 bus during DMA instead)
# usage: tools/build_sgdk.sh
set -e
cd "$(dirname "$0")/.."
IMG=ghcr.io/stephane-d/sgdk:latest
for v in rebuilt nohalt; do
  rm -rf sgdk/$v && mkdir -p sgdk/$v
  cid=$(docker create $IMG)
  docker cp "$cid:/sgdk/." sgdk/$v/
  docker rm "$cid" >/dev/null
done
python3 - <<'PY'
p = "sgdk/nohalt/inc/config.h"
s = open(p, newline="").read()          # SGDK sources are CRLF
assert "#define HALT_Z80_ON_DMA         1" in s
open(p, "w", newline="").write(s.replace("#define HALT_Z80_ON_DMA         1", "#define HALT_Z80_ON_DMA         0"))
PY
for v in rebuilt nohalt; do
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/sgdk/$v:/sgdk" -w /sgdk \
    --entrypoint make $IMG -f /sgdk/makelib.gen cleanrelease release >/dev/null
  ls -l sgdk/$v/lib/libmd.a
done
