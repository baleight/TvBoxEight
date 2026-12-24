"""TvBoxEight: tastiera e mouse virtuali (uinput) comandati dal telefono.

I tasti sono gli stessi che arrivano dall'air mouse dopo keyd: menu, frecce e Indietro funzionano
allo stesso modo su YouTube e in mpv. Il permesso su /dev/uinput lo dà setup-sistema.sh.
"""
import fcntl
import os
import struct
import subprocess
import threading
import time

EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
ALT, SHIFT = 56, 42
KEYS = {
    "su": (103,), "giu": (108,), "sinistra": (105,), "destra": (106,),
    "ok": (BTN_LEFT,),  # come l'OK dell'air mouse: vale per ciò che è evidenziato o sotto il cursore
    "indietro": (ALT, SHIFT, 37), "home": (ALT, SHIFT, 35), "menu": (ALT, SHIFT, 50),  # K, H, M
}
VOLUME = {
    "volume+": ("set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"),
    "volume-": ("set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"),
    "muto": ("set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"),
}
MAX_MOVE, MAX_WHEEL = 2000, 20

UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE = 0x405C5503, 0x5501
EVENT = struct.Struct("llHHi")


def device(name, product, keys, rels=()):
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        for k in keys:
            fcntl.ioctl(fd, UI_SET_KEYBIT, k)
        if rels:
            fcntl.ioctl(fd, UI_SET_EVBIT, EV_REL)
        for r in rels:
            fcntl.ioctl(fd, UI_SET_RELBIT, r)
        # bus virtuale, produttore, prodotto, versione, nome, effetti
        fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("HHHH80sI", 6, 0x7B08, product, 1, name.encode(), 0))
        fcntl.ioctl(fd, UI_DEV_CREATE)
    except OSError:
        os.close(fd)
        raise
    return fd


def number(data, name, limit):
    v = data.get(name, 0)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(name)
    return max(-limit, min(limit, v))


class Telecomando:
    def __init__(self):
        self.lock = threading.Lock()
        self.keyboard = self.mouse = None

    def open(self):
        """Crea i dispositivi una volta sola: la sessione grafica li riconosce dopo un attimo."""
        with self.lock:
            if self.mouse is not None:
                return
            if self.keyboard is None:  # i tasti non dichiarati qui verrebbero scartati: 103-108 sono le frecce
                self.keyboard = device("TvBoxEight tastiera", 1, range(1, 112))
            self.mouse = device("TvBoxEight mouse", 2, (BTN_LEFT, BTN_RIGHT, BTN_MIDDLE), (REL_X, REL_Y, REL_WHEEL))
            time.sleep(1)

    @staticmethod
    def emit(fd, *events):
        os.write(fd, b"".join(EVENT.pack(0, 0, *e) for e in (*events, (EV_SYN, 0, 0))))

    def press(self, codes):
        fd = self.mouse if codes[0] == BTN_LEFT else self.keyboard
        down = []
        try:
            for c in codes:
                down.append(c)
                self.emit(fd, (EV_KEY, c, 1))
            time.sleep(0.02)
        finally:
            for c in reversed(down):
                self.emit(fd, (EV_KEY, c, 0))

    def run(self, data):
        """Prima il movimento, poi il tasto. ValueError se la richiesta non è valida."""
        dx, dy = number(data, "dx", MAX_MOVE), number(data, "dy", MAX_MOVE)
        wheel, key = number(data, "scorri", MAX_WHEEL), data.get("tasto")
        if key is not None and (not isinstance(key, str) or key not in KEYS and key not in VOLUME):
            raise ValueError("tasto")
        self.open()
        with self.lock:
            moves = [(EV_REL, c, v) for c, v in ((REL_X, dx), (REL_Y, dy), (REL_WHEEL, wheel)) if v]
            if moves:
                self.emit(self.mouse, *moves)
            if key in KEYS:
                self.press(KEYS[key])
        if key in VOLUME:
            subprocess.run(["wpctl", *VOLUME[key]], timeout=5, check=True, capture_output=True)
