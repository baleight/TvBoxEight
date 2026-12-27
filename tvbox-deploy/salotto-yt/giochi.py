"""TvBoxEight: giochi di società con i telefoni degli amici.

Impostore: tutti ricevono sul telefono la stessa parola, tranne uno. Secondo la modalità l'impostore
riceve un aiuto (facile), una parola simile senza sapere di essere l'impostore (confusa) o niente (difficile).

Crono Mania: la TV mostra un evento e ognuno indovina l'anno entro il tempo, scegliendo tra quattro
anni (facile) o scrivendolo (difficile). Dieci domande, poi la classifica.

Scarabocchio: il telefono senza fili disegnato, da 3 a 6 giocatori. Ognuno scrive una frase, il vicino
la disegna, il successivo scrive che cosa vede, e così via finché ogni foglio è passato da tutti.
Poi la TV scopre i fogli e si vota il passaggio più divertente: ogni voto è un punto per chi l'ha fatto.

Chi l'ha detto?: la TV fa una domanda e tutti rispondono in segreto. Poi mostra le risposte una per
volta e ognuno indovina chi l'ha scritta: 1 punto a chi indovina, 1 all'autore per ogni giocatore che sbaglia.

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
PHRASES = os.path.join(HERE, "frasi.json")
QUESTIONS = os.path.join(HERE, "domande.json")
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


def load_phrases(path=PHRASES):
    """Le frasi da disegnare di tutte le categorie."""
    with open(path, encoding="utf-8") as f:
        groups = json.load(f)
    return [str(text) for group in groups.values() for text in group]


def load_questions(path=QUESTIONS):
    """Le domande di "Chi l'ha detto?" di tutte le categorie."""
    with open(path, encoding="utf-8") as f:
        groups = json.load(f)
    return [str(text) for group in groups.values() for text in group]


def clean_text(value, limit):
    """Una riga di testo scritta da un giocatore: senza a capo né caratteri invisibili, non più lunga di limit."""
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]", " ", value)
    return re.sub(r"\s+", " ", value).strip()[:limit].strip()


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
    # si sta giocando: gioco, modalità e tempo non si cambiano
    BUSY = ("round", "domanda", "risposta", "passo", "mostra", "voto", "esito", "scrittura", "sospetti", "autore")

    def __init__(self, words=None, clock=time.time, active=ACTIVE, events=None, phrases=None, questions=None):
        self.clock = clock
        self.active, self.touched = active, 0
        self.lock = threading.Lock()
        self.games = {"impostore": Impostore(self, words), "crono": Crono(self, events),
                      "scarabocchio": Scarabocchio(self, phrases), "chi": ChiLHaDetto(self, questions)}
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
            # screen(): ciò che serve solo al pannello della TV, troppo pesante da mandare ai telefoni
            return {"ok": True, "open": True, **self._common(), **getattr(self.g, "screen", dict)()}

    # ---- telefoni

    def join(self, data):
        code = str(data.get("code", "")).strip().upper()
        name = re.sub(r"[^\w .'-]", "", str(data.get("name", ""))).strip()[:16]
        with self.lock:
            if not self._alive():
                raise Refused('sulla TV apri il menu e scegli un gioco')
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
                if len(present) > getattr(self.g, "MAX", MAX_PLAYERS):
                    raise Refused(f"a questo gioco si gioca al massimo in {self.g.MAX}")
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


# ---- Scarabocchio

class Scarabocchio:
    MODES = ("classico", "imprevisti")
    MIN, MAX = 3, 6
    SECONDS = {"scrivi": 60, "disegna": 75, "indovina": 45}
    VOTE = 40        # secondi per votare
    GRACE = 3        # allo scadere i telefoni consegnano da soli: tempo perché arrivi
    TEXT = 60        # lunghezza massima di una frase
    SIDE, INKS, STROKES, POINTS = 1000, 5, 300, 4000  # foglio 1000x1000, 5 colori, limiti di un disegno
    TWISTS = ("unico", "meta", "svanisce", "mano")    # i testi sono nelle pagine

    def __init__(self, sala, phrases=None):
        self.sala = sala
        self.phrases = phrases  # None: lette da frasi.json alla prima partita
        self.mode = self.MODES[0]
        self.reset()

    def reset(self):
        self.round = 0  # il passo in corso, da 1
        self.order, self.names, self.sheets, self.ideas, self.twists = [], [], [], [], []
        self.kind, self.total, self.until = None, 0, 0
        self.chain, self.shown, self.votes = 0, 0, {}

    def start(self, present):
        if self.phrases is None:
            try:
                self.phrases = load_phrases()
            except (OSError, ValueError, TypeError, AttributeError):
                raise Refused("l'elenco delle frasi non si legge") from None
        n, rng, players = len(present), secrets.SystemRandom(), self.sala.players
        if len(self.phrases) < 3 * n:
            raise Refused("l'elenco delle frasi è troppo corto")
        self.reset()
        self.order = rng.sample(present, n)  # i posti: ognuno passa il foglio al successivo
        self.names = [players[t]["name"] for t in self.order]
        for t, p in players.items():
            p["playing"], p["score"] = t in present, 0
        ideas = rng.sample(self.phrases, 3 * n)
        self.ideas = [ideas[3 * i:3 * i + 3] for i in range(n)]
        self.sheets = [[None] * n for _ in range(n)]  # sheets[foglio][passo]
        twists = rng.sample(self.TWISTS, len(self.TWISTS))
        self.twists = [twists[s // 2 % len(twists)] if self.mode == "imprevisti" and s % 2 else None for s in range(n)]
        self._step()

    def _step(self):
        s = self.round
        self.round = s + 1
        self.kind = "scrivi" if s == 0 else "disegna" if s % 2 else "indovina"
        self.total = self.SECONDS[self.kind] // (2 if self.twists[s] == "meta" else 1)
        self.sala.phase, self.until = "passo", self.sala.clock() + self.total

    def _sheet(self, seat):
        """Il foglio che il giocatore di quel posto ha in mano in questo passo."""
        return self.sheets[(seat - (self.round - 1)) % len(self.order)]

    def _here(self, seat):
        return self.order[seat] in self.sala.players

    def tick(self):
        sala, n = self.sala, len(self.order)
        late = sala.clock() >= self.until + self.GRACE
        if sala.phase == "passo":
            s = self.round - 1
            # chi è uscito dalla partita non si aspetta
            if late or all(self._sheet(i)[s] is not None for i in range(n) if self._here(i)):
                self._next()
        elif sala.phase == "voto":
            if late or all(i in self.votes for i in range(n) if self._here(i)):
                self._count()

    def _next(self):
        s, n = self.round - 1, len(self.order)
        for i, sheet in enumerate(self.sheets):
            if sheet[s] is None:  # tempo scaduto: passa quello che c'è
                if self.kind == "disegna":
                    sheet[s] = {"k": "d", "v": [], "auto": True}
                else:
                    text = secrets.choice(self.ideas[i]) if s == 0 else sheet[s - 2]["v"]
                    sheet[s] = {"k": "t", "v": text, "auto": True}
        if self.round < n:
            return self._step()
        self.chain = -1
        self._open_sheet()

    def _open_sheet(self):
        self.chain, self.shown, self.votes = self.chain + 1, 1, {}
        self.sala.phase = "mostra"

    def _count(self):
        n = len(self.order)
        for step in self.votes.values():
            author = self.sala.players.get(self.order[(self.chain + step) % n])
            if author:
                author["score"] += 1
        self.sala.phase = "esito"

    def command(self, op):
        if op != "avanti":
            return False
        sala, n = self.sala, len(self.order)
        if sala.phase == "passo":
            self._next()
        elif sala.phase == "mostra" and self.shown < n:
            self.shown += 1
        elif sala.phase == "mostra":
            sala.phase, self.until = "voto", sala.clock() + self.VOTE
        elif sala.phase == "voto":
            self._count()
        elif sala.phase == "esito" and self.chain + 1 < n:
            self._open_sheet()
        elif sala.phase == "esito":
            sala.phase = "fine"
        else:
            raise Refused("non c'è una partita in corso")
        return True

    @classmethod
    def clean_drawing(cls, raw):
        """Tratti {"c": colore, "p": [x, y, x, y, ...]} con numeri interi dentro il foglio."""
        out, total = [], 0
        for stroke in raw[:cls.STROKES] if isinstance(raw, list) else ():
            color, points = (stroke.get("c"), stroke.get("p")) if isinstance(stroke, dict) else (0, None)
            if not isinstance(points, list):
                continue
            points = points[:len(points) // 2 * 2][:(cls.POINTS - total) * 2]
            if not points or not all(type(n) in (int, float) and abs(n) < 1e6 for n in points):
                continue
            total += len(points) // 2
            out.append({"c": color if type(color) is int and 0 <= color < cls.INKS else 0,
                        "p": [min(cls.SIDE, max(0, round(n))) for n in points]})
            if total >= cls.POINTS:
                break
        return out

    def answer(self, token, value):
        sala, n = self.sala, len(self.order)
        if token not in self.order or sala.phase not in ("passo", "voto"):
            raise Refused("giochi dalla prossima partita" if sala.phase in sala.BUSY else "non c'è una partita in corso")
        seat, value = self.order.index(token), value if isinstance(value, dict) else {}
        if sala.phase == "voto":
            pick = value.get("pick")
            if value.get("sheet") != self.chain:
                raise Refused("il voto è chiuso")
            if type(pick) is not int or not 0 <= pick < n:
                raise Refused("voto non valido")
            if (self.chain + pick) % n == seat:
                raise Refused("non puoi votare il tuo")
            if seat in self.votes:
                raise Refused("hai già votato")
            self.votes[seat] = pick
        else:
            sheet, s = self._sheet(seat), self.round - 1
            if value.get("step") != self.round or sala.clock() >= self.until + self.GRACE:
                raise Refused("tempo scaduto")
            if sheet[s] is not None:
                raise Refused("hai già consegnato")
            if self.kind == "disegna":
                sheet[s] = {"k": "d", "v": self.clean_drawing(value.get("strokes"))}
            else:
                text = clean_text(value.get("text"), self.TEXT)
                if not text:
                    raise Refused("scrivi qualcosa")
                sheet[s] = {"k": "t", "v": text}
        self.tick()  # era l'ultimo: non serve aspettare la fine del tempo

    def left(self, token):
        self.tick()

    def _entries(self, count):
        n = len(self.order)
        return [{"k": e["k"], "v": e["v"], "by": self.names[(self.chain + s) % n], "auto": bool(e.get("auto"))}
                for s, e in enumerate(self.sheets[self.chain][:count])]

    def public(self):
        sala, n = self.sala, len(self.order)
        out, left = {}, max(0, round(self.until - sala.clock(), 1))
        if sala.phase == "passo":
            s = self.round - 1
            out.update(kind=self.kind, total=n, twist=self.twists[s], left=left, time=self.total,
                       done=[self.names[i] for i in range(n) if self._sheet(i)[s] is not None])
        elif sala.phase in ("mostra", "voto", "esito"):
            out.update(sheet=self.chain, total=n, owner=self.names[self.chain],
                       shown=self.shown if sala.phase == "mostra" else n)
            if sala.phase == "voto":
                out.update(left=left, time=self.VOTE, done=[self.names[i] for i in self.votes])
            elif sala.phase == "esito":
                out["votes"] = [sum(1 for v in self.votes.values() if v == i) for i in range(n)]
        return out

    def screen(self):
        if self.sala.phase not in ("mostra", "voto", "esito"):
            return {}
        return {"entries": self._entries(self.shown if self.sala.phase == "mostra" else len(self.order))}

    def private(self, token, me):
        sala = self.sala
        if sala.phase not in sala.BUSY:
            return {}
        if token not in self.order:
            return {"waiting": True}
        seat, out = self.order.index(token), {"waiting": False}
        if sala.phase == "passo":
            sheet, s = self._sheet(seat), self.round - 1
            out["sent"] = sheet[s] is not None
            if s == 0:
                out["ideas"] = self.ideas[seat]
            elif not out["sent"]:
                out["prompt"] = {"k": sheet[s - 1]["k"], "v": sheet[s - 1]["v"]}
        elif sala.phase == "voto":
            out["sent"] = seat in self.votes
            if not out["sent"]:
                out.update(entries=self._entries(len(self.order)), mine=(seat - self.chain) % len(self.order))
        return out


# ---- Chi l'ha detto?

class ChiLHaDetto:
    MODES = ("breve", "lunga")
    MIN = 3
    QUESTIONS = {"breve": 3, "lunga": 6}  # domande di una partita
    WRITE, GUESS = 60, 20   # secondi per rispondere e per indovinare l'autore
    GRACE = 3               # allo scadere i telefoni inviano da soli: tempo perché arrivi
    PAUSE = 8               # secondi in cui si guarda chi era l'autore
    SHOWN = 6               # risposte scoperte per domanda: in tanti, tutte sarebbero troppe
    TEXT = 60

    def __init__(self, sala, questions=None):
        self.sala = sala
        self.questions = questions  # None: lette da domande.json alla prima partita
        self.used = set()
        self.mode = self.MODES[0]
        self.reset()

    def reset(self):
        self.round, self.question, self.played, self.until = 0, None, None, 0
        self.cast, self.answers, self.queue, self.index = {}, {}, [], 0
        self.guesses, self.gained = {}, {}

    def start(self, present):
        if self.questions is None:
            try:
                self.questions = load_questions()
            except (OSError, ValueError, TypeError, AttributeError):
                raise Refused("l'elenco delle domande non si legge") from None
        if not self.questions:
            raise Refused("l'elenco delle domande è vuoto")
        for p in self.sala.players.values():
            p["score"] = 0
        self.round, self.played = 0, self.mode
        self._ask()

    def _ask(self):
        sala = self.sala
        fresh = [q for q in self.questions if q not in self.used]
        if not fresh:
            self.used.clear()
            fresh = list(self.questions)
        self.question = secrets.choice(fresh)
        self.used.add(self.question)
        present = sala._present()
        for t, p in sala.players.items():
            p["playing"] = t in present
        self.cast = {t: sala.players[t]["name"] for t in present}  # chi gioca questa domanda, con il nome di adesso
        self.answers, self.queue, self.guesses, self.gained = {}, [], {}, {}
        self.round, sala.phase, self.until = self.round + 1, "scrittura", sala.clock() + self.WRITE

    def _here(self):
        return [t for t in self.cast if t in self.sala.players]

    def tick(self):
        sala, now = self.sala, self.sala.clock()
        if sala.phase == "scrittura":
            here = self._here()  # vuoto se i telefoni dormono tutti: si aspetta il tempo
            if now >= self.until + self.GRACE or here and all(t in self.answers for t in here):
                self._collect()
        elif sala.phase == "sospetti":
            if now >= self.until or all(t in self.guesses for t in self._here() if t != self.queue[self.index]):
                self._reveal()
        elif sala.phase == "autore" and now >= self.until:
            self._advance()

    def _collect(self):
        authors = [t for t in self.cast if t in self.answers]
        if len(authors) < 2:  # con una risposta sola non c'è niente da indovinare
            return self._after_question()
        self.queue = secrets.SystemRandom().sample(authors, min(self.SHOWN, len(authors)))
        self.index = -1
        self._show()

    def _show(self):
        self.index, self.guesses, self.gained = self.index + 1, {}, {}
        self.sala.phase, self.until = "sospetti", self.sala.clock() + self.GUESS

    def _reveal(self):
        sala, author = self.sala, self.queue[self.index]
        wrong = 0
        for t, name in self.guesses.items():
            if name == self.cast[author]:
                self.gained[t] = 1
            else:
                wrong += 1
        if wrong:
            self.gained[author] = wrong
        for t, points in self.gained.items():
            if t in sala.players:
                sala.players[t]["score"] += points
        sala.phase, self.until = "autore", sala.clock() + self.PAUSE

    def _advance(self):
        if self.index + 1 < len(self.queue):
            self._show()
        else:
            self._after_question()

    def _after_question(self):
        if self.round >= self.QUESTIONS[self.played]:
            self.sala.phase = "fine"
        else:
            self._ask()

    def _last(self):
        return self.index + 1 >= len(self.queue) and self.round >= self.QUESTIONS[self.played]

    def command(self, op):
        if op != "avanti":
            return False
        step = {"scrittura": self._collect, "sospetti": self._reveal, "autore": self._advance}.get(self.sala.phase)
        if not step:
            raise Refused("non c'è una partita in corso")
        step()
        return True

    def answer(self, token, value):
        sala, value = self.sala, value if isinstance(value, dict) else {}
        if sala.phase not in ("scrittura", "sospetti"):
            raise Refused("non c'è niente a cui rispondere")
        if token not in self.cast:
            raise Refused("giochi dalla prossima domanda")
        if sala.phase == "scrittura":
            if value.get("q") != self.round or sala.clock() >= self.until + self.GRACE:
                raise Refused("tempo scaduto")
            if token in self.answers:
                raise Refused("hai già risposto")
            text = clean_text(value.get("text"), self.TEXT)
            if not text:
                raise Refused("scrivi qualcosa")
            self.answers[token] = text
        else:
            name = value.get("name")
            if value.get("n") != self.index or sala.clock() >= self.until:
                raise Refused("tempo scaduto")
            if token == self.queue[self.index]:
                raise Refused("questa risposta è tua")
            if token in self.guesses:
                raise Refused("hai già scelto")
            if name == self.cast[token] or name not in self.cast.values():
                raise Refused("scegli uno degli altri giocatori")
            self.guesses[token] = name
        self.tick()  # era l'ultimo: non serve aspettare la fine del tempo

    def left(self, token):
        self.tick()

    def public(self):
        sala = self.sala
        out = {"total": self.QUESTIONS[self.played or self.mode]}
        if sala.phase not in ("scrittura", "sospetti", "autore"):
            return out
        here = self._here()
        out.update(question=self.question, left=max(0, round(self.until - sala.clock(), 1)))
        if sala.phase == "scrittura":
            out.update(time=self.WRITE, answered=sum(1 for t in here if t in self.answers), asked=len(here))
            return out
        author = self.queue[self.index]
        out.update(text=self.answers[author], n=self.index + 1, of=len(self.queue))
        if sala.phase == "sospetti":
            voters = [t for t in here if t != author]
            out.update(time=self.GUESS, names=list(self.cast.values()),
                       answered=sum(1 for t in voters if t in self.guesses), asked=len(voters))
        else:
            out.update(author=self.cast[author], last=self._last(),
                       results=[{"name": name, "answer": "autore" if t == author else self.guesses.get(t),
                                 "points": self.gained.get(t, 0)} for t, name in self.cast.items()])
        return out

    def private(self, token, me):
        sala = self.sala
        if sala.phase not in ("scrittura", "sospetti", "autore"):
            return {}
        if token not in self.cast:
            return {"waiting": True}
        if sala.phase == "scrittura":
            return {"waiting": False, "sent": token in self.answers}
        out = {"waiting": False, "mine": token == self.queue[self.index], "guess": self.guesses.get(token)}
        if sala.phase == "autore":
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
