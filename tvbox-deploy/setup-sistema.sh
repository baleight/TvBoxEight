#!/bin/sh
# Eseguito come root da installa.sh: quello che serve ai pulsanti
# "Sistema" e "Cast" del menu Salotto.
set -eu
# Terminale per cage (Wayland)
command -v foot >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y foot </dev/null

# L'utente tv può spegnere, riavviare e sospendere senza password (solo questi comandi)
NEW=/etc/sudoers.d/salotto-power.tmp
echo "tv ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/systemctl suspend" > "$NEW"
visudo -cf "$NEW"
chmod 0440 "$NEW"
mv "$NEW" /etc/sudoers.d/salotto-power

# Web Video Caster: la pagina cast2tv.app deve poter parlare col telefono sulla rete di casa
# (Chromium lo vieta ai siti pubblici non https). Permesso dato solo a quel sito.
python3 -c '
import json
p = "/etc/chromium/policies/managed/h264ify.json"
d = json.load(open(p))
sites = ["http://www.cast2tv.app", "http://cast2tv.app", "https://cast2tv.app", "https://www.cast2tv.app"]
d["LocalNetworkAccessAllowedForUrls"] = sites
d["InsecurePrivateNetworkRequestsAllowedForUrls"] = sites
json.dump(d, open(p, "w"), indent=2)
'
echo "setup-sistema: fatto"
