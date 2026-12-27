#!/usr/bin/python3
"""Salotto-YT: riproduce i video di YouTube in mpv (decodifica hardware, niente pubblicità).

Servizio sempre acceso dentro la sessione cage, in ascolto solo su 127.0.0.1:
  GET /prefetch?v=ID     prepara in anticipo (estrazione + primi MB in RAM)
  GET /play?v=ID&t=SEC   avvia in mpv (usa la preparazione se c'è)
  GET /stop              chiude il video
  GET /status            stato in JSON
  GET /s/ID/N            proxy a blocchi verso googlevideo (lo usa mpv)

Il proxy esiste perché YouTube rallenta a ~30 KB/s le richieste senza intervallo di byte:
qui ogni flusso viene scaricato a blocchi con l'intestazione Range, come fa yt-dlp.
"""
import hashlib
import heapq
import itertools
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, "/usr/local/bin/yt-dlp")  # yt-dlp è uno zipapp: importabile come libreria
import requests  # noqa: E402
import yt_dlp  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import invio  # noqa: E402
import media  # noqa: E402

PORT = 7788
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/run/user/1000")
MPV_SOCK = os.path.join(RUNTIME, "salotto-mpv.sock")
HERE = os.path.dirname(os.path.abspath(__file__))

FORMAT = ("bestvideo[vcodec^=avc1][height<=1080]+bestaudio[acodec=opus]/"
          "bestvideo[vcodec^=avc1][height<=1080]+bestaudio/best[vcodec^=avc1]/best")
TTL = 4 * 3600            # gli indirizzi di googlevideo valgono ~6 ore
MAX_ENTRIES = 40          # video preparati tenuti in memoria
HEAD = [4 << 20, 1 << 20]  # byte iniziali tenuti in RAM: video, audio
CHUNK = 4 << 20           # dimensione dei blocchi chiesti a googlevideo
WORKERS = 2

VALID_ID = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def valid(vid):
    return isinstance(vid, str) and len(vid) == 11 and set(vid) <= VALID_ID


# ---------------------------------------------------------------- preparazione
class Entry:
    def __init__(self, vid):
        self.vid = vid
        self.state = "queued"   # queued | working | ready | error
        self.done = threading.Event()
        self.created = time.time()
        self.used = time.time()
        self.title = ""
        self.streams = []       # [{url, size, headers}]
        self.head = {}          # indice flusso -> bytes iniziali
        self.error = ""
        self.took = 0.0
        self.segments = []      # SponsorBlock [[inizio, fine], ...]
        self.urgent = False     # chiesto da /play: niente pre-download, si parte subito


entries = {}
lock = threading.Lock()
jobs = []                       # heap (priorità, ordine, id)
jobs_cv = threading.Condition(lock)
order = itertools.count()


def get_entry(vid, priority):
    """Ritorna la voce del video, mettendola in coda se serve. priority 0 = da avviare ora."""
    with lock:
        e = entries.get(vid)
        if e and (e.state == "error" or time.time() - e.created > TTL):
            e = None
        if e is None:
            e = entries[vid] = Entry(vid)
            heapq.heappush(jobs, (priority, next(order), vid))
            jobs_cv.notify()
            trim()
        elif e.state == "queued" and priority == 0:
            heapq.heappush(jobs, (0, next(order), vid))  # passa davanti
            jobs_cv.notify()
        if priority == 0:
            e.urgent = True
        e.used = time.time()
        return e


def trim():
    if len(entries) <= MAX_ENTRIES:
        return
    old = sorted((e for e in entries.values() if e.state in ("ready", "error")), key=lambda e: e.used)
    for e in old[: len(entries) - MAX_ENTRIES]:
        del entries[e.vid]


def new_ydl():
    return yt_dlp.YoutubeDL({
        "quiet": True, "no_warnings": True, "noprogress": True,
        "format": FORMAT,
        "cachedir": "/dev/shm/yt-dlp-cache",
        "noplaylist": True,
        "extractor_args": {"youtube": {"skip": ["hls", "translated_subs"]}},
    })


def worker(n):
    ydl = new_ydl()
    http = requests.Session()
    while True:
        with lock:
            while True:
                while not jobs:
                    jobs_cv.wait()
                _, _, vid = heapq.heappop(jobs)
                e = entries.get(vid)
                if e and e.state == "queued":
                    e.state = "working"
                    break
        t0 = time.time()
        try:
            info = ydl.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
            fmts = info.get("requested_formats") or [info]
            streams = []
            for f in fmts:
                size = f.get("filesize") or 0
                streams.append({"url": f["url"], "size": int(size), "headers": dict(f.get("http_headers") or {})})
            e.title = info.get("title") or ""
            e.streams = streams
            # Primi MB in RAM: mpv partirà da qui senza aspettare la rete.
            # Se il video è già stato cliccato si salta: il proxy li scarica comunque.
            for i, s in enumerate(streams):
                want = HEAD[min(i, len(HEAD) - 1)] if not e.urgent else 64 << 10
                if s["size"]:
                    want = min(want, s["size"])
                for attempt in range(3):
                    try:
                        r = http.get(s["url"], headers={**s["headers"], "Range": f"bytes=0-{want - 1}"}, timeout=20)
                        r.raise_for_status()
                        e.head[i] = r.content
                        if not s["size"]:
                            cr = r.headers.get("Content-Range", "")
                            s["size"] = int(cr.rsplit("/", 1)[1]) if "/" in cr and not cr.endswith("*") else 0
                        break
                    except requests.RequestException as ex:
                        log(f"[w{n}] {vid} inizio flusso {i}, tentativo {attempt + 1}: {ex}")
                        http = requests.Session()
                if not s["size"]:
                    raise RuntimeError("dimensione del flusso sconosciuta")
            e.segments = sponsor_segments(vid)
            e.state = "ready"
        except Exception as ex:  # yt-dlp può fallire in molti modi: lo si segnala al chiamante
            e.error = str(ex).splitlines()[0][:300]
            e.state = "error"
        e.took = time.time() - t0
        log(f"[w{n}] {vid} {e.state} in {e.took:.1f}s {e.error}")
        e.done.set()


# ---------------------------------------------------------------- mpv
class Mpv:
    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()

    def ensure(self):
        if self.proc and self.proc.poll() is None:
            return
        if self.proc is None and self.sock_alive():
            return  # mpv rimasto da un avvio precedente del servizio: lo riuso
        try:
            os.unlink(MPV_SOCK)
        except FileNotFoundError:
            pass
        self.proc = subprocess.Popen([
            "mpv", "--idle=yes", "--force-window=no", "--fs", "--no-terminal",
            f"--input-ipc-server={MPV_SOCK}", f"--include={HERE}/mpv.conf",
            f"--input-conf={HERE}/input.conf",
        ], stdin=subprocess.DEVNULL)
        for _ in range(50):
            if os.path.exists(MPV_SOCK):
                return
            time.sleep(0.1)

    @staticmethod
    def sock_alive():
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(1)
        try:
            s.connect(MPV_SOCK)
            return True
        except OSError:
            return False
        finally:
            s.close()

    def cmd(self, *args):
        with self.lock:
            self.ensure()
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(3)
            try:
                s.connect(MPV_SOCK)
                s.sendall((json.dumps({"command": list(args)}) + "\n").encode())
                buf = b""
                while True:
                    for line in buf.splitlines():
                        m = json.loads(line)
                        if "error" in m:
                            return m
                    chunk = s.recv(4096)
                    if not chunk:
                        return None
                    buf += chunk
            finally:
                s.close()


mpv = Mpv()
phone = invio.Invio(mpv, log, PORT)  # link video mandati dal telefono
files = media.Media(mpv, log)  # film e musica da USB e dalla memoria interna


# ---------------------------------------------------------------- SponsorBlock
def sponsor_segments(vid):
    """Segmenti da saltare. Al server va solo il prefisso dell'hash dell'ID (non sa quale video)."""
    prefix = hashlib.sha256(vid.encode()).hexdigest()[:4]
    try:
        r = requests.get(f"https://sponsor.ajay.app/api/skipSegments/{prefix}", timeout=5, params={
            "categories": json.dumps(["sponsor", "selfpromo", "interaction"]), "actionType": "skip"})
        if r.status_code != 200:
            return []
        for item in r.json():
            if item.get("videoID") == vid:
                return [s["segment"] for s in item.get("segments", []) if s.get("actionType", "skip") == "skip"]
    except (requests.RequestException, ValueError, KeyError):
        pass
    return []


def sponsor_watch(vid, segments):
    time.sleep(1.5)
    while True:
        path = (mpv.cmd("get_property", "path") or {}).get("data") or ""
        if f"/s/{vid}/" not in path:
            return  # video chiuso o cambiato
        pos = (mpv.cmd("get_property", "time-pos") or {}).get("data")
        if isinstance(pos, (int, float)):
            for a, b in segments:
                if a <= pos < b - 0.4:
                    mpv.cmd("set_property", "time-pos", b)
                    mpv.cmd("show-text", "Sponsor saltato", 2000)
                    break
        time.sleep(0.5)


def play(vid, start, sponsor=True):
    e = get_entry(vid, 0)
    if not e.done.wait(60):
        return {"ok": False, "error": "timeout"}
    if e.state != "ready":
        return {"ok": False, "error": e.error}
    base = f"http://127.0.0.1:{PORT}/s/{vid}"
    opts = [f"start={start}"] if start else []
    if len(e.streams) > 1:
        opts.append(f"audio-files-append={base}/1")
    mpv.cmd("set_property", "force-media-title", e.title)
    mpv.cmd("loadfile", f"{base}/0", "replace", -1, ",".join(opts))
    if sponsor and e.segments:
        threading.Thread(target=sponsor_watch, args=(vid, e.segments), daemon=True).start()
    return {"ok": True, "title": e.title, "prepared_in": round(e.took, 1)}


# ---------------------------------------------------------------- HTTP
local = threading.local()


def fix_audio():
    """Rimette a posto l'audio verso la TV: toglie il muto (resta salvato anche dopo un
    riavvio), rialza un volume troppo basso e, se l'uscita HDMI è sparita (TV spenta e
    riaccesa), riavvia PipeWire."""
    def wp(*a):
        r = subprocess.run(["wpctl", *a], capture_output=True, text=True, timeout=10)
        return r.returncode, r.stdout.strip()
    sink = "@DEFAULT_AUDIO_SINK@"
    restarted = False
    code, info = wp("inspect", sink)
    if code != 0 or "hdmi" not in info.lower():
        subprocess.run(["systemctl", "--user", "restart", "wireplumber", "pipewire", "pipewire-pulse"], timeout=30)
        restarted = True
        time.sleep(4)
    wp("set-mute", sink, "0")
    code, out = wp("get-volume", sink)
    try:
        vol = float(out.split()[1])
    except (IndexError, ValueError):
        return {"ok": False, "error": out or "nessuna uscita audio", "restarted": restarted}
    if vol < 0.3:
        vol = 0.9
        wp("set-volume", sink, "0.9")
    mpv.cmd("set_property", "mute", False)
    return {"ok": True, "volume": round(vol * 100), "restarted": restarted}


terminal_proc = None


def system_op(op):
    """Comandi di sistema dal menu Salotto: terminale, riavvio del browser, riavvio, spegnimento."""
    global terminal_proc
    if op == "terminal":
        if terminal_proc and terminal_proc.poll() is None:
            return {"ok": True, "already": True}
        # cage mostra la nuova finestra a tutto schermo sopra il browser; chiusa, torna il browser.
        terminal_proc = subprocess.Popen(
            ["foot", "--config", os.path.join(HERE, "foot.ini"),
             "bash", "--rcfile", os.path.join(HERE, "terminale.bashrc"), "-i"],
            stdin=subprocess.DEVNULL, cwd=os.path.expanduser("~"))
        time.sleep(0.8)
        if terminal_proc.poll() is not None:
            return {"ok": False, "error": "il terminale non parte"}
        return {"ok": True}
    cmds = {
        "kiosk": ["pkill", "-x", "cage"],  # l'accesso automatico lo fa ripartire
        "reboot": ["sudo", "-n", "/usr/bin/systemctl", "reboot"],
        "poweroff": ["sudo", "-n", "/usr/bin/systemctl", "poweroff"],
        "suspend": ["sudo", "-n", "/usr/bin/systemctl", "suspend"],
    }
    if op not in cmds:
        return {"ok": False, "error": "comando sconosciuto"}
    if op == "suspend" and not os.path.exists("/etc/tvboxeight/sospensione"):
        return {"ok": False, "error": "riposo non ancora attivato sul mini PC"}
    if op != "kiosk":
        check = subprocess.run(["sudo", "-n", "-l", *cmds[op][2:]], capture_output=True, timeout=10)
        if check.returncode != 0:
            return {"ok": False, "error": "permesso mancante (setup-sistema.sh)"}
    # Dopo la risposta, così il menu fa in tempo a riceverla.
    threading.Timer(1.0, lambda: subprocess.Popen(cmds[op], stdin=subprocess.DEVNULL)).start()
    return {"ok": True}


SPEED_URL = "https://speed.cloudflare.com"


def speed_test(seconds=7):
    """Velocità di internet misurata dal mini PC verso i server di prova di Cloudflare:
    latenza (ms), download e upload (Mbit/s). Dura circa 15 secondi."""
    s = requests.Session()
    out = {"ok": True}
    pings = []
    for _ in range(4):
        t0 = time.time()
        s.get(SPEED_URL + "/__down?bytes=0", timeout=5)
        pings.append(time.time() - t0)
    out["ping"] = round(min(pings[1:]) * 1000)  # la prima include l'apertura della connessione

    # Il server rifiuta richieste oltre ~50 MB: su linee veloci se ne fanno più d'una.
    t0, n = time.time(), 0
    while time.time() - t0 < seconds:
        r = s.get(SPEED_URL + "/__down?bytes=50000000", stream=True, timeout=10)
        r.raise_for_status()
        for chunk in r.iter_content(256 * 1024):
            n += len(chunk)
            if time.time() - t0 >= seconds:
                break
        r.close()
    dt = time.time() - t0
    out["down"] = round(n * 8 / dt / 1e6, 1)

    try:
        block = os.urandom(64 * 1024)
        sent = {"n": 0, "t0": 0.0, "dt": 0.0}

        def body():
            sent["t0"] = time.time()
            while time.time() - sent["t0"] < seconds and sent["n"] < 400e6:
                sent["n"] += len(block)
                yield block
            sent["dt"] = time.time() - sent["t0"]

        requests.post(SPEED_URL + "/__up", data=body(), timeout=seconds + 20)
        out["up"] = round(sent["n"] * 8 / sent["dt"] / 1e6, 1)
    except Exception as e:  # noqa: BLE001
        log("speedtest upload:", e)
        out["up"] = None
    return out


def session():
    if not hasattr(local, "s"):
        local.s = requests.Session()
    return local.s


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Host diverso da quello locale = un sito che si finge 127.0.0.1 (DNS rebinding).
        if self.headers.get("Host") != f"127.0.0.1:{PORT}":
            return self.reply({"ok": False, "error": "vietato"}, 403)
        u = urlparse(self.path)
        # Comandi solo dall'estensione: una pagina web qualsiasi non può mandare questa
        # intestazione. Fanno eccezione i flussi /s/ e le playlist /m/, che chiede mpv.
        if not u.path.startswith(("/s/", "/m/")) and self.headers.get("X-Salotto") != "1":
            return self.reply({"ok": False, "error": "vietato"}, 403)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        vid = q.get("v", "")
        if u.path == "/prefetch":
            if not valid(vid):
                return self.reply({"ok": False, "error": "id"}, 400)
            e = get_entry(vid, 1)
            return self.reply({"ok": True, "state": e.state})
        if u.path == "/play":
            if not valid(vid):
                return self.reply({"ok": False, "error": "id"}, 400)
            try:
                start = max(0, int(float(q.get("t", "0") or 0)))
            except ValueError:
                start = 0
            return self.reply(play(vid, start, q.get("sb", "1") != "0"))
        if u.path == "/audio":
            try:
                return self.reply(fix_audio())
            except Exception as e:  # noqa: BLE001
                return self.reply({"ok": False, "error": str(e)})
        if u.path == "/system":
            try:
                return self.reply(system_op(q.get("op", "")))
            except Exception as e:  # noqa: BLE001
                return self.reply({"ok": False, "error": str(e)})
        if u.path == "/speedtest":
            try:
                return self.reply(speed_test())
            except Exception as e:  # noqa: BLE001
                return self.reply({"ok": False, "error": str(e)})
        if u.path == "/stop":
            mpv.cmd("stop")
            return self.reply({"ok": True})
        if u.path == "/status":
            with lock:
                st = {v: {"state": e.state, "took": round(e.took, 1)} for v, e in entries.items()}
            return self.reply({"ok": True, "entries": st, "queue": len(jobs)})
        pairing = {"/pair": phone.open_window, "/pair-status": phone.window_status,
                   "/pair-close": phone.close_window, "/unpair": phone.unpair_all}.get(u.path)
        if pairing:
            return self.reply(pairing())
        if u.path == "/media":  # pannello "File": chiavette USB e memoria del mini PC
            try:
                if q.get("op") == "apri":
                    return self.reply(files.play(q.get("path", ""), float(q.get("t") or 0)))
                return self.reply(files.listing(q.get("path"), q.get("dev")))
            except (media.Refused, ValueError) as e:
                return self.reply({"ok": False, "error": str(e) if isinstance(e, media.Refused) else "richiesta non valida"})
            except OSError as e:
                log("media:", e)
                return self.reply({"ok": False, "error": "il lettore della TV non risponde"})
        if u.path == "/gioco":
            try:
                return self.reply(phone.game_tv(q.get("op", ""), q.get("mode"), q.get("game"), q.get("time")))
            except invio.Refused as e:
                return self.reply({"ok": False, "error": str(e)})
        if u.path.startswith("/m/"):
            body = phone.playlists.get(u.path[3:].removesuffix(".m3u8"))
            if body is None:
                return self.reply({"ok": False}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if u.path.startswith("/s/"):
            return self.stream(u.path)
        self.reply({"ok": False}, 404)

    def stream(self, path):
        try:
            _, _, vid, idx = path.split("/")
            e = entries[vid]
            s = e.streams[int(idx)]
        except (ValueError, KeyError, IndexError):
            return self.reply({"ok": False}, 404)
        size = s["size"]
        head = e.head.get(int(idx), b"")
        rng = self.headers.get("Range", "")
        start, end = 0, size - 1
        if rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            start = int(a or 0)
            if b:
                end = min(int(b), size - 1)
        if start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        pos = start
        try:
            if pos < len(head):
                part = head[pos: end + 1]
                self.wfile.write(part)
                pos += len(part)
            failures = 0
            while pos <= end:
                stop = min(pos + CHUNK - 1, end)
                try:
                    with session().get(s["url"], headers={**s["headers"], "Range": f"bytes={pos}-{stop}"},
                                       stream=True, timeout=20) as r:
                        r.raise_for_status()
                        for data in r.iter_content(64 << 10):
                            self.wfile.write(data)
                            pos += len(data)
                    failures = 0
                except requests.RequestException as ex:
                    # Rete o googlevideo hanno interrotto il blocco: riprendi da dove eri arrivato.
                    failures += 1
                    log("stream", vid, idx, f"riprendo da {pos} ({failures}):", ex)
                    local.s = requests.Session()
                    if failures >= 4:
                        self.close_connection = True
                        return
                    time.sleep(0.3 * failures)
        except (BrokenPipeError, ConnectionResetError):
            pass  # mpv ha chiuso la connessione (salto nel video o stop)


def main():
    for n in range(WORKERS):
        threading.Thread(target=worker, args=(n,), daemon=True).start()
    threading.Thread(target=mpv.ensure, daemon=True).start()
    try:
        invio.serve(phone)
    except OSError as ex:  # il resto del servizio deve funzionare comunque
        log("ricezione dal telefono non attiva:", ex)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    log("salotto-yt pronto su", PORT)
    srv.serve_forever()


if __name__ == "__main__":
    main()
