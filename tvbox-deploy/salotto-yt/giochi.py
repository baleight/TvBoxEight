"""TvBoxEight: giochi di società con i telefoni degli amici. Per ora c'è "Impostore".

Tutti ricevono sul telefono la stessa parola, tranne uno: l'impostore. Secondo la modalità riceve
un aiuto (facile), una parola simile senza sapere di essere l'impostore (confusa) o niente (difficile).

Chi gioca non è abbinato alla TV: ha un gettone che vale solo per la partita e sta solo in memoria.
Si entra con il codice del QR mostrato sulla TV, quindi solo chi vede la TV.

Il QR del Wi-Fi compare solo se il Wi-Fi è stato salvato, una volta, con l'utente della TV:
    python3 ~/salotto-yt/giochi.py wifi "Nome della rete"     (chiede la password)
    python3 ~/salotto-yt/giochi.py wifi --togli
"""
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, "parole.json")
WIFI = os.path.expanduser("~/.config/tvboxeight/wifi.json")
MODES = ("facile", "confusa", "difficile")
MIN_PLAYERS, MAX_PLAYERS = 3, 12
AWAY_SECONDS = 30    # telefono che non si fa sentire: resta fuori dal prossimo round
IDLE_SECONDS = 600   # pannello della TV chiuso da tanto: la partita finisce
ACTIVE = "/tmp/tvboxeight-gioco"  # aggiornato finché si gioca: tvbox-energia non manda a riposo il mini PC
CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # senza 0/O e 1/I, che si confondono
TV = object()        # chi comanda dal pannello della TV


class Refused(Exception):
    """Richiesta non valida: il testo è mostrato sul telefono o sulla TV."""


def load_words(path=WORDS):
    """Terne (parola, aiuto, parola simile) di tutte le categorie."""
    with open(path, encoding="utf-8") as f:
        groups = json.load(f)
    return [tuple(t) for group in groups.values() for t in group]


# ---- Wi-Fi

def wifi_text(name, password):
    """Testo del QR che fa entrare un telefono nel Wi-Fi."""
    def esc(s):
        return re.sub(r'([\\;,:"])', r"\\\1", s)
    if not password:
        return f"WIFI:T:nopass;S:{esc(name)};;"
    return f"WIFI:T:WPA;S:{esc(name)};P:{esc(password)};;"


def read_wifi(path=WIFI):
    """(nome, password) del Wi-Fi salvato, o None."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        name, password = d["name"], d.get("password", "")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (name, password) if isinstance(name, str) and name and isinstance(password, str) else None


def save_wifi(name, password, path=WIFI):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"name": name, "password": password}, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---- Impostore

class Impostore:
    def __init__(self, words=None, clock=time.time, active=ACTIVE):
        self.words = words  # None: letto da parole.json alla prima partita
        self.clock = clock
        self.active, self.touched = active, 0
        self.lock = threading.Lock()
        self.used = set()   # parole già uscite, anche tra una partita e l'altra
        self.code = None    # None = nessuna partita aperta
        self.mode = MODES[0]
        self._reset()

    def _reset(self):
        self.code, self.players, self.phase, self.round = None, {}, "attesa", 0
        self.word = self.hint = self.similar = self.impostor = self.first = None
        self.played = None  # modalità del round: quella scelta può cambiare dopo "Svela"
        self.tv_seen = 0

    def _alive(self):
        """Da chiamare con il lucchetto preso: chiude la partita dimenticata aperta."""
        if self.code and self.clock() - self.tv_seen > IDLE_SECONDS:
            self._reset()
        return self.code is not None

    # ---- pannello della TV

    def open(self):
        """Apre la partita; se ce n'è già una la riprende, così i giocatori non devono rientrare."""
        with self.lock:
            if not self._alive():
                self._reset()
                self.code = "".join(secrets.choice(CODE_LETTERS) for _ in range(6))
            self.tv_seen = self.clock()
            return self.code

    def close(self):
        with self.lock:
            self._reset()
        return {"ok": True}

    def current_code(self):
        with self.lock:
            return self.code if self._alive() else None

    def tv_state(self):
        with self.lock:
            if not self._alive():
                return {"ok": True, "open": False}
            self.tv_seen = self.clock()
            return {"ok": True, "open": True, **self._common()}

    # ---- telefoni

    def join(self, data):
        code = str(data.get("code", "")).strip().upper()
        name = re.sub(r"[^\w .'-]", "", str(data.get("name", ""))).strip()[:16]
        with self.lock:
            if not self._alive():
                raise Refused('sulla TV apri il menu e premi "Giochi"')
            if not hmac.compare_digest(code.encode(), self.code.encode()):
                raise Refused("codice non valido: inquadra di nuovo il codice sulla TV")
            if not name:
                raise Refused("scrivi il tuo nome")
            if len(self.players) >= MAX_PLAYERS:
                raise Refused(f"la partita è al completo ({MAX_PLAYERS} giocatori)")
            taken = {p["name"].lower() for p in self.players.values()}
            base, n = name, 2
            while name.lower() in taken:
                name, n = f"{base} {n}", n + 1
            token = secrets.token_urlsafe(24)
            self.players[token] = {"name": name, "seen": self.clock(), "playing": False}
            return {"ok": True, "token": token, "name": name}

    def player_state(self, token):
        """Ciò che vede un giocatore. None se il gettone non vale (più)."""
        with self.lock:
            me = self.players.get(token) if self._alive() else None
            if me is None:
                return None
            me["seen"] = self.clock()
            self._touch()
            out = {"ok": True, "name": me["name"], "host": token == self._host(), **self._common()}
            if self.phase == "round":
                out["waiting"] = not me["playing"]
                if me["playing"]:
                    out["card"] = self._card(token)
            return out

    def action(self, who, data):
        """Comando dalla TV (who = TV) o da un giocatore. None se il gettone non vale (più)."""
        op, mode = data.get("op"), data.get("mode")
        with self.lock:
            if not self._alive() or (who is not TV and who not in self.players):
                return None
            if op == "esci" and who is not TV:
                del self.players[who]
                if self.phase == "round" and who == self.impostor:
                    self.phase = "svelato"  # senza impostore il round non ha senso
                return {"ok": True}
            if who is not TV and who != self._host():
                raise Refused("comanda chi è entrato per primo, o il telecomando della TV")
            if mode is not None or op == "modo":
                if mode not in MODES:
                    raise Refused("modalità sconosciuta")
                if self.phase == "round":
                    raise Refused("la modalità si cambia tra un round e l'altro")
                self.mode = mode
            if op == "avvia":
                self._start()
            elif op == "svela":
                if self.phase != "round":
                    raise Refused("non c'è un round in corso")
                self.phase = "svelato"
            elif op != "modo":
                raise Refused("comando sconosciuto")
            return {"ok": True}

    # ---- interno (con il lucchetto preso)

    def _touch(self):
        """Un telefono sta giocando: lo segnala, al massimo due volte al minuto."""
        if self.active and self.clock() - self.touched >= 30:
            self.touched = self.clock()
            try:
                with open(self.active, "a"):
                    pass
                os.utime(self.active)
            except OSError:
                pass  # resta solo il rischio che il mini PC vada a riposo

    def _away(self, p):
        return self.clock() - p["seen"] > AWAY_SECONDS

    def _host(self):
        """Capo partita: il primo entrato tra i presenti."""
        present = [t for t, p in self.players.items() if not self._away(p)]
        return (present or list(self.players) or [None])[0]

    def _start(self):
        if self.phase == "round":
            raise Refused("il round è già iniziato")
        present = [t for t, p in self.players.items() if not self._away(p)]
        if len(present) < MIN_PLAYERS:
            raise Refused(f"servono almeno {MIN_PLAYERS} giocatori")
        if self.words is None:
            try:
                self.words = load_words()
            except (OSError, ValueError, TypeError):
                raise Refused("l'elenco delle parole non si legge") from None
        fresh = [w for w in self.words if w[0] not in self.used]
        if not fresh:
            self.used.clear()
            fresh = list(self.words)
        if not fresh:
            raise Refused("l'elenco delle parole è vuoto")
        self.word, self.hint, self.similar = secrets.choice(fresh)
        self.used.add(self.word)
        self.impostor = secrets.choice(present)
        # In difficile l'impostore non sa nulla: non può essere lui a parlare per primo.
        self.played = self.mode
        speakers = [t for t in present if t != self.impostor] if self.played == "difficile" else present
        self.first = self.players[secrets.choice(speakers)]["name"]
        for t, p in self.players.items():
            p["playing"] = t in present
        self.phase, self.round = "round", self.round + 1

    def _card(self, token):
        if token != self.impostor:
            return {"word": self.word}
        if self.played == "confusa":
            return {"word": self.similar}  # uguale alle altre carte: non sa di essere l'impostore
        if self.played == "facile":
            return {"impostor": True, "hint": self.hint}
        return {"impostor": True}

    def _common(self):
        host = self._host()
        out = {"phase": self.phase, "round": self.round, "mode": self.mode, "min": MIN_PLAYERS,
               "players": [{"name": p["name"], "away": self._away(p), "host": t == host,
                            "playing": p["playing"]} for t, p in self.players.items()]}
        if self.phase != "attesa":
            out["first"] = self.first
        if self.phase == "svelato":
            name = self.players.get(self.impostor, {}).get("name")
            had = {"facile": self.hint, "confusa": self.similar}.get(self.played)
            out["reveal"] = {"impostor": name, "word": self.word, "mode": self.played, "had": had}
        return out


def main(args):
    if len(args) != 2 or args[0] != "wifi" or not args[1].strip():
        print(__doc__)
        return 2
    if args[1] == "--togli":
        try:
            os.remove(WIFI)
        except FileNotFoundError:
            pass
        print("Wi-Fi tolto: la TV non mostra più il suo codice QR.")
        return 0
    import getpass
    password = getpass.getpass("Password del Wi-Fi (vuota se la rete è aperta): ")
    save_wifi(args[1], password)
    print(f'Salvato in {WIFI}. Chi vede la TV con "Giochi" aperto può entrare nel Wi-Fi "{args[1]}".')
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
