#!/bin/bash
export LIBVA_DRIVER_NAME=i965
export XDG_RUNTIME_DIR="/run/user/$(id -u)"

exec cage -s -- bash -c '
# Imposta 1080p e scala 1.5 appena lo schermo è pronto e ripristinali se la TV si riaccende
( for i in $(seq 1 30); do
    wlr-randr --output HDMI-A-1 --mode 1920x1080@60 --scale 1.5 2>/dev/null
    wlr-randr | grep -q "Scale: 1.5" && break; sleep 1
  done
  while sleep 10; do
    wlr-randr | grep -q "Scale: 1.5" || wlr-randr --output HDMI-A-1 --mode 1920x1080@60 --scale 1.5
  done ) &
# Lettore TV: servizio salotto-yt (yt-dlp + mpv), riavviato se si ferma
( while true; do python3 ~/salotto-yt/salotto-yt.py >> /tmp/salotto-yt.log 2>&1; sleep 2; done ) &
# Porta di controllo del browser (solo per le prove): spenta, si accende creando ~/.tvbox-debug
DEBUG=
[ -e ~/.tvbox-debug ] && DEBUG="--remote-debugging-port=9222 --remote-debugging-address=127.0.0.1"
exec chromium $DEBUG \
  --enable-logging --v=0 \
  --kiosk \
  --disk-cache-dir=/dev/shm/chromium-cache \
  --disk-cache-size=268435456 \
  --disable-sync \
  --disable-smooth-scrolling \
  --disable-breakpad \
  --disable-features=Translate,MediaRouter,OptimizationHints,InterestFeedContentSuggestions \
  --enable-zero-copy \
  --renderer-process-limit=3 \
  --ozone-platform=wayland \
  --enable-features=AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL,CanvasOopRasterization \
  --ignore-gpu-blocklist \
  --noerrdialogs \
  --disable-infobars \
  --autoplay-policy=no-user-gesture-required \
  https://www.youtube.com'
