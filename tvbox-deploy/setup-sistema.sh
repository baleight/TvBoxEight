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

# Telecomando del telefono: l'utente tv può creare una tastiera e un mouse virtuali
echo uinput > /etc/modules-load.d/tvboxeight.conf
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", OWNER="tv", MODE="0600", OPTIONS+="static_node=uinput"' > /etc/udev/rules.d/70-tvboxeight.rules
udevadm control --reload || true
if modprobe uinput; then
  chown tv /dev/uinput && chmod 600 /dev/uinput
else
  echo "uinput non disponibile: il telecomando del telefono non funzionerà." >&2
fi

# Chiavette USB: l'utente tv può montarle (in sola lettura lo chiede media.py) anche se il
# servizio non risulta "seduto davanti allo schermo", come capita dopo un riavvio del browser.
mkdir -p /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/50-tvboxeight.rules <<'RULES'
polkit.addRule(function(action, subject) {
    var ok = ["org.freedesktop.udisks2.filesystem-mount", "org.freedesktop.udisks2.filesystem-mount-other-seat",
              "org.freedesktop.udisks2.filesystem-unmount-others", "org.freedesktop.udisks2.eject-media"];
    if (subject.user == "tv" && ok.indexOf(action.id) >= 0) return polkit.Result.YES;
});
RULES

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
