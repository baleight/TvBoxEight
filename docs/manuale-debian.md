# TvBoxEight, manuale: mini-PC NEXCOM NDIS B326F come lettore YouTube (Debian + cage + Chromium)

> Per TvBoxEight bastano i capitoli da 1 a 5 e il 7: al resto pensa `prepara.sh` (vedi il [README](../README.md)). Gli altri capitoli spiegano come fare a mano e come risolvere i problemi.

**Hardware:** Intel Celeron J3160 (Braswell), HD Graphics 400, 8 GB RAM, TV 4K collegata via HDMI
**Obiettivo:** YouTube e navigazione web, 1080p a 60 fps fluidi, upscaling lasciato alla TV
**Sistema:** Debian stable (Debian 13 "trixie" al momento della scrittura), senza ambiente desktop

> **Perché questa configurazione**
> - L'HDMI di Braswell è 1.4b: a 4K arriva solo a **30 Hz**. Se la TV negozia il 4K, tutto è a 30 Hz e sembra scattoso. Per questo si forza **1920x1080@60**.
> - Il J3160 decodifica in hardware **H.264** (non VP9 né AV1, che YouTube usa di default). Si forza quindi H.264.
> - Il driver VA-API giusto per Braswell è **`i965-va-driver`**, NON `intel-media-va-driver` (quest'ultimo parte da Broadwell/Skylake e non supporta Braswell).

---

## Indice

1. [Cosa serve](#1-cosa-serve)
2. [Scaricare la ISO di Debian](#2-scaricare-la-iso-di-debian)
3. [Creare la chiavetta USB](#3-creare-la-chiavetta-usb)
4. [Avvio dalla chiavetta (BIOS)](#4-avvio-dalla-chiavetta-bios)
5. [Installazione di Debian](#5-installazione-di-debian)
6. [Primo avvio e pacchetti](#6-primo-avvio-e-pacchetti)
7. [Forzare 1080p a 60 Hz](#7-forzare-1080p-a-60-hz)
8. [Verificare l'accelerazione video](#8-verificare-laccelerazione-video)
9. [Configurare Chromium e l'estensione H.264](#9-configurare-chromium-e-lestensione-h264)
10. [Avvio automatico in modalità kiosk](#10-avvio-automatico-in-modalità-kiosk)
11. [mpv + yt-dlp per i video a 60 fps](#11-mpv--yt-dlp-per-i-video-a-60-fps)
12. [Verifica finale](#12-verifica-finale)
13. [Risoluzione problemi](#13-risoluzione-problemi)
14. [Alternative](#14-alternative)

---

## 1. Cosa serve

- Un altro PC per scaricare la ISO e preparare la chiavetta
- Chiavetta USB da almeno 2 GB (**verrà cancellata**)
- Tastiera USB (anche temporanea) e connessione di rete **via cavo Ethernet** (consigliata per l'installazione)
- Il mini-PC collegato alla TV

## 2. Scaricare la ISO di Debian

1. Apri la pagina ufficiale: <https://www.debian.org/CD/netinst/>
2. Scegli **"small installation images" → amd64** (CPU a 64 bit).
3. In alternativa, vai direttamente alla cartella:
   <https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/>
   Il file si chiama `debian-XX.Y.Z-amd64-netinst.iso` (il numero cambia a ogni aggiornamento).
4. **Verifica l'integrità** (consigliato). Nella stessa cartella scarica `SHA256SUMS`, poi:

   Linux / macOS:
   ```bash
   sha256sum debian-*-amd64-netinst.iso
   grep netinst SHA256SUMS
   ```
   Windows (PowerShell):
   ```powershell
   Get-FileHash .\debian-*-amd64-netinst.iso -Algorithm SHA256
   ```
   I due hash devono coincidere.

> L'immagine netinst è piccola (circa 700 MB) e scarica il resto durante l'installazione, quindi serve la rete attiva.

## 3. Creare la chiavetta USB

**Windows:** usa [Rufus](https://rufus.ie) → seleziona la ISO → schema di partizione **GPT**, sistema di destinazione **UEFI** (se il BIOS è solo legacy, scegli MBR/BIOS) → se chiede la modalità, scegli **"Scrivi in modalità Immagine ISO"** (DD).

**macOS / Windows / Linux:** [balenaEtcher](https://etcher.balena.io) → Flash from file → Select target → Flash.

**Linux da terminale:**
```bash
lsblk                                   # individua la chiavetta, es. /dev/sdX (ATTENZIONE a non sbagliare disco)
sudo dd if=debian-XX.Y.Z-amd64-netinst.iso of=/dev/sdX bs=4M status=progress conv=fsync
sync
```

## 4. Avvio dalla chiavetta (BIOS)

1. Inserisci la chiavetta nel mini-PC e accendilo premendo ripetutamente il tasto del menu di boot (di solito **F11**, **F7**, **F12** o **Esc**; per il setup del BIOS **Del** o **F2**: controlla il manuale NEXCOM se non funziona).
2. Seleziona la chiavetta USB (preferibilmente la voce **UEFI: ...**).
3. Se la chiavetta non compare: nel BIOS disattiva **Secure Boot** e verifica l'ordine di boot.

## 5. Installazione di Debian

Dal menu scegli **Install** (modalità testuale, la più leggera). Risposte consigliate:

| Passaggio | Scelta |
|---|---|
| Lingua / Paese / Tastiera | Italiano / Italia / Italiano |
| Nome host | es. `tvbox` |
| Dominio | lascia vuoto |
| Password di root | lasciala **vuota** (così l'utente normale avrà `sudo`) |
| Utente | crea il tuo utente (es. `tv`) e una password |
| Partizionamento | **Guidato – usa l'intero disco**, tutti i file in una partizione |
| Mirror | Italia → `deb.debian.org` |
| Popularity contest | a tua scelta |
| **Selezione software** | **DESELEZIONA tutto** (nessun "Debian desktop environment", nessun "GNOME"). Lascia selezionati solo **"SSH server"** (utile per amministrare da remoto) e **"Utilità di sistema standard"** |
| GRUB | Sì, installa sul disco principale |

Al termine rimuovi la chiavetta e riavvia.

> Se il programma di installazione segnala firmware mancante (di solito per Wi-Fi), prosegui senza: usa il cavo Ethernet. Le versioni recenti di Debian includono già il firmware non libero (`non-free-firmware`) nei repository di default.

## 6. Primo avvio e pacchetti

Accedi come utente normale (oppure da un altro PC via `ssh tv@IP_DEL_MINI_PC`).

### 6.1 Aggiornare il sistema

```bash
sudo apt update && sudo apt full-upgrade -y
```

> Se `sudo` non è installato (accade se hai impostato la password di root): `su -` poi `apt install sudo` e `usermod -aG sudo tv`, quindi esci e rientra.

### 6.2 Installare i pacchetti

```bash
sudo apt install -y \
  cage wlr-randr \
  chromium chromium-sandbox \
  i965-va-driver vainfo libva-drm2 \
  mesa-utils \
  pipewire pipewire-pulse wireplumber \
  mpv \
  fonts-noto fonts-noto-color-emoji \
  curl
```

Note sui pacchetti:
- `i965-va-driver` è il driver VA-API per Braswell.
- Se nei repository trovi anche `i965-va-driver-shaders` (non-free) non serve per la sola decodifica.
- **Non** installare `intel-media-va-driver` (inutile su Braswell) e `mesa-va-drivers` (serve per AMD/nouveau).

### 6.3 Permessi utente

```bash
sudo usermod -aG video,render,audio,input "$USER"
```
Esci e rientra (o riavvia) perché i gruppi abbiano effetto.

### 6.4 yt-dlp aggiornato

La versione dei repository Debian invecchia in fretta e YouTube la rompe spesso. Installa il binario ufficiale:

```bash
sudo curl -L https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o /usr/local/bin/yt-dlp
sudo chmod a+rx /usr/local/bin/yt-dlp
yt-dlp --version
```
Aggiornamento in futuro: `sudo yt-dlp -U`.

## 7. Forzare 1080p a 60 Hz

Il metodo più affidabile è un parametro del kernel, che vale fin dal boot e non dipende dal compositor (`cage` non supporta in modo affidabile `wlr-randr`).

1. Trova il nome dell'uscita HDMI:
   ```bash
   ls /sys/class/drm/
   ```
   Cerca una voce tipo `card0-HDMI-A-1` (il nome per il parametro è `HDMI-A-1`). Per verificare quale è collegata:
   ```bash
   cat /sys/class/drm/card0-HDMI-A-1/status    # deve dire "connected"
   ```
2. Modifica GRUB:
   ```bash
   sudo nano /etc/default/grub
   ```
   Cambia la riga così (adatta `HDMI-A-1` se serve):
   ```
   GRUB_CMDLINE_LINUX_DEFAULT="quiet video=HDMI-A-1:1920x1080@60"
   ```
3. Applica e riavvia:
   ```bash
   sudo update-grub
   sudo reboot
   ```
4. Dopo il riavvio controlla la modalità attiva (da console, con `cage` già in esecuzione o da `ssh` con la sessione attiva) e, soprattutto, nelle **impostazioni della TV** verifica che il segnale ricevuto sia 1920x1080 a 60 Hz.

> Se la TV ha un menu "HDMI UHD Color" / "Deep Colour" / "Enhanced format" per l'ingresso usato, **spegnilo** per questa porta: con Braswell non serve e a volte causa schermo nero o disturbi.

## 8. Verificare l'accelerazione video

Prima di configurare il browser, controlla che il driver VA-API funzioni:

```bash
export LIBVA_DRIVER_NAME=i965
vainfo
```
Output corretto: compare `i965_drv_video` e profili come `VAProfileH264Main`, `VAProfileH264High` con `VAEntrypointVLD`. Se vedi errori, controlla di essere nei gruppi `video` e `render` e che `i965-va-driver` sia installato.

Per rendere permanente la scelta del driver:
```bash
echo 'LIBVA_DRIVER_NAME=i965' | sudo tee -a /etc/environment
```

## 9. Configurare Chromium e l'estensione H.264

### 9.1 Primo avvio in finestra (per installare l'estensione)

Non essendoci un desktop, avvia `cage` direttamente da console (tty), senza `--kiosk`:

```bash
cage -- chromium --ozone-platform=wayland \
  --enable-features=AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL \
  --ignore-gpu-blocklist
```

Nel browser:
1. Apri il Chrome Web Store e cerca **enhanced-h264ify**, poi **Aggiungi a Chromium**.
2. Apri le opzioni dell'estensione e abilita: **Block VP9**, **Block AV1**, e lascia attivo H.264 (opzione tipo "Use only H.264"). Opzionale: disattiva "Block 60fps" se presente (**non** bloccare i 60 fps).
3. Chiudi Chromium (`Ctrl+Q`; in cage `Alt+F4` o `Ctrl+Q` a seconda del focus). Le impostazioni restano nel profilo.

> Se l'installazione dal Web Store non funziona nel Chromium di Debian, ripiega su mpv per i video (sezione 11) oppure su Firefox ESR con un'estensione equivalente per forzare H.264.

### 9.2 Flag di Chromium (aggiornati)

Dalla versione 131 di Chromium i flag `Vaapi...` sono stati rinominati in `Accelerated...`. I flag da usare oggi sono:

| Flag | Scopo |
|---|---|
| `--ozone-platform=wayland` | Esegue Chromium nativo su Wayland (cage) |
| `--enable-features=AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL` | Decodifica video hardware (VA-API) con zero-copy |
| `--ignore-gpu-blocklist` | Evita che la GPU venga messa in blacklist |
| `--kiosk` | Schermo intero senza interfaccia (solo nello script finale) |

Se la tua versione di Chromium è molto recente (143 o successive) la decodifica hardware su Wayland può essere già attiva di default; lasciare i flag non fa danni.

## 10. Avvio automatico in modalità kiosk

### 10.1 Script di avvio

Crea `~/kiosk.sh`:

```bash
nano ~/kiosk.sh
```
Contenuto:
```bash
#!/bin/bash
export LIBVA_DRIVER_NAME=i965
export XDG_RUNTIME_DIR="/run/user/$(id -u)"

exec cage -s -- chromium \
  --kiosk \
  --ozone-platform=wayland \
  --enable-features=AcceleratedVideoDecodeLinuxGL,AcceleratedVideoDecodeLinuxZeroCopyGL \
  --ignore-gpu-blocklist \
  --noerrdialogs \
  --disable-infobars \
  --autoplay-policy=no-user-gesture-required \
  https://www.youtube.com
```
Rendilo eseguibile:
```bash
chmod +x ~/kiosk.sh
```

> L'opzione `-s` di cage permette il cambio di console con `Ctrl+Alt+F2`, utile per tornare a un terminale in caso di problemi.

### 10.2 Login automatico sulla console

```bash
sudo systemctl edit getty@tty1
```
Inserisci (sostituendo `tv` con il tuo utente):
```ini
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin tv --noclear %I $TERM
```
Salva ed esci.

### 10.3 Avvio di cage al login

Aggiungi in fondo a `~/.bash_profile` (crealo se non esiste):

```bash
if [ -z "$WAYLAND_DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec ~/kiosk.sh
fi
```

Riavvia:
```bash
sudo reboot
```
Il mini-PC dovrebbe avviarsi direttamente su YouTube a schermo intero.

### 10.4 Uscire dal kiosk

- Collegati via SSH: `ssh tv@IP_DEL_MINI_PC`, poi `pkill chromium`.
- Oppure `Ctrl+Alt+F2` per passare a un'altra console (richiede `-s` in cage).

## 11. mpv + yt-dlp per i video a 60 fps

Per massima fluidità, riproduci i video direttamente con mpv (senza il peso della pagina web).

Crea la configurazione `~/.config/mpv/mpv.conf`:

```bash
mkdir -p ~/.config/mpv
nano ~/.config/mpv/mpv.conf
```
```ini
hwdec=vaapi
vo=gpu
gpu-context=wayland
profile=fast
video-sync=display-resample
ytdl-format=bv[vcodec^=avc1][height<=1080]+ba/b[height<=1080]
```

Prova da terminale (via SSH non si vedrà l'output grafico: eseguilo dentro una sessione cage):
```bash
mpv "https://www.youtube.com/watch?v=ID_VIDEO"
```

Controlla che si legga `Using hardware decoding (vaapi)` nell'output.

> Pratico: puoi aggiungere a Chromium un'estensione tipo "Open in mpv" oppure copiare l'URL e lanciare mpv da SSH con `WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 mpv URL` (adatta ID utente e nome socket).

## 12. Verifica finale

1. **Decoder in uso:** in Chromium apri `chrome://media-internals`, avvia un video: il `video_decoder` deve essere `VaapiVideoDecoder` (non `FFmpegVideoDecoder`).
2. **GPU:** `chrome://gpu` → "Video Decode: Hardware accelerated".
3. **Codec:** su YouTube, tasto destro sul video → **Statistiche per nerd**: Codecs deve riportare `avc1` (H.264); i **Dropped frames** devono restare vicini a 0.
4. **CPU:** in un altro terminale (SSH) esegui `top` o `htop` durante la riproduzione: con decodifica hardware la CPU deve restare bassa (indicativamente sotto il 40-50%).
5. **Frequenza di uscita:** controlla sulla TV che il segnale sia 1080p a 60 Hz.

## 13. Risoluzione problemi

| Sintomo | Causa probabile | Rimedio |
|---|---|---|
| Schermo nero all'avvio | Modalità video non accettata dalla TV | Cambia porta HDMI / disattiva "UHD Color" sulla TV; prova `video=HDMI-A-1:1920x1080@60e` oppure `1280x720@60` |
| Video scattosi, CPU al 100% | Decodifica software (VP9/AV1) | Controlla l'estensione H.264, `chrome://media-internals`, `vainfo` |
| `vainfo` dà errore | Driver sbagliato o permessi | `LIBVA_DRIVER_NAME=i965`, utente in `video`/`render`, `i965-va-driver` installato |
| Chromium non parte in cage | Mancano permessi/socket | Verifica `XDG_RUNTIME_DIR`, gruppi utente, login tramite tty (non `su`) |
| Nessun audio | PipeWire non attivo | `systemctl --user status pipewire pipewire-pulse wireplumber`, controlla l'uscita HDMI con `wpctl status` e `wpctl set-default ID` |
| Audio ma niente HDMI | Uscita audio sbagliata | `wpctl status` e imposta come predefinito lo sink HDMI |
| Frame persi a schermo intero | Compositor/scaling | Verifica `--enable-features=...ZeroCopyGL`; prova senza ZeroCopy |
| YouTube chiede accesso/cookie | Primo avvio | Accedi una volta in finestra (punto 9.1) prima di passare al kiosk |
| mpv non riproduce YouTube | yt-dlp obsoleto | `sudo yt-dlp -U` |
| Dopo un aggiornamento di Chromium smette la decodifica hardware | Flag cambiati | Controlla i flag aggiornati della versione installata (`chromium --version`) |

Log utili:
```bash
LIBVA_MESSAGING_LEVEL=2 vainfo
journalctl -b | grep -i -E "i915|drm"
```

## 14. Alternative

- **Solo mpv** per i video a 60 fps (la soluzione più fluida su questo hardware).
- **ChromeOS Flex** da chiavetta USB (decodifica hardware supportata ufficialmente, meno configurazione). Verifica la compatibilità con il tuo modello.
- **Dongle Google TV / Fire TV** da 30-40 €: decodifica VP9/AV1 in hardware e zero configurazione.
- **Windows 10**: tecnicamente funziona bene con Braswell ma è fuori supporto da ottobre 2025; sconsigliato per un dispositivo connesso alla rete.

---

*Nota:* i nomi dei pacchetti, dei flag e le versioni cambiano nel tempo. Se qualcosa non corrisponde, controlla `apt search`, `chromium --version` e la documentazione ufficiale di Debian (<https://www.debian.org/doc/>).
