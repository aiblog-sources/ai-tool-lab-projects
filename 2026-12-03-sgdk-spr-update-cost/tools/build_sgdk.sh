#!/bin/sh
# Copies SGDK out of the official image and rebuilds libmd.a twice, under sgdk/ (gitignored):
#   sgdk/rebuilt  the image's own sources, rebuilt (control: must behave exactly like the shipped libmd.a)
#   sgdk/fixed    the same sources with the (u16) casts of SGDK v2.10/v2.11 put back in updateVisibility()
# usage: tools/build_sgdk.sh
set -e
cd "$(dirname "$0")/.."
IMG=ghcr.io/stephane-d/sgdk:latest
for v in rebuilt fixed; do
  rm -rf sgdk/$v && mkdir -p sgdk/$v
  cid=$(docker create $IMG)
  docker cp "$cid:/sgdk/." sgdk/$v/
  docker rm "$cid" >/dev/null
done
patch -d sgdk/fixed -p1 < tools/visibility-casts.patch
for v in rebuilt fixed; do
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/sgdk/$v:/sgdk" -w /sgdk \
    --entrypoint make $IMG -f /sgdk/makelib.gen cleanrelease release >/dev/null
  ls -l sgdk/$v/lib/libmd.a
done
