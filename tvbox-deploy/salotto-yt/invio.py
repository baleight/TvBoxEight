"""TvBoxEight: riceve link video dal telefono e li apre in mpv.

Ascolta sulla rete di casa (porta 7790). Accetta comandi solo da telefoni abbinati.
Ci si abbina senza codici, ma solo mentre sulla TV è aperto "Invia dal telefono": vale per un
telefono e al massimo 3 minuti. Il QR sulla TV porta alla pagina web, che apre l'app o la fa scaricare. L'app trova la TV provando la porta 7790 sul Wi-Fi (GET /chi).

Sulla stessa porta giocano gli amici (/gioco, vedi giochi.py): non sono abbinati, hanno un gettone
che vale solo per la partita e non dà accesso al resto.
"""
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

import giochi
import telecomando

PORT = 7790
STORE = os.path.expanduser("~/.config/tvboxeight/telefoni.json")
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "invio.html")
GAME_PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gioco.html")
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"
HEADERS = {"user-agent": "User-Agent", "referer": "Referer", "origin": "Origin", "cookie": "Cookie"}
WINDOW_SECONDS, MAX_PHONES, MAX_HEIGHT = 180, 10, 1080
COMMANDS = {
    "pausa": ("cycle", "pause"), "stop": ("stop",),
    "indietro": ("seek", -10), "avanti": ("seek", 10),
    "indietro1m": ("seek", -60), "avanti1m": ("seek", 60),
}


Refused = giochi.Refused  # richiesta non valida: il testo è mostrato sul telefono


def home_address(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_private or a.is_link_local


def my_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # non spedisce nulla: serve a sapere quale indirizzo si usa
        return s.getsockname()[0]
    except OSError:
        return "tvbox.local"
    finally:
        s.close()


def my_mac():
    """Indirizzo della scheda di rete via cavo in uso: serve al telefono per il risveglio."""
    try:
        with open("/proc/net/route") as f:
            name = next(r[0] for r in (x.split() for x in f) if r[1] == "00000000")
        if os.path.exists(f"/sys/class/net/{name}/wireless"):
            return ""
        with open(f"/sys/class/net/{name}/address") as f:
            return f.read().strip()
    except (OSError, StopIteration, IndexError):
        return ""


def qr_rows(text):
    """Quadratini del QR, una riga per stringa ("#" = scuro). [] se qrencode non c'è: ci si abbina lo stesso."""
    try:
        out = subprocess.run(["qrencode", "-t", "ASCII", "-m", "0", "-o", "-", text],
                             capture_output=True, text=True, check=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [line[::2] for line in out.splitlines()]  # ogni quadratino è largo due caratteri


def check_url(url):
    if not isinstance(url, str) or len(url) > 8000 or re.search(r"[\x00-\x20\x7f]", url):
        raise Refused("link non valido")
    try:
        u = urlparse(url)
        host = u.hostname or ""
        _ = u.port
    except ValueError:
        raise Refused("link non valido") from None
    if u.scheme.lower() not in ("http", "https") or not host:
        raise Refused("si possono aprire solo link http o https")
    local = host.lower().rstrip(".") == "localhost" or host.lower().endswith(".localhost")
    try:
        a = ipaddress.ip_address(host)
        a = getattr(a, "ipv4_mapped", None) or a
        local = local or a.is_loopback or a.is_unspecified
    except ValueError:
        # Forme numeriche abbreviate di 127.0.0.1 (127.1, 2130706433, 0x7f.1)
        local = local or bool(re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*", host.lower()))
    if local:
        raise Refused("indirizzo interno non ammesso")
    return url


def clean_headers(raw):
    out = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        name = HEADERS.get(str(k).lower())
        if name and isinstance(v, str) and 0 < len(v) <= 4000 and not re.search(r"[\x00-\x1f\x7f]", v):
            out[name] = v
    out.setdefault("User-Agent", UA)
    return out


def playlist_urls(text):
    """Indirizzi contenuti in una playlist HLS: righe senza # e attributi URI."""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            yield from re.findall(r'URI="([^"]*)"', line)
        elif line:
            yield line


def best_bitrate(text):
    """Banda della versione migliore che il mini PC regge (H.264, fino a 1080p)."""
    found = []
    for attrs in re.findall(r"^#EXT-X-STREAM-INF:(.*)$", text, re.M):
        bw = re.search(r"(?:^|,)BANDWIDTH=(\d+)", attrs)
        if not bw:
            continue
        size = re.search(r"RESOLUTION=\d+x(\d+)", attrs)
        codecs = re.search(r'CODECS="([^"]*)"', attrs)
        fits = not size or int(size.group(1)) <= MAX_HEIGHT
        h264 = not codecs or "avc" in codecs.group(1) or not re.search(r"hvc|hev|vp0?9|av01|dvh", codecs.group(1))
        found.append((fits, h264, int(bw.group(1))))
    if not found:
        return None
    good = [f for f in found if f[0] and f[1]] or [f for f in found if f[0]]
    return max(f[2] for f in good) if good else min(f[2] for f in found)


class Invio:
    def __init__(self, mpv, log, local_port, store=STORE):
        self.mpv, self.log, self.local_port, self.store = mpv, log, local_port, store
        self.lock = threading.Lock()
        self.open_until, self.last_paired = 0, None
        self.playlists = {}
        self.remote = telecomando.Telecomando()
        self.current = ("", "")  # (codice, indirizzo) dell'ultimo video mandato da un telefono
        self.game = giochi.Sala()
        self.game_qr = {}  # ciò che la TV mostra per far entrare i giocatori
        try:
            with open(store, encoding="utf-8") as f:
                self.phones = json.load(f)
        except (OSError, ValueError):
            self.phones = {}

    # ---- abbinamento
    def save(self):
        os.makedirs(os.path.dirname(self.store), mode=0o700, exist_ok=True)
        tmp = self.store + ".tmp"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(self.phones, f, ensure_ascii=False)
        os.replace(tmp, self.store)

    def open_window(self):
        with self.lock:
            self.open_until, self.last_paired = time.time() + WINDOW_SECONDS, None
            address = f"{my_address()}:{PORT}"
            return {"ok": True, "address": address, "phones": len(self.phones),
                    "qr": qr_rows(f"http://{address}/#app")}

    def window_status(self):
        with self.lock:
            return {"ok": True, "active": time.time() < self.open_until,
                    "paired": self.last_paired, "phones": len(self.phones)}

    def close_window(self):
        with self.lock:
            self.open_until = 0
        return {"ok": True}

    def who(self, query):
        """Risposta a chi cerca la TV. Al telefono già abbinato prova di essere quella giusta
        (HMAC del suo numero casuale), così il telefono non dà il suo segreto a un'altra macchina."""
        nonce, phone = query.get("n", ""), query.get("id", "")
        out = {"app": "TvBoxEight"}
        with self.lock:
            out["ready"] = time.time() < self.open_until
            if re.fullmatch(r"[0-9a-f]{32}", nonce):
                for key in self.phones:
                    if hmac.compare_digest(self.digest(key)[:16].encode(), phone.encode()):
                        out["proof"] = hmac.new(key.encode(), nonce.encode(), hashlib.sha256).hexdigest()
                        out["mac"] = my_mac()
        return out

    def unpair_all(self):
        with self.lock:
            self.phones = {}
            self.save()
        return {"ok": True}

    def pair(self, data):
        with self.lock:
            if time.time() >= self.open_until:
                raise Refused('sulla TV apri il menu e premi "Invia dal telefono"')
            self.open_until = 0  # vale per un solo telefono
            token = secrets.token_urlsafe(32)
            name = re.sub(r"[^\w .()-]", "", str(data.get("name", "")))[:40] or "Telefono"
            while len(self.phones) >= MAX_PHONES:
                del self.phones[min(self.phones, key=lambda k: self.phones[k]["when"])]
            self.phones[self.digest(token)] = {"name": name, "when": int(time.time())}
            self.save()
            self.last_paired = name
        self.log("invio: abbinato", name)
        return {"ok": True, "token": token}

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def known(self, header):
        kind, _, token = (header or "").partition(" ")
        with self.lock:
            return kind == "Bearer" and self.digest(token.strip()) in self.phones

    # ---- giochi
    def game_tv(self, op, mode=None, game=None, time=None):
        """Comandi del pannello "Giochi" sulla TV."""
        if op == "apri":
            self.mpv.cmd("stop")  # un video coprirebbe il pannello
            code = self.game.open()
            address = f"{my_address()}:{PORT}"
            extra = {"code": code, "address": address, "qr": qr_rows(f"http://{address}/gioco#c={code}")}
            wifi = giochi.read_wifi()
            if wifi:
                extra.update(wifi=wifi[0], wifi_qr=qr_rows(giochi.wifi_text(*wifi)))
            with self.lock:
                self.game_qr = extra
        elif op == "chiudi":
            return self.game.close()
        elif op != "stato":
            data = {"op": op, "mode": mode or None, "game": game, "time": time}
            if self.game.action(giochi.TV, data) is None:
                raise Refused("la partita è chiusa: riapri il gioco dal menu")
        state = self.game.tv_state()
        with self.lock:
            return {**state, **self.game_qr} if state["open"] else state

    def game_code(self, _data):
        """Per l'app di un telefono abbinato: entra nella partita senza inquadrare il QR."""
        code = self.game.current_code()
        if not code:
            raise Refused('sulla TV apri il menu e scegli un gioco')
        return {"ok": True, "code": code}

    # ---- riproduzione
    def play_link(self, data):
        url = check_url(data.get("url"))
        headers = clean_headers(data.get("headers"))
        bitrate = None
        if ".m3u8" in url.lower():
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=10) as r:
                    bitrate = best_bitrate(r.read(1 << 20).decode("utf-8", "replace"))
            except (OSError, ValueError) as ex:
                self.log("invio: elenco qualità non letto:", type(ex).__name__)  # prova comunque mpv
        return self.start(url, str(data.get("title") or ""), headers, bitrate)

    def play_file(self, data):
        """Playlist .m3u8 arrivata come file: utile solo se contiene link completi."""
        text = data.get("playlist")
        if not isinstance(text, str) or not text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
            raise Refused("il file non è una playlist video")
        for u in playlist_urls(text):
            if u.startswith("data:"):
                continue
            if not urlparse(u).scheme:
                raise Refused("il file non contiene link completi: apri il video dal sito")
            check_url(u)
        key = secrets.token_urlsafe(16)
        with self.lock:
            self.playlists = {key: text.lstrip("\ufeff \r\n").encode()}  # basta l'ultima
        r = self.start(f"http://127.0.0.1:{self.local_port}/m/{key}.m3u8", str(data.get("title") or ""),
                       clean_headers(data.get("headers")), best_bitrate(text))
        return {**r, "preview": f"/m/{key}.m3u8"}  # il telefono la rilegge da qui per l'anteprima

    def start(self, url, title, headers, bitrate):
        def opt(name, value):  # %n% = lunghezza in byte: virgole e simboli non rompono le opzioni
            return f"{name}=%{len(value.encode())}%{value}"
        opts = [opt("user-agent", headers["User-Agent"])]
        if "Referer" in headers:
            opts.append(opt("referrer", headers["Referer"]))
        for k in ("Origin", "Cookie"):
            if k in headers:
                opts.append(opt("http-header-fields-append", f"{k}: {headers[k]}"))
        if bitrate:
            opts.append(f"hls-bitrate={bitrate}")
        title = re.sub(r"[\x00-\x1f\x7f]", " ", title).strip()[:200] or urlparse(url).hostname
        self.mpv.cmd("set_property", "force-media-title", title)
        r = self.mpv.cmd("loadfile", url, "replace", -1, ",".join(opts))
        if not r or r.get("error") != "success":
            return {"ok": False, "error": "il lettore non ha accettato il link"}
        self.mpv.cmd("set_property", "pause", False)
        code = secrets.token_hex(8)
        with self.lock:
            self.current = (code, url)
        t0 = time.time()
        while time.time() - t0 < 25:
            time.sleep(0.5)
            if isinstance(self.get("time-pos"), (int, float)):
                return {"ok": True, "title": title, "id": code}
            if time.time() - t0 > 2 and self.get("idle-active"):
                return {"ok": False, "error": "il video non si apre (link scaduto, protetto o non diretto)"}
        return {"ok": True, "title": title, "id": code, "loading": True}

    def get(self, prop):
        return (self.mpv.cmd("get_property", prop) or {}).get("data")

    def command(self, data):
        op = data.get("op")
        if op == "vai":
            pos = data.get("pos")
            if isinstance(pos, bool) or not isinstance(pos, (int, float)) or not math.isfinite(pos) or pos < 0:
                raise Refused("posizione non valida")
            r = self.mpv.cmd("seek", pos, "absolute")
            if not r or r.get("error") != "success":
                raise Refused("in questo video non si può cambiare punto")
            return {"ok": True}
        if op not in COMMANDS:
            raise Refused("comando sconosciuto")
        self.mpv.cmd(*COMMANDS[op])
        return {"ok": True}

    def remote_control(self, data):
        """Tasti, cursore e volume dal telecomando dell'app."""
        try:
            self.remote.run(data)
        except ValueError:
            raise Refused("comando sconosciuto") from None
        except (OSError, subprocess.SubprocessError) as ex:
            self.log("telecomando:", ex)
            raise Refused("il telecomando non è attivo sul mini PC") from None
        return {"ok": True}

    def prepare_remote(self):
        try:
            self.remote.open()
        except OSError as ex:
            self.log("telecomando non attivo:", ex)

    def status(self):
        idle = self.get("idle-active")
        if idle is not False:
            return {"ok": True, "playing": False}
        with self.lock:
            code, url = self.current
        # id vuoto: sulla TV c'è altro (per esempio YouTube), il telefono non mostra l'anteprima
        return {"ok": True, "playing": True, "id": code if self.get("path") == url else "",
                "title": self.get("media-title"), "paused": self.get("pause"),
                "pos": self.get("time-pos"), "duration": self.get("duration")}


def make_handler(inv):
    names = {"tvbox.local", socket.gethostname().lower(), socket.gethostname().lower() + ".local"}
    posts = {"/riproduci": inv.play_link, "/file": inv.play_file, "/comando": inv.command,
             "/telecomando": inv.remote_control, "/gioco/codice": inv.game_code}
    game_posts = ("/gioco/entra", "/gioco/azione")  # per i giocatori, che non sono abbinati

    def bearer(header):
        kind, _, token = (header or "").partition(" ")
        return token.strip() if kind == "Bearer" else ""

    class Handler(BaseHTTPRequestHandler):
        timeout = 15
        protocol_version = "HTTP/1.1"  # il telecomando manda tutto sulla stessa connessione
        disable_nagle_algorithm = True
        server_version, sys_version = "TvBoxEight", ""

        def log_message(self, *a):
            pass

        def send(self, code, body, kind="application/json"):
            if isinstance(body, dict):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if code != 200:  # il corpo della richiesta può non essere stato letto
                self.send_header("Connection", "close")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if home_address(self.client_address[0]) and (host in names or home_address(host)):
                return True
            self.send(403, {"ok": False, "error": "vietato"})
            return False

        def do_GET(self):
            if not self.allowed():
                return
            if self.path == "/":
                with open(PAGE, "rb") as f:
                    return self.send(200, f.read(), "text/html")
            if self.path.partition("?")[0] == "/gioco":
                with open(GAME_PAGE, "rb") as f:
                    return self.send(200, f.read(), "text/html")
            if self.path == "/gioco/stato":
                state = inv.game.player_state(bearer(self.headers.get("Authorization")))
                return self.send(*((200, state) if state else (401, {"ok": False, "error": "non sei in partita"})))
            if self.path.partition("?")[0] == "/chi":
                return self.send(200, inv.who(dict(parse_qsl(urlparse(self.path).query))))
            if self.path.startswith("/m/"):  # playlist per l'anteprima: il nome è casuale e segreto
                body = inv.playlists.get(self.path[3:].removesuffix(".m3u8"))
                if body is not None:
                    return self.send(200, body, "application/vnd.apple.mpegurl")
            if self.path == "/stato":
                if not inv.known(self.headers.get("Authorization")):
                    return self.send(401, {"ok": False, "error": "telefono non abbinato"})
                return self.send(200, inv.status())
            self.send(404, {"ok": False, "error": "non trovato"})

        def do_POST(self):
            if not self.allowed():
                return
            # Intestazione che un sito qualsiasi non può mandare senza permesso.
            if self.headers.get("X-TvBox") != "1":
                return self.send(403, {"ok": False, "error": "vietato"})
            if self.path != "/abbina" and self.path not in game_posts:
                if self.path not in posts:
                    return self.send(404, {"ok": False, "error": "non trovato"})
                if not inv.known(self.headers.get("Authorization")):
                    return self.send(401, {"ok": False, "error": "telefono non abbinato"})
            # /gioco/azione porta anche i disegni di Scarabocchio: qualche decina di kB
            limit = 2 << 20 if self.path == "/file" else 128 << 10 if self.path == "/gioco/azione" else 32 << 10
            try:
                size = int(self.headers.get("Content-Length") or -1)
                if not 0 <= size <= limit:
                    return self.send(413, {"ok": False, "error": "richiesta troppo grande"})
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                return self.send(400, {"ok": False, "error": "richiesta non valida"})
            try:
                if self.path == "/gioco/entra":
                    return self.send(200, inv.game.join(data))
                if self.path == "/gioco/azione":
                    r = inv.game.action(bearer(self.headers.get("Authorization")), data)
                    return self.send(*((200, r) if r else (401, {"ok": False, "error": "non sei in partita"})))
                self.send(200, inv.pair(data) if self.path == "/abbina" else posts[self.path](data))
            except Refused as ex:
                self.send(200, {"ok": False, "error": str(ex)})
            except OSError as ex:
                inv.log("invio:", ex)
                self.send(200, {"ok": False, "error": "il lettore della TV non risponde"})

    return Handler


def serve(inv, address="0.0.0.0", port=PORT):
    srv = ThreadingHTTPServer((address, port), make_handler(inv))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=inv.prepare_remote, daemon=True).start()
    return srv
