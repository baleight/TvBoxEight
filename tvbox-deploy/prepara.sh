#!/bin/sh
# TvBoxEight: prima installazione su un Debian 13 appena installato, senza desktop (serve root).
#   sudo sh tvbox-deploy/prepara.sh
# Mette i programmi necessari, l'avvio automatico sulla TV e poi chiama installa.sh.
# Su un mini PC già preparato si ferma: lì bastano installa.sh o gli aggiornamenti automatici.
set -eu
[ "$(id -u)" = 0 ] || { echo "Serve sudo." >&2; exit 1; }
QUI=$(cd "$(dirname "$0")" && pwd)
UTENTE=tv
[ -s "$QUI/../VERSION" ] || { echo "Usa il pacchetto TvBoxEight-minipc.tar.gz delle Release, non il codice sorgente." >&2; exit 1; }
id "$UTENTE" >/dev/null 2>&1 || { echo "Serve un utente di nome $UTENTE: sudo adduser $UTENTE" >&2; exit 1; }
CASA=$(getent passwd "$UTENTE" | cut -d: -f6)
B=$CASA/salotto-build
[ ! -e "$B/salotto.pem" ] || { echo "Questo mini PC è già preparato: usa installa.sh." >&2; exit 1; }

echo "== 1. programmi"
apt-get update -q </dev/null
DEBIAN_FRONTEND=noninteractive apt-get install -y -q cage wlr-randr chromium chromium-sandbox i965-va-driver vainfo \
  pipewire pipewire-pulse wireplumber mpv foot fonts-noto keyd ethtool avahi-daemon python3-requests openssl curl qrencode udisks2 ntfs-3g </dev/null
curl -fsSL https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o /usr/local/bin/yt-dlp
chmod 755 /usr/local/bin/yt-dlp
usermod -aG video,render,audio,input "$UTENTE"

echo "== 2. telecomando"
mkdir -p /etc/keyd
sed "s#/run/user/1000#/run/user/$(id -u $UTENTE)#" "$QUI/keyd-telecomando.conf" > /etc/keyd/telecomando.conf
systemctl enable keyd
systemctl restart keyd

echo "== 3. chiave dell'estensione (resta solo su questo mini PC)"
install -d -m 700 -o "$UTENTE" -g "$UTENTE" "$B"
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$B/salotto.pem" 2>/dev/null
# L'ID di un'estensione è l'inizio dello SHA-256 della chiave pubblica, scritto con le lettere a-p.
openssl pkey -in "$B/salotto.pem" -pubout -outform DER | sha256sum | cut -c1-32 | tr '0-9a-f' 'a-p' > "$B/id.txt"
chmod 600 "$B/salotto.pem"
chown "$UTENTE:$UTENTE" "$B/salotto.pem" "$B/id.txt"
mkdir -p /etc/chromium/policies/managed
[ -e /etc/chromium/policies/managed/h264ify.json ] || echo '{"ExtensionInstallForcelist": []}' > /etc/chromium/policies/managed/h264ify.json

echo "== 4. avvio automatico sulla TV"
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/tvboxeight.conf <<UNIT
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $UTENTE --noclear %I \$TERM
UNIT
if ! grep -qs kiosk.sh "$CASA/.bash_profile"; then
  cat >> "$CASA/.bash_profile" <<'PROFILE'
[ -f ~/.profile ] && . ~/.profile
if [ -z "$WAYLAND_DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec ~/kiosk.sh
fi
PROFILE
  chown "$UTENTE:$UTENTE" "$CASA/.bash_profile"
fi
install -m 755 -o "$UTENTE" -g "$UTENTE" "$QUI/kiosk.sh" "$CASA/kiosk.sh"
systemctl daemon-reload
systemctl restart getty@tty1

echo "== 5. TvBoxEight"
sh "$QUI/installa.sh"
echo "Fatto. Ora le protezioni: sudo sh $QUI/sicurezza.sh applica (serve prima una chiave SSH, vedi README)."
