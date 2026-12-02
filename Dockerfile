# syntax=docker/dockerfile:1
#
# TAKVPS web app — self-contained, deployable image.
#
# Multi-stage:
#   1. `builder` — a Python image that installs flet-cli and runs
#      `flet build web`, producing a static Pyodide/WASM bundle in
#      /app/build/web. Flutter SDK is downloaded by flet at build time,
#      hence git/curl/xz-utils.
#   2. `runtime` — nginx:alpine serving the static bundle. Result is a
#      ~30 MB image you can `docker run -d -p 8080:80 ghcr.io/<owner>/takvps-web`
#      on any VPS — no nginx config, Flutter install, or Python runtime
#      needed on the host.
#
# The image is built + pushed to GHCR by .github/workflows/web-build.yml.
# It is also buildable locally:  `docker build -t takvps-web .`
#
# NOTE: this is the Flet *web* build. The app's SSH features (asyncssh)
# cannot open raw TCP sockets from inside a browser/WASM context, so SSH
# connections will fail at runtime in the web app. The web build is best
# suited to read-only / config / bundle-management use; for SSH use the
# Android APK or the Windows build.

FROM python:3.11-slim AS builder

# git/curl/xz-utils/ca-certificates: flet-cli fetches + unpacks the Flutter
# SDK tarball at build time. rsync not needed in the builder.
RUN apt-get update && apt-get install -y --no-install-recommends \
        git curl xz-utils ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir flet flet-cli

WORKDIR /app

# Copy only the source the build needs (.dockerignore trims the rest).
COPY pyproject.toml requirements.txt ./
COPY main.py ./
COPY core/ ./core/
COPY ui/ ./ui/
COPY services/ ./services/
COPY storage/ ./storage/
COPY assets/ ./assets/

# flet downloads the Flutter SDK to /root/flutter/<version> at build time —
# it's a git repo. Git's safe-directory check (CVE-2022-24765) refuses to
# operate on it (the extracted tree's ownership looks dubious to git), which
# makes Flutter's internal git calls fail with exit code 128. Allow it
# globally before the build so those calls succeed. (The builder runs as root
# in an ephemeral container, so trusting all repos here is safe.)
RUN git config --global --add safe.directory '*'

# `--yes` accepts the Flutter SDK download. The static bundle lands in
# /app/build/web (index.html + flutter.js + assets + Pyodide wheels).
RUN flet build web --yes

# ---- runtime stage -----------------------------------------------------------
FROM nginx:alpine

# SPA-aware nginx config: serves the static bundle, falls back to
# index.html for client-side routing, gzips the large JS/WASM assets,
# and long-caches fingerprinted asset files.
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf

COPY --from=builder /app/build/web /usr/share/nginx/html

EXPOSE 80

# nginx:alpine's default CMD (`nginx -g 'daemon off;'`) is correct.
