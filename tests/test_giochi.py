"""Prove del gioco Impostore: python -m unittest discover tests

Girano anche al computer: al posto di mpv e del telecomando virtuale ci sono due finti.
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.error
import urllib.request

DEPLOY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tvbox-deploy")
sys.path.insert(0, os.path.join(DEPLOY, "salotto-yt"))
try:
    import fcntl  # noqa: F401
except ImportError:  # fuori da Linux il telecomando virtuale non esiste
    fake = types.ModuleType("telecomando")
    fake.Telecomando = lambda: types.SimpleNamespace(open=lambda: None, run=lambda data: None)
    sys.modules["telecomando"] = fake

import giochi  # noqa: E402
import invio  # noqa: E402

WORDS = [("Cena", "Natale", "Pranzo")]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def game(players=4, words=WORDS):
    """Partita aperta con alcuni giocatori: (partita, orologio, gettoni)."""
    clock = Clock()
    g = giochi.Sala(words, clock, active=None)
    code = g.open()
    tokens = [g.join({"code": code, "name": f"G{i}"})["token"] for i in range(players)]
    return g, clock, tokens


class Round(unittest.TestCase):
    def cards(self, mode):
        g, _, tokens = game()
        g.action(giochi.TV, {"op": "avvia", "mode": mode})
        cards = [g.player_state(t)["card"] for t in tokens]
        return g, tokens, cards

    def test_facile(self):
        for _ in range(30):
            _, _, cards = self.cards("facile")
            self.assertEqual(sorted(json.dumps(c, sort_keys=True) for c in cards),
                             ['{"hint": "Natale", "impostor": true}'] + ['{"word": "Cena"}'] * 3)

    def test_confusa_impostor_is_not_told(self):
        for _ in range(30):
            _, _, cards = self.cards("confusa")
            self.assertEqual(sorted(c["word"] for c in cards), ["Cena", "Cena", "Cena", "Pranzo"])
            self.assertTrue(all(list(c) == ["word"] for c in cards))

    def test_difficile_impostor_has_nothing_and_does_not_start(self):
        for _ in range(30):
            g, tokens, cards = self.cards("difficile")
            alone = [c for c in cards if c.get("impostor")]
            self.assertEqual(alone, [{"impostor": True}])
            impostor = g.player_state(tokens[cards.index(alone[0])])["name"]
            self.assertNotEqual(g.tv_state()["first"], impostor)

    def test_everyone_can_be_impostor(self):
        seen = set()
        for _ in range(200):
            _, _, cards = self.cards("difficile")
            seen.add(next(i for i, c in enumerate(cards) if c.get("impostor")))
        self.assertEqual(seen, {0, 1, 2, 3})

    def test_reveal(self):
        g, tokens, cards = self.cards("facile")
        self.assertNotIn("reveal", g.player_state(tokens[0]))
        self.assertNotIn("reveal", g.tv_state())
        g.action(giochi.TV, {"op": "svela"})
        g.action(giochi.TV, {"op": "modo", "mode": "difficile"})  # non cambia ciò che si svela
        r = g.tv_state()["reveal"]
        impostor = g.player_state(tokens[next(i for i, c in enumerate(cards) if c.get("impostor"))])["name"]
        self.assertEqual(r, {"impostor": impostor, "word": "Cena", "mode": "facile", "had": "Natale"})
        self.assertNotIn("card", g.player_state(tokens[0]))

    def test_words_do_not_repeat(self):
        words = [(f"p{i}", f"a{i}", f"s{i}") for i in range(5)]
        g, _, _ = game(words=words)
        out = []
        for _ in range(5):
            g.action(giochi.TV, {"op": "avvia"})
            g.action(giochi.TV, {"op": "svela"})
            out.append(g.tv_state()["reveal"]["word"])
        self.assertEqual(sorted(out), [w[0] for w in words])
        g.action(giochi.TV, {"op": "avvia"})  # finite: si ricomincia

    def test_bundled_words(self):
        words = giochi.load_words()
        self.assertGreater(len(words), 100)
        self.assertEqual(len({w[0] for w in words}), len(words))
        for w in words:
            self.assertEqual(len(w), 3)
            self.assertEqual(len(set(w)), 3)
            self.assertTrue(all(isinstance(x, str) and x.strip() == x and x for x in w))


class Rules(unittest.TestCase):
    def test_join_needs_the_code(self):
        g, _, _ = game(0)
        with self.assertRaises(giochi.Refused):
            g.join({"code": "SBAGLIATO", "name": "Anna"})
        with self.assertRaises(giochi.Refused):
            g.join({"code": g.current_code(), "name": "  "})
        g.join({"code": g.current_code().lower(), "name": "Anna"})

    def test_closed_game(self):
        g = giochi.Sala(WORDS)
        with self.assertRaises(giochi.Refused):
            g.join({"code": "", "name": "Anna"})
        self.assertEqual(g.tv_state(), {"ok": True, "open": False})
        self.assertIsNone(g.action(giochi.TV, {"op": "avvia"}))

    def test_names(self):
        g, _, _ = game(0)
        code = g.current_code()
        self.assertEqual(g.join({"code": code, "name": "<b>Anna</b>"})["name"], "bAnnab")
        self.assertEqual(g.join({"code": code, "name": "banNAB"})["name"], "banNAB 2")
        self.assertEqual(len(g.join({"code": code, "name": "x" * 99})["name"]), 16)

    def test_full(self):
        g, _, _ = game(giochi.MAX_PLAYERS)
        with self.assertRaises(giochi.Refused):
            g.join({"code": g.current_code(), "name": "Tardi"})

    def test_needs_three(self):
        g, _, _ = game(2)
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "avvia"})

    def test_only_host_or_tv_commands(self):
        g, _, tokens = game()
        with self.assertRaises(giochi.Refused):
            g.action(tokens[1], {"op": "avvia"})
        self.assertIsNone(g.action("gettone inventato", {"op": "avvia"}))
        g.action(tokens[0], {"op": "avvia", "mode": "confusa"})
        with self.assertRaises(giochi.Refused):
            g.action(tokens[2], {"op": "svela"})
        with self.assertRaises(giochi.Refused):
            g.action(tokens[0], {"op": "avvia"})  # già iniziato
        with self.assertRaises(giochi.Refused):
            g.action(tokens[0], {"op": "modo", "mode": "facile"})
        g.action(tokens[0], {"op": "svela"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "modo", "mode": "inventata"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "spegni"})

    def test_late_player_waits(self):
        g, _, tokens = game()
        g.action(giochi.TV, {"op": "avvia"})
        late = g.join({"code": g.current_code(), "name": "Tardi"})["token"]
        s = g.player_state(late)
        self.assertTrue(s["waiting"])
        self.assertNotIn("card", s)
        g.action(giochi.TV, {"op": "svela"})
        g.action(giochi.TV, {"op": "avvia"})
        self.assertIn("card", g.player_state(late))

    def test_away_player_skips_round_and_host_moves(self):
        g, clock, tokens = game()
        clock.now += giochi.AWAY_SECONDS + 1
        for t in tokens[1:]:
            g.player_state(t)
        self.assertTrue(g.player_state(tokens[1])["host"])
        g.action(tokens[1], {"op": "avvia"})
        self.assertEqual([p["playing"] for p in g.tv_state()["players"]], [False, True, True, True])
        self.assertTrue(g.player_state(tokens[0])["waiting"])
        self.assertTrue(g.player_state(tokens[0])["host"])  # è tornato

    def test_leaving(self):
        g, _, tokens = game()
        g.action(tokens[3], {"op": "esci"})
        self.assertIsNone(g.player_state(tokens[3]))
        g.action(giochi.TV, {"op": "avvia", "mode": "difficile"})
        impostor = next(t for t in tokens[:3] if g.player_state(t)["card"].get("impostor"))
        g.action(impostor, {"op": "esci"})
        s = g.tv_state()
        self.assertEqual(s["phase"], "svelato")
        self.assertIsNone(s["reveal"]["impostor"])

    def test_forgotten_game_closes(self):
        g, clock, tokens = game()
        code = g.open()  # riaprire il pannello non cambia partita
        self.assertEqual(len(g.tv_state()["players"]), 4)
        clock.now += giochi.IDLE_SECONDS + 1
        self.assertIsNone(g.player_state(tokens[0]))
        self.assertNotEqual(g.open(), code)
        self.assertEqual(g.tv_state()["players"], [])


EVENTS = [(f"Evento {i}", 1900 + i) for i in range(12)]


def crono(players=3, mode="facile", events=EVENTS):
    """Sala con Crono Mania già scelto e la prima domanda fatta: (sala, orologio, gettoni)."""
    clock = Clock()
    g = giochi.Sala(WORDS, clock, active=None, events=events)
    code = g.open()
    tokens = [g.join({"code": code, "name": f"G{i}"})["token"] for i in range(players)]
    g.action(giochi.TV, {"op": "gioco", "game": "crono"})
    g.action(giochi.TV, {"op": "avvia", "mode": mode})
    return g, clock, tokens


def scores(g):
    return [p["score"] for p in g.tv_state()["players"]]


class CronoMania(unittest.TestCase):
    def test_easy_question(self):
        g, _, tokens = crono()
        tv = g.tv_state()
        self.assertEqual((tv["game"], tv["phase"], tv["round"], tv["total"], tv["left"]), ("crono", "domanda", 1, 10, 20))
        self.assertNotIn("year", tv)
        year = dict(EVENTS)[tv["event"]]
        self.assertEqual(len(set(tv["options"])), 4)
        self.assertIn(year, tv["options"])
        self.assertEqual([g.player_state(t)["options"] for t in tokens], [tv["options"]] * 3)

    def test_options(self):
        now = time.localtime().tm_year
        for year in (1, 3, 79, 1492, 1969, now - 1, now):
            for _ in range(50):
                o = giochi.Crono._options(year)
                self.assertEqual((len(set(o)), year in o, o == sorted(o)), (4, True, True))
                self.assertTrue(all(1 <= y <= now for y in o), o)

    def test_easy_points_and_early_end(self):
        g, _, tokens = crono()
        tv = g.tv_state()
        year = dict(EVENTS)[tv["event"]]
        wrong = next(y for y in tv["options"] if y != year)
        g.action(tokens[0], {"op": "rispondi", "value": year})
        g.action(tokens[1], {"op": "rispondi", "value": str(wrong)})
        with self.assertRaises(giochi.Refused):
            g.action(tokens[0], {"op": "rispondi", "value": wrong})  # non si cambia
        with self.assertRaises(giochi.Refused):
            g.action(tokens[2], {"op": "rispondi", "value": year + 1000})  # non è tra le quattro
        self.assertEqual(g.tv_state()["answered"], 2)
        self.assertEqual(g.player_state(tokens[0])["answer"], year)
        g.action(tokens[2], {"op": "rispondi", "value": year})  # l'ultimo: non si aspetta il tempo
        tv = g.tv_state()
        self.assertEqual((tv["phase"], tv["year"], tv["last"]), ("risposta", year, False))
        self.assertEqual([(r["answer"], r["points"]) for r in tv["results"]], [(year, 1), (wrong, 0), (year, 1)])
        self.assertEqual(scores(g), [1, 0, 1])
        self.assertEqual(g.player_state(tokens[1])["points"], 0)

    def test_time_runs_out(self):
        g, clock, tokens = crono()
        clock.now += 19
        self.assertEqual(g.tv_state()["left"], 1)
        clock.now += 1
        with self.assertRaises(giochi.Refused):
            g.action(tokens[0], {"op": "rispondi", "value": 1900})
        tv = g.tv_state()
        self.assertEqual(tv["phase"], "risposta")
        self.assertEqual([r["answer"] for r in tv["results"]], [None] * 3)
        first = tv["event"]
        clock.now += giochi.Crono.PAUSE
        tv = g.tv_state()
        self.assertEqual((tv["phase"], tv["round"]), ("domanda", 2))
        self.assertNotEqual(tv["event"], first)

    def test_time_setting(self):
        g, clock, _ = crono()
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "tempo", "time": "30"})  # a partita iniziata
        g.action(giochi.TV, {"op": "lobby"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "tempo", "time": "7"})
        g.action(giochi.TV, {"op": "tempo", "time": "30"})
        g.action(giochi.TV, {"op": "avvia"})
        self.assertEqual((g.tv_state()["time"], g.tv_state()["left"]), (30, 30))

    def test_hard_points(self):
        cases = [  # scarti dall'anno giusto -> punti
            ([0, 3, 50], [3, 1, 0]),       # esatto; entro 10 anni; lontano
            ([40, -40, 200], [2, 2, 0]),   # i più vicini, alla pari
            ([5, 8, None], [2, 1, 0]),     # il più vicino; entro 10 anni; non risponde
            ([300, None, None], [0, 0, 0]),  # da solo e lontano: nessun premio al "più vicino"
            ([7, None, None], [1, 0, 0]),
        ]
        for misses, points in cases:
            g, clock, tokens = crono(mode="difficile")
            tv = g.tv_state()
            self.assertNotIn("options", tv)
            year = dict(EVENTS)[tv["event"]]
            for t, miss in zip(tokens, misses):
                if miss is not None:
                    g.action(t, {"op": "rispondi", "value": f" {year + miss} "})
            clock.now += 20
            self.assertEqual(scores(g), points, misses)

    def test_hard_answer_must_be_a_year(self):
        g, _, tokens = crono(mode="difficile")
        for bad in ("", "boh", "12.5", 0, -5, 123456, None):
            with self.assertRaises(giochi.Refused):
                g.action(tokens[0], {"op": "rispondi", "value": bad})
        self.assertIsNone(g.player_state(tokens[0])["answer"])

    def test_whole_match(self):
        g, clock, tokens = crono()
        seen = []
        for n in range(1, 11):
            tv = g.tv_state()
            self.assertEqual((tv["phase"], tv["round"]), ("domanda", n))
            seen.append(tv["event"])
            g.action(tokens[0], {"op": "rispondi", "value": dict(EVENTS)[tv["event"]]})
            g.action(giochi.TV, {"op": "avanti"})  # chiude la domanda
            self.assertEqual(g.tv_state()["last"], n == 10)
            g.action(tokens[0], {"op": "avanti"})  # passa alla prossima
        self.assertEqual(len(set(seen)), 10)
        tv = g.tv_state()
        self.assertEqual(tv["phase"], "fine")
        self.assertEqual(scores(g), [10, 0, 0])
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "avanti"})
        g.action(giochi.TV, {"op": "avvia"})  # si rigioca da zero
        self.assertEqual((g.tv_state()["round"], scores(g)), (1, [0, 0, 0]))

    def test_late_and_away_players(self):
        g, clock, tokens = crono()
        late = g.join({"code": g.current_code(), "name": "Tardi"})["token"]
        self.assertTrue(g.player_state(late)["waiting"])
        with self.assertRaises(giochi.Refused):
            g.action(late, {"op": "rispondi", "value": 1900})
        clock.now += giochi.AWAY_SECONDS + 1  # G2 non si fa più sentire
        for t in tokens[:2] + [late]:
            g.player_state(t)
        clock.now += giochi.Crono.PAUSE
        tv = g.tv_state()
        self.assertEqual((tv["round"], tv["asked"]), (2, 3))
        self.assertFalse(g.player_state(late)["waiting"])
        g.action(tokens[1], {"op": "esci"})  # chi esce non blocca gli altri
        for t in (tokens[0], late):
            g.action(t, {"op": "rispondi", "value": tv["options"][0]})
        self.assertEqual(g.tv_state()["phase"], "risposta")

    def test_guests_answer_but_do_not_command(self):
        g, _, tokens = crono()
        with self.assertRaises(giochi.Refused):
            g.action(tokens[1], {"op": "avanti"})
        with self.assertRaises(giochi.Refused):
            g.action(tokens[1], {"op": "lobby"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "rispondi", "value": 1900})

    def test_switching_games(self):
        g, _, tokens = crono(4)
        for data in ({"op": "gioco", "game": "impostore"}, {"op": "modo", "mode": "difficile"}):
            with self.assertRaises(giochi.Refused):
                g.action(giochi.TV, data)  # a partita in corso
        g.action(giochi.TV, {"op": "lobby"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "gioco", "game": "tombola"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "modo", "mode": "confusa"})  # è di Impostore
        g.action(tokens[0], {"op": "gioco", "game": "impostore"})
        tv = g.tv_state()
        self.assertEqual((tv["game"], tv["phase"], tv["min"], len(tv["players"])), ("impostore", "attesa", 3, 4))
        g.action(giochi.TV, {"op": "avvia", "mode": "confusa"})
        self.assertIn("card", g.player_state(tokens[3]))
        with self.assertRaises(giochi.Refused):
            g.action(tokens[0], {"op": "rispondi", "value": 1900})
        g.action(giochi.TV, {"op": "svela"})
        g.action(giochi.TV, {"op": "gioco", "game": "crono"})
        self.assertEqual((g.tv_state()["mode"], g.tv_state()["min"]), ("facile", 2))

    def test_two_players_are_enough(self):
        g, _, _ = crono(2)
        self.assertEqual(g.tv_state()["phase"], "domanda")
        clock = Clock()
        g = giochi.Sala(WORDS, clock, active=None, events=EVENTS)
        g.join({"code": g.open(), "name": "Solo"})
        g.action(giochi.TV, {"op": "gioco", "game": "crono"})
        with self.assertRaises(giochi.Refused):
            g.action(giochi.TV, {"op": "avvia"})

    def test_bundled_events(self):
        events = giochi.load_events()
        self.assertGreater(len(events), 100)
        self.assertEqual(len({e[0] for e in events}), len(events))
        for text, year in events:
            self.assertTrue(text and text.strip() == text)
            self.assertTrue(1 <= year <= time.localtime().tm_year, text)


class Awake(unittest.TestCase):
    def test_playing_phones_keep_the_minipc_awake(self):
        spec = importlib.util.spec_from_loader("energia", importlib.machinery.SourceFileLoader(
            "energia", os.path.join(DEPLOY, "tvbox-energia")))
        energia = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(energia)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "gioco")
            g = giochi.Sala(WORDS, active=path)
            token = g.join({"code": g.open(), "name": "Anna"})["token"]
            self.assertFalse(energia.playing(path))  # partita aperta, ma nessun telefono la segue
            g.player_state(token)
            self.assertTrue(energia.playing(path))
            os.utime(path, (time.time() - 300,) * 2)
            self.assertFalse(energia.playing(path))


class Wifi(unittest.TestCase):
    def test_text(self):
        self.assertEqual(giochi.wifi_text("Casa", "segreta"), "WIFI:T:WPA;S:Casa;P:segreta;;")
        self.assertEqual(giochi.wifi_text('Ca;sa:1', 'a\\b,"c'), 'WIFI:T:WPA;S:Ca\\;sa\\:1;P:a\\\\b\\,\\"c;;')
        self.assertEqual(giochi.wifi_text("Aperta", ""), "WIFI:T:nopass;S:Aperta;;")

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sotto", "wifi.json")
            self.assertIsNone(giochi.read_wifi(path))
            giochi.save_wifi("Casa è", "pàss", path)
            self.assertEqual(giochi.read_wifi(path), ("Casa è", "pàss"))


class Mpv:
    def __init__(self):
        self.sent = []

    def cmd(self, *a):
        self.sent.append(a)
        return {"error": "success"}


class Http(unittest.TestCase):
    """Dal telefono: un giocatore gioca, ma non comanda la TV."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.mpv = Mpv()
        self.inv = invio.Invio(self.mpv, lambda *a: None, 0, os.path.join(self.dir.name, "telefoni.json"))
        self.inv.game = giochi.Sala(WORDS, active=None)
        self.srv = invio.serve(self.inv, "127.0.0.1", 0)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.dir.cleanup()

    def call(self, path, body=None, token=None, headers=None):
        h = {"X-TvBox": "1", "Content-Type": "application/json", **(headers or {})}
        if token:
            h["Authorization"] = "Bearer " + token
        req = urllib.request.Request(self.base + path, json.dumps(body).encode() if body is not None else None, h)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                raw, status = r.read(), r.status
        except urllib.error.HTTPError as e:
            raw, status = e.read(), e.code
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode()

    def test_whole_round(self):
        self.assertEqual(self.call("/gioco/entra", {"code": "X", "name": "Anna"})[1]["ok"], False)
        tv = self.inv.game_tv("apri")
        self.assertIn(("stop",), self.mpv.sent)
        self.assertTrue(tv["open"])
        self.assertIn(f"/gioco#c={tv['code']}", f"http://{tv['address']}/gioco#c={tv['code']}")
        tokens = [self.call("/gioco/entra", {"code": tv["code"], "name": n})[1]["token"] for n in "ABCD"]
        self.assertEqual(len(self.inv.game_tv("stato")["players"]), 4)

        self.assertEqual(self.call("/gioco/azione", {"op": "avvia"}, tokens[1])[1]["ok"], False)
        self.assertEqual(self.call("/gioco/azione", {"op": "avvia", "mode": "facile"}, tokens[0]), (200, {"ok": True}))
        states = [self.call("/gioco/stato", token=t)[1] for t in tokens]
        self.assertEqual(sum(1 for s in states if s["card"].get("impostor")), 1)
        self.assertEqual(self.inv.game_tv("stato")["phase"], "round")
        self.assertEqual(self.inv.game_tv("svela")["phase"], "svelato")
        self.assertEqual(self.call("/gioco/stato", token=tokens[2])[1]["reveal"]["word"], "Cena")
        self.assertEqual(self.inv.game_tv("avvia", "confusa")["round"], 2)

        self.assertEqual(self.inv.game_tv("chiudi"), {"ok": True})
        self.assertEqual(self.call("/gioco/stato", token=tokens[0])[0], 401)
        self.assertEqual(self.call("/gioco/azione", {"op": "avvia"}, tokens[0])[0], 401)
        self.assertEqual(self.inv.game_tv("stato"), {"ok": True, "open": False})
        with self.assertRaises(invio.Refused):
            self.inv.game_tv("avvia")

    def test_crono_from_the_phone(self):
        self.inv.game = giochi.Sala(WORDS, active=None, events=EVENTS)
        tv = self.inv.game_tv("apri")
        tokens = [self.call("/gioco/entra", {"code": tv["code"], "name": n})[1]["token"] for n in "AB"]
        self.assertEqual(self.inv.game_tv("gioco", game="crono")["game"], "crono")
        self.assertEqual(self.inv.game_tv("tempo", time="10")["time"], 10)
        with self.assertRaises(invio.Refused):
            self.inv.game_tv("tempo", time="99")
        tv = self.inv.game_tv("avvia", "difficile")
        self.assertEqual((tv["phase"], tv["left"] <= 10), ("domanda", True))
        year = dict(EVENTS)[tv["event"]]
        self.assertEqual(self.call("/gioco/azione", {"op": "rispondi", "value": str(year)}, tokens[1]), (200, {"ok": True}))
        self.assertEqual(self.call("/gioco/azione", {"op": "avanti"}, tokens[1])[1]["ok"], False)
        self.assertEqual(self.call("/gioco/azione", {"op": "rispondi", "value": year + 3}, tokens[0])[1]["ok"], True)
        s = self.call("/gioco/stato", token=tokens[1])[1]
        self.assertEqual((s["phase"], s["year"], s["points"], s["answer"]), ("risposta", year, 3, year))
        self.assertEqual(self.call("/gioco/stato", token=tokens[0])[1]["points"], 1)

    def test_player_token_does_not_control_the_tv(self):
        tv = self.inv.game_tv("apri")
        token = self.call("/gioco/entra", {"code": tv["code"], "name": "Ospite"})[1]["token"]
        self.mpv.sent.clear()
        for path, body in (("/telecomando", {"tasto": "ok"}), ("/riproduci", {"url": "http://example.com/a.mp4"}),
                           ("/comando", {"op": "stop"}), ("/gioco/codice", {})):
            self.assertEqual(self.call(path, body, token)[0], 401, path)
        self.assertEqual(self.call("/stato", token=token)[0], 401)
        self.assertEqual(self.mpv.sent, [])

    def test_paired_phone_gets_the_code(self):
        self.inv.open_window()
        paired = self.call("/abbina", {"name": "Mio"})[1]["token"]
        self.assertEqual(self.call("/gioco/codice", {}, paired)[1]["ok"], False)
        tv = self.inv.game_tv("apri")
        self.assertEqual(self.call("/gioco/codice", {}, paired)[1], {"ok": True, "code": tv["code"]})

    def test_page_and_protections(self):
        status, page = self.call("/gioco?app=1")
        self.assertEqual(status, 200)
        self.assertIn("Impostore", page)
        self.assertEqual(self.call("/gioco/entra", {"code": "X", "name": "A"}, headers={"X-TvBox": "0"})[0], 403)
        self.assertEqual(self.call("/gioco/entra", {"code": "X", "name": "A"}, headers={"Host": "sito.example"})[0], 403)
        self.assertEqual(self.call("/gioco/stato")[0], 401)


if __name__ == "__main__":
    unittest.main()
