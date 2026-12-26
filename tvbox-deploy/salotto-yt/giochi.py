"""TvBoxEight: giochi di società con i telefoni degli amici.

Impostore: tutti ricevono sul telefono la stessa parola, tranne uno. Secondo la modalità l'impostore
riceve un aiuto (facile), una parola simile senza sapere di essere l'impostore (confusa) o niente (difficile).

Crono Mania: la TV mostra un evento e ognuno indovina l'anno entro il tempo, scegliendo tra quattro
anni (facile) o scrivendolo (difficile). Dieci domande, poi la classifica.

I giochi si fanno nella stessa sala: stesso codice, stessi giocatori.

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
EVENTS = os.path.join(HERE, "eventi.json")
WIFI = os.path.expanduser("~/.config/tvboxeight/wifi.json")
MAX_PLAYERS = 12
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


def load_events(path=EVENTS):
    """Coppie (evento, anno) di tutte le categorie."""
    with open(path, encoding="utf-8") as f:
        groups = json.load(f)
    return [(str(text), int(year)) for group in groups.values() for text, year in group]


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


# ---- Sala: codice, giocatori e gioco scelto

class Sala:
    BUSY = ("round", "domanda", "risposta")  # si sta giocando: gioco, modalità e tempo non si cambiano

    def __init__(self, words=None, clock=time.time, active=ACTIVE, events=None):
        self.clock = clock
        self.active, self.touched = active, 0
        self.lock = threading.Lock()
        self.games = {"impostore": Impostore(self, words), "crono": Crono(self, events)}
        self.game = "impostore"
        self.code = None    # None = nessuna partita aperta
        self._reset()

    @property
    def g(self):
        return self.games[self.game]

    def _reset(self):
        self.code, self.players, self.phase, self.tv_seen = None, {}, "attesa", 0
        for g in self.games.values():
            g.reset()

    def _alive(self):
        """Da chiamare con il lucchetto preso: chiude la partita dimenticata aperta, fa scorrere il tempo."""
        if self.code and self.clock() - self.tv_seen > IDLE_SECONDS:
            self._reset()
        if self.code:
            self.g.tick()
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
            self.g.tick()  # la TV accesa tiene viva la partita: il tempo va rivisto dopo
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
            self.players[token] = {"name": name, "seen": self.clock(), "playing": False, "score": 0}
            return {"ok": True, "token": token, "name": name}

    def player_state(self, token):
        """Ciò che vede un giocatore. None se il gettone non vale (più)."""
        with self.lock:
            me = self.players.get(token) if self._alive() else None
            if me is None:
                return None
            me["seen"] = self.clock()
            self._touch()
            return {"ok": True, "name": me["name"], "host": token == self._host(),
                    **self._common(), **self.g.private(token, me)}

    def action(self, who, data):
        """Comando dalla TV (who = TV) o da un giocatore. None se il gettone non vale (più)."""
        op, mode = data.get("op"), data.get("mode")
        with self.lock:
            if not self._alive() or (who is not TV and who not in self.players):
                return None
            if op == "esci" and who is not TV:
                del self.players[who]
                self.g.left(who)
                return {"ok": True}
            if op == "rispondi" and who is not TV:
                self.g.answer(who, data.get("value"))
                return {"ok": True}
            if who is not TV and who != self._host():
                raise Refused("comanda chi è entrato per primo, o il telecomando della TV")
            busy = self.phase in self.BUSY
            if op == "gioco":
                if data.get("game") not in self.games:
                    raise Refused("gioco sconosciuto")
                if busy:
                    raise Refused("il gioco si cambia tra un round e l'altro")
                self.game, self.phase = data["game"], "attesa"
            elif op == "lobby":
                self.phase = "attesa"  # anche a metà: interrompe la partita
            if mode is not None or op == "modo":
                if mode not in self.g.MODES:
                    raise Refused("modalità sconosciuta")
                if busy:
                    raise Refused("la modalità si cambia tra un round e l'altro")
                self.g.mode = mode
            if op == "tempo":
                if str(data.get("time")) not in ("10", "20", "30"):
                    raise Refused("tempo non valido")
                if busy:
                    raise Refused("il tempo si cambia tra una partita e l'altra")
                self.games["crono"].seconds = int(data["time"])
            elif op == "avvia":
                if busy:
                    raise Refused("il round è già iniziato")
                present = self._present()
                if len(present) < self.g.MIN:
                    raise Refused(f"servono almeno {self.g.MIN} giocatori")
                self.g.start(present)
            elif op not in ("modo", "gioco", "lobby") and not self.g.command(op):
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

    def _present(self):
        return [t for t, p in self.players.items() if not self._away(p)]

    def _host(self):
        """Capo partita: il primo entrato tra i presenti."""
        return (self._present() or list(self.players) or [None])[0]

    def _common(self):
        host, g = self._host(), self.g
        return {"game": self.game, "phase": self.phase, "round": g.round, "mode": g.mode, "min": g.MIN,
                "players": [{"name": p["name"], "away": self._away(p), "host": t == host,
                             "playing": p["playing"], "score": p["score"]} for t, p in self.players.items()],
                **g.public()}


# ---- Impostore

class Impostore:
    MODES = ("facile", "confusa", "difficile")
    MIN = 3

    def __init__(self, sala, words=None):
        self.sala = sala
        self.words = words  # None: letto da parole.json alla prima partita
        self.used = set()   # parole già uscite, anche tra una partita e l'altra
        self.mode = self.MODES[0]
        self.reset()

    def reset(self):
        self.round = 0
        self.word = self.hint = self.similar = self.impostor = self.first = None
        self.played = None  # modalità del round: quella scelta può cambiare dopo "Svela"

    def tick(self):
        pass

    def start(self, present):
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
        players = self.sala.players
        self.word, self.hint, self.similar = secrets.choice(fresh)
        self.used.add(self.word)
        self.impostor = secrets.choice(present)
        self.played = self.mode
        # In difficile l'impostore non sa nulla: non può essere lui a parlare per primo.
        speakers = [t for t in present if t != self.impostor] if self.played == "difficile" else present
        self.first = players[secrets.choice(speakers)]["name"]
        for t, p in players.items():
            p["playing"] = t in present
        self.sala.phase, self.round = "round", self.round + 1

    def command(self, op):
        if op != "svela":
            return False
        if self.sala.phase != "round":
            raise Refused("non c'è un round in corso")
        self.sala.phase = "svelato"
        return True

    def answer(self, token, value):
        raise Refused("comando sconosciuto")

    def left(self, token):
        if self.sala.phase == "round" and token == self.impostor:
            self.sala.phase = "svelato"  # senza impostore il round non ha senso

    def public(self):
        out = {}
        if self.sala.phase != "attesa":
            out["first"] = self.first
        if self.sala.phase == "svelato":
            name = self.sala.players.get(self.impostor, {}).get("name")
            had = {"facile": self.hint, "confusa": self.similar}.get(self.played)
            out["reveal"] = {"impostor": name, "word": self.word, "mode": self.played, "had": had}
        return out

    def private(self, token, me):
        if self.sala.phase != "round":
            return {}
        if not me["playing"]:
            return {"waiting": True}
        return {"waiting": False, "card": self._card(token)}

    def _card(self, token):
        if token != self.impostor:
            return {"word": self.word}
        if self.played == "confusa":
            return {"word": self.similar}  # uguale alle altre carte: non sa di essere l'impostore
        if self.played == "facile":
            return {"impostor": True, "hint": self.hint}
        return {"impostor": True}


# ---- Crono Mania

class Crono:
    MODES = ("facile", "difficile")
    MIN = 2
    QUESTIONS = 10   # domande di una partita
    PAUSE = 8        # secondi in cui si guarda la risposta, prima della domanda dopo
    NEAR = 10        # in difficile: anni di errore che valgono ancora un punto

    def __init__(self, sala, events=None):
        self.sala = sala
        self.events = events  # None: letti da eventi.json alla prima partita
        self.used = set()
        self.mode, self.seconds = self.MODES[0], 20
        self.reset()

    def reset(self):
        self.round, self.event, self.year, self.options = 0, None, None, None
        self.answers, self.gained, self.until, self.played = {}, {}, 0, None

    def start(self, present):
        if self.events is None:
            try:
                self.events = load_events()
            except (OSError, ValueError, TypeError):
                raise Refused("l'elenco degli eventi non si legge") from None
        if not self.events:
            raise Refused("l'elenco degli eventi è vuoto")
        for p in self.sala.players.values():
            p["score"] = 0
        self.round, self.played = 0, self.mode
        self._ask()

    def _ask(self):
        sala = self.sala
        fresh = [e for e in self.events if e[0] not in self.used]
        if not fresh:
            self.used.clear()
            fresh = list(self.events)
        self.event, self.year = secrets.choice(fresh)
        self.used.add(self.event)
        self.options = self._options(self.year) if self.played == "facile" else None
        present = sala._present()
        for t, p in sala.players.items():
            p["playing"] = t in present
        self.answers, self.gained = {}, {}
        self.round, sala.phase, self.until = self.round + 1, "domanda", sala.clock() + self.seconds

    @staticmethod
    def _options(year):
        """L'anno giusto e tre vicini: più l'evento è antico, più sono lontani. Mai nel futuro."""
        now = time.localtime().tm_year
        spread = max(4, (now - year) * 12 // 100)
        near = [y for y in range(year - spread, year + spread + 1) if y != year and 1 <= y <= now]
        out = [year]
        while len(out) < 4:
            out.append(near.pop(secrets.randbelow(len(near))))
        return sorted(out)

    def tick(self):
        sala = self.sala
        if sala.phase == "domanda":
            waiting = [t for t, p in sala.players.items() if p["playing"] and t not in self.answers]
            if sala.clock() >= self.until or not waiting:
                self._score()
        elif sala.phase == "risposta" and sala.clock() >= self.until:
            self._next()

    def _score(self):
        sala = self.sala
        answers = {t: a for t, a in self.answers.items() if t in sala.players}
        # "Il più vicino" vale se si è almeno in due a rispondere: da soli lo si sarebbe sempre.
        best = min(abs(a - self.year) for a in answers.values()) if len(answers) > 1 else None
        for t, a in answers.items():
            miss = abs(a - self.year)
            if self.played == "facile":
                points = 1 if miss == 0 else 0
            else:
                points = 3 if miss == 0 else 2 if miss == best else 1 if miss <= self.NEAR else 0
            self.gained[t] = points
            sala.players[t]["score"] += points
        sala.phase, self.until = "risposta", sala.clock() + self.PAUSE

    def _next(self):
        if self.round >= self.QUESTIONS:
            self.sala.phase = "fine"
        else:
            self._ask()

    def command(self, op):
        if op != "avanti":
            return False
        if self.sala.phase == "domanda":
            self._score()
        elif self.sala.phase == "risposta":
            self._next()
        else:
            raise Refused("non c'è una partita in corso")
        return True

    def answer(self, token, value):
        sala = self.sala
        if sala.phase != "domanda" or sala.clock() >= self.until:
            raise Refused("tempo scaduto")
        if not sala.players[token]["playing"]:
            raise Refused("giochi dalla prossima domanda")
        if token in self.answers:
            raise Refused("hai già risposto")
        try:
            year = int(str(value).strip())
        except ValueError:
            raise Refused("scrivi un anno") from None
        if self.options and year not in self.options:
            raise Refused("scegli uno dei quattro anni")
        if not 1 <= year <= 9999:
            raise Refused("scrivi un anno")
        self.answers[token] = year
        self.tick()  # era l'ultimo: non serve aspettare la fine del tempo

    def left(self, token):
        self.tick()

    def public(self):
        sala = self.sala
        out = {"time": self.seconds, "total": self.QUESTIONS}
        if sala.phase in ("domanda", "risposta"):
            playing = {t: p for t, p in sala.players.items() if p["playing"]}
            out.update(event=self.event, kind=self.played,
                       left=max(0, round(self.until - sala.clock(), 1)),
                       answered=sum(1 for t in playing if t in self.answers), asked=len(playing))
        if sala.phase == "domanda" and self.options:
            out["options"] = self.options
        if sala.phase == "risposta":
            out.update(year=self.year, last=self.round >= self.QUESTIONS,
                       results=[{"name": p["name"], "answer": self.answers.get(t), "points": self.gained.get(t, 0)}
                                for t, p in sala.players.items() if p["playing"]])
        return out

    def private(self, token, me):
        if self.sala.phase not in ("domanda", "risposta"):
            return {}
        out = {"waiting": not me["playing"], "answer": self.answers.get(token)}
        if self.sala.phase == "risposta":
            out["points"] = self.gained.get(token, 0)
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
