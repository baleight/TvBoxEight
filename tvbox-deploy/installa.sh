#!/bin/sh
# TvBoxEight: installa sul mini PC la versione contenuta in questa cartella (serve root).
# Lo usa tvbox-aggiorna, anche per tornare alla versione precedente:
#   sudo sh installa.sh
set -eu
[ "$(id -u)" = 0 ] || { echo "Serve sudo." >&2; exit 1; }
QUI=$(cd "$(dirname "$0")/.." && pwd)
VER=$(cat "$QUI/VERSION")
UTENTE=tv
CASA=$(getent passwd "$UTENTE" | cut -d: -f6)
B=$CASA/salotto-build
STATO=/var/lib/tvboxeight
COPIA=/opt/tvboxeight/versioni/$VER
POLICY=/etc/chromium/policies/managed/h264ify.json

echo "== TvBoxEight $VER: controllo i file"
for f in "$QUI"/tvbox-deploy/*.sh; do bash -n "$f"; done
for f in "$QUI"/tvbox-deploy/salotto-yt/*.py "$QUI"/tvbox-deploy/tvbox-aggiorna "$QUI"/tvbox-deploy/tvbox-energia; do
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$f"
done
[ -s "$B/salotto.pem" ] && [ -s "$B/id.txt" ] || { echo "Manca la chiave dell'estensione in $B." >&2; exit 1; }
ID=$(cat "$B/id.txt")

mkdir -p "$STATO" /etc/tvboxeight /opt/tvboxeight/versioni
if [ "$QUI" != "$COPIA" ]; then
  rm -rf "$COPIA"; cp -r "$QUI" "$COPIA"
fi
chown -R root:root "$COPIA"; chmod -R go-w,a+rX "$COPIA"
# La chiave che autorizza gli aggiornamenti si imposta una volta sola, a mano: mai da un aggiornamento.
[ -e /etc/tvboxeight/firmatari ] || install -m 644 "$QUI/tvbox-deploy/firmatari" /etc/tvboxeight/firmatari

echo "== programmi"
install -d -o "$UTENTE" -g "$UTENTE" "$CASA/salotto-yt"
for f in "$QUI"/tvbox-deploy/salotto-yt/*; do
  if [ -f "$f" ]; then install -m 644 -o "$UTENTE" -g "$UTENTE" "$f" "$CASA/salotto-yt/"; fi
done
install -m 755 -o "$UTENTE" -g "$UTENTE" "$QUI/tvbox-deploy/kiosk.sh" "$CASA/kiosk.sh"
install -m 755 "$QUI/tvbox-deploy/tvbox-aggiorna" "$QUI/tvbox-deploy/tvbox-energia" /usr/local/sbin/
command -v ethtool >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q ethtool </dev/null
# Il QR di "Invia dal telefono" è un di più: se non si installa, l'aggiornamento va avanti lo stesso.
command -v qrencode >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q qrencode </dev/null ||
  echo "qrencode non installato: la TV non mostrerà il QR." >&2
# Chiavette USB nel pannello "File": le monta udisks2. Senza, si vede solo la memoria del mini PC.
command -v udisksctl >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q udisks2 ntfs-3g </dev/null ||
  echo "udisks2 non installato: le chiavette USB non si apriranno." >&2
sh "$QUI/tvbox-deploy/setup-sistema.sh"
cat > /etc/systemd/system/tvbox-energia.service <<'UNIT'
[Unit]
Description=TvBoxEight: riposo quando la TV non si usa
[Service]
ExecStart=/usr/local/sbin/tvbox-energia servizio
Restart=on-failure
RestartSec=30
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable tvbox-energia.service
systemctl restart tvbox-energia.service

policy() {
  python3 - "$1" "$ID;file:///opt/salotto-pkg/updates.xml" "$POLICY" <<'PY'
import json, os, sys
azione, voce, p = sys.argv[1:]
d = json.load(open(p)); lista = d.setdefault("ExtensionInstallForcelist", [])
lista[:] = [x for x in lista if x.split(";")[0] != voce.split(";")[0]] + ([voce] if azione == "metti" else [])
with open(p + ".tmp", "w") as f:
    json.dump(d, f, indent=2)
os.chmod(p + ".tmp", 0o644); os.replace(p + ".tmp", p)
PY
}
EXT_VER=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$QUI/salotto-ext/manifest.json")
installata() { ls -d "$CASA/.config/chromium/Default/Extensions/$ID/${EXT_VER}_"* >/dev/null 2>&1; }

echo "== estensione $EXT_VER"
if installata && diff -r "$QUI/salotto-ext" /opt/salotto >/dev/null 2>&1; then
  pkill -x cage || true  # l'accesso automatico fa ripartire tutto
else
  rm -rf "$B/salotto" "$B/salotto.crx"
  cp -r "$QUI/salotto-ext" "$B/salotto"; chown -R "$UTENTE:$UTENTE" "$B/salotto"
  runuser -u "$UTENTE" -- timeout 60 chromium --headless --ozone-platform=headless --no-sandbox \
    --user-data-dir=/tmp/pack-profile --pack-extension="$B/salotto" --pack-extension-key="$B/salotto.pem" \
    </dev/null >/dev/null 2>&1 || true
  [ -s "$B/salotto.crx" ] || { echo "Estensione non creata." >&2; exit 1; }
  mkdir -p /opt/salotto-pkg
  install -m 644 "$B/salotto.crx" /opt/salotto-pkg/salotto.crx
  cat > /opt/salotto-pkg/updates.xml <<XML
<?xml version="1.0" encoding="UTF-8"?>
<gupdate xmlns="http://www.google.com/update2/response" protocol="2.0">
  <app appid="$ID"><updatecheck codebase="file:///opt/salotto-pkg/salotto.crx" version="$EXT_VER" /></app>
</gupdate>
XML
  rm -rf /opt/salotto; cp -r "$QUI/salotto-ext" /opt/salotto; chmod -R a+rX /opt/salotto /opt/salotto-pkg
  # Chromium non cerca aggiornamenti in file://: si toglie e si rimette, riavviando il browser.
  policy togli; pkill -x cage || true; sleep 40
  policy metti; pkill -x cage || true
fi

echo "== verifica"
sleep 5  # il servizio di prima deve essersi chiuso
n=0
until installata && python3 - <<'PY'
import sys, urllib.request
try:
    r = urllib.request.Request("http://127.0.0.1:7788/status", headers={"X-Salotto": "1"})
    sys.exit(urllib.request.urlopen(r, timeout=3).status != 200)
except OSError:
    sys.exit(1)
PY
do
  n=$((n + 1)); [ "$n" -lt 30 ] || { echo "Dopo l'installazione non risponde." >&2; exit 1; }
  sleep 4
done
echo "$VER" > "$STATO/versione"
echo "TvBoxEight $VER installato."
