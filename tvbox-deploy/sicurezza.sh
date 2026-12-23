#!/bin/sh
# TvBoxEight: protezione del mini PC sempre acceso.
#   sudo sh sicurezza.sh controlla   mostra lo stato, non cambia nulla
#   sudo sh sicurezza.sh applica     applica tutto; firewall e SSH tornano indietro da soli
#                                    dopo 5 minuti se non arriva "conferma"
#   sudo sh sicurezza.sh conferma    rende definitivo (da un NUOVO collegamento SSH riuscito)
#   sudo sh sicurezza.sh annulla     toglie firewall e regole SSH
set -eu
UTENTE=tv
SELF=/usr/local/sbin/tvbox-sicurezza
SSH_CONF=/etc/ssh/sshd_config.d/00-tvboxeight.conf
NFT_CONF=/etc/tvboxeight-firewall.nft
FW=tvboxeight-firewall.service
NOTTE=/usr/local/sbin/tvbox-notte

[ "$(id -u)" = 0 ] || { echo "Serve sudo." >&2; exit 1; }

controlla() {
  echo "== Porte in ascolto (127.0.0.1 e [::1] = solo interne)"; ss -tulnp
  echo "== Firewall"; nft list table inet tvboxeight 2>/dev/null || echo "NON attivo"
  echo "== SSH"; sshd -T | grep -E '^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin|allowusers) '
  echo "== Chiavi SSH ammesse"
  ssh-keygen -lf "$(getent passwd $UTENTE | cut -d: -f6)/.ssh/authorized_keys" || echo "nessuna"
  echo "== Aggiornamenti automatici"; apt-config dump | grep -E '^APT::Periodic::(Update|Unattended)' || echo "NON attivi"
  echo "== Ultimi accessi"; last -n 8 2>/dev/null || journalctl -u ssh -n 20 --no-pager
  echo "== Tentativi SSH falliti (7 giorni)"
  journalctl -u ssh --since -7d --no-pager | grep -cE 'Failed|Invalid user' || true
}

annulla() {
  rm -f "$SSH_CONF"
  systemctl reload ssh
  systemctl disable --now "$FW" 2>/dev/null || true
  echo "Firewall e regole SSH tolti."
}

conferma() {
  systemctl stop tvbox-ripristino.timer 2>/dev/null || { echo "Niente da confermare: ripristino già avvenuto o già confermato."; exit 1; }
  echo "Confermato: le protezioni restano attive."
}

applica() {
  CHIAVI=$(getent passwd $UTENTE | cut -d: -f6)/.ssh/authorized_keys
  ssh-keygen -lf "$CHIAVI" >/dev/null 2>&1 || { echo "Nessuna chiave SSH valida per $UTENTE: mi fermo, resteresti chiuso fuori." >&2; exit 1; }

  echo "== 1. pacchetti"
  apt-get update -q </dev/null
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q nftables unattended-upgrades </dev/null

  echo "== 2. aggiornamenti di sicurezza automatici"
  cat > /etc/apt/apt.conf.d/52tvboxeight <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT
  # Un aggiornamento protegge solo dopo il riavvio del programma: di notte, se la TV non suona.
  cat > "$NOTTE" <<'NIGHT'
#!/bin/sh
# Ogni notte: aggiornamenti di Debian e di TvBoxEight, poi riavvio solo se serve.
suona() { grep -qs RUNNING /proc/asound/card*/pcm*p/sub*/status; }
suona && exit 0
n=0; until getent hosts deb.debian.org >/dev/null; do n=$((n + 1)); [ $n -lt 30 ] || exit 0; sleep 2; done
systemctl start apt-daily.service
systemctl start apt-daily-upgrade.service
[ -x /usr/local/sbin/tvbox-aggiorna ] && ! suona && /usr/local/sbin/tvbox-aggiorna
suona && exit 0
[ -e /run/reboot-required ] && exec systemctl reboot
PID=$(pgrep -o -x chromium) || exit 0
case "$(readlink "/proc/$PID/exe")" in *"(deleted)") pkill -x cage ;; esac
exit 0
NIGHT
  chmod 755 "$NOTTE"
  cat > /etc/systemd/system/tvbox-notte.service <<UNIT
[Unit]
Description=TvBoxEight: aggiornamenti notturni
[Service]
Type=oneshot
ExecStart=$NOTTE
UNIT
  cat > /etc/systemd/system/tvbox-notte.timer <<'UNIT'
[Unit]
Description=TvBoxEight: controllo notturno
[Timer]
OnCalendar=*-*-* 04:30
WakeSystem=true
[Install]
WantedBy=timers.target
UNIT

  echo "== 3. firewall: dentro solo SSH, invio video e il nome tvbox.local, e solo dalla rete di casa"
  cat > "$NFT_CONF" <<'NFT'
table inet tvboxeight
delete table inet tvboxeight
table inet tvboxeight {
  set casa4 { type ipv4_addr; flags interval; elements = { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } }
  set casa6 { type ipv6_addr; flags interval; elements = { fe80::/10, fc00::/7 } }
  chain entrata {
    type filter hook input priority filter; policy drop;
    iif "lo" accept
    ct state established,related accept
    ct state invalid drop
    udp sport 67 udp dport 68 accept
    ip6 saddr fe80::/10 udp dport 546 accept
    icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-advert, mld-listener-query, packet-too-big, time-exceeded, parameter-problem } accept
    ip saddr @casa4 icmp type echo-request accept
    ip6 saddr @casa6 icmpv6 type echo-request accept
    ip saddr @casa4 tcp dport 22 accept
    ip6 saddr @casa6 tcp dport 22 accept
    ip saddr @casa4 tcp dport 7790 accept
    ip saddr @casa4 udp dport 5353 accept
    ip6 saddr @casa6 udp dport 5353 accept
  }
  chain inoltro { type filter hook forward priority filter; policy drop; }
}
NFT
  nft -c -f "$NFT_CONF"
  cat > "/etc/systemd/system/$FW" <<UNIT
[Unit]
Description=TvBoxEight: firewall
After=local-fs.target nftables.service
Before=network-pre.target
Wants=network-pre.target
DefaultDependencies=no
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f $NFT_CONF
ExecStop=/usr/sbin/nft delete table inet tvboxeight
[Install]
WantedBy=multi-user.target
UNIT

  echo "== 4. SSH: solo con chiave, solo utente $UTENTE, mai root"
  cat > "$SSH_CONF" <<SSH
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers $UTENTE
MaxAuthTries 3
X11Forwarding no
AllowAgentForwarding no
SSH
  sshd -t || { rm -f "$SSH_CONF"; echo "Configurazione SSH non valida: tolta." >&2; exit 1; }
  sshd -T | grep -qx 'passwordauthentication no' || { rm -f "$SSH_CONF"; echo "Le regole SSH non hanno effetto: tolte." >&2; exit 1; }

  # Rete di sicurezza PRIMA di attivare: senza conferma si torna indietro.
  [ "$(readlink -f "$0")" = "$SELF" ] || install -m 755 "$0" "$SELF"
  systemctl stop tvbox-ripristino.timer 2>/dev/null || true
  systemctl reset-failed tvbox-ripristino.service 2>/dev/null || true
  systemd-run --quiet --unit=tvbox-ripristino --on-active=300 "$SELF" annulla

  systemctl daemon-reload
  systemctl enable --now tvbox-notte.timer
  systemctl enable "$FW"
  systemctl restart "$FW"
  systemctl reload ssh
  echo "== Attivo. Entro 5 minuti apri un NUOVO collegamento SSH ed esegui: sudo tvbox-sicurezza conferma"
}

case "${1:-}" in
  controlla|applica|conferma|annulla) "$1" ;;
  *) echo "Uso: sudo sh $0 controlla|applica|conferma|annulla" >&2; exit 2 ;;
esac
