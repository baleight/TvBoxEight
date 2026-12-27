"""TvBoxEight: film, musica e foto da una chiavetta USB o dalla memoria del mini PC, aperti in mpv.

Il pannello "File" del menu chiede l'elenco di una cartella e fa partire un file. Le chiavette si
montano da sole quando le apri (udisks2), in sola lettura: si possono staccare senza espellerle.
Si vedono solo cartelle e file multimediali, e solo dentro la casa dell'utente o una chiavetta.

Di ogni film si ricorda il punto in cui era arrivato, per riprenderlo da lì.
"""
import json
import os
import re
import subprocess
import threading
import time

KINDS = {
    "video": "mkv mp4 m4v avi mov webm ts m2ts mts mpg mpeg wmv flv vob ogv 3gp divx",
    "audio": "mp3 flac m4a ogg opus wav aac wma",
    "immagine": "jpg jpeg png gif webp bmp",
}
EXT = {e: kind for kind, exts in KINDS.items() for e in exts.split()}
HOME = os.path.expanduser("~")
HIDDEN = {"salotto-yt", "salotto-build", "kiosk.sh", "snap", "lost+found", "System Volume Information", "$RECYCLE.BIN"}
STORE = os.path.expanduser("~/.config/tvboxeight/media.json")
SKIP_FS = {"swap", "crypto_LUKS", "LVM2_member", "linux_raid_member", "zfs_member"}
MAX_ITEMS = 1000     # file mostrati in una cartella
MAX_SAVED = 300      # film di cui si ricorda il punto
EDGE = 60            # secondi: più vicino di così all'inizio o alla fine non si riprende
AUDIO, SUBS = "ita,it,italian", "ita,it"


class Refused(Exception):
    """Richiesta non valida: il testo è mostrato sulla TV."""


def run(*cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def size_text(n):
    for unit, step in (("GB", 1 << 30), ("MB", 1 << 20), ("kB", 1 << 10)):
        if n >= step:
            v = n / step
            return (f"{v:.0f}" if v >= 10 else f"{v:.1f}".replace(".", ",")) + " " + unit
    return f"{n} B"


def natural(name):
    """Ordine da scaffale: "Episodio 2" prima di "Episodio 10"."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def kind_of(name):
    return EXT.get(name.rpartition(".")[2].lower()) if "." in name else None


def usb_parts(text):
    """Partizioni leggibili dei dischi rimovibili, dall'uscita JSON di lsblk."""
    try:
        todo = list(json.loads(text)["blockdevices"])
    except (ValueError, KeyError, TypeError):
        return []
    flat = []
    while todo:  # alcune versioni di lsblk annidano le partizioni nei dischi
        d = todo.pop(0)
        for child in d.get("children") or ():
            todo.append({**child, "pkname": child.get("pkname") or d.get("path")})
        flat.append(d)
    by_path = {d.get("path"): d for d in flat}

    def removable(d):
        if d is None:
            return False
        return d.get("hotplug") in (True, "1", 1) or d.get("tran") == "usb" or removable(by_path.get(d.get("pkname")))

    out = []
    for d in flat:
        fs, mount = d.get("fstype"), d.get("mountpoint")
        if d.get("type") not in ("part", "disk") or not fs or fs in SKIP_FS or not removable(d):
            continue
        if mount in ("/", "/boot", "/boot/efi", "[SWAP]"):
            continue
        out.append({"dev": d["path"], "label": d.get("label") or "", "size": int(d.get("size") or 0), "mount": mount or ""})
    return out


class Media:
    def __init__(self, mpv, log, home=HOME, store=STORE, run=run):
        self.mpv, self.log, self.home, self.store, self.run = mpv, log, os.path.realpath(home), store, run
        self.lock = threading.Lock()
        self.current = None  # (percorso, chiave) del file in riproduzione
        try:
            with open(store, encoding="utf-8") as f:
                self.saved = {str(k): float(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            self.saved = {}

    # ---- chiavette
    def usb(self):
        try:
            r = self.run("lsblk", "-J", "-b", "-o", "PATH,PKNAME,TYPE,FSTYPE,LABEL,SIZE,MOUNTPOINT,HOTPLUG,TRAN", timeout=10)
        except (OSError, subprocess.SubprocessError):
            return []
        return usb_parts(r.stdout)

    def mount(self, dev):
        part = next((p for p in self.usb() if p["dev"] == dev), None)
        if part is None:
            raise Refused("la chiavetta non c'è più")
        if part["mount"]:
            return part["mount"]
        try:  # in sola lettura: staccarla senza espellerla non rovina niente
            r = self.run("udisksctl", "mount", "-b", dev, "-o", "ro", "--no-user-interaction")
        except OSError:
            raise Refused("sul mini PC manca udisks2: aggiorna TvBoxEight") from None
        except subprocess.SubprocessError:
            raise Refused("la chiavetta non risponde") from None
        part = next((p for p in self.usb() if p["dev"] == dev and p["mount"]), None)
        if part is None:
            self.log("media: non montata", dev, (r.stderr or r.stdout).strip()[:300])
            raise Refused("la chiavetta non si legge (formato non riconosciuto o rovinata)")
        return part["mount"]

    def roots(self):
        """Cartelle da cui non si esce: la casa dell'utente e le chiavette montate."""
        return [self.home] + [os.path.realpath(p["mount"]) for p in self.usb() if p["mount"]]

    def inside(self, path):
        """Il percorso vero, se sta in una delle cartelle ammesse e non passa da nomi nascosti."""
        if not isinstance(path, str) or not path or "\x00" in path:
            raise Refused("percorso non valido")
        real = os.path.realpath(path)
        for root in self.roots():
            if real == root or real.startswith(root.rstrip("/") + "/"):
                rest = real[len(root):].strip("/")
                if any(part.startswith(".") or part in HIDDEN for part in rest.split("/") if part):
                    break
                return real, root
        raise Refused("da qui non si può guardare")

    # ---- elenco
    def sources(self):
        items = [{"kind": "fonte", "name": "Memoria del mini PC", "path": self.home, "info": ""}]
        for p in self.usb():
            name = "USB · " + (p["label"] or "senza nome")
            items.append({"kind": "fonte", "name": name, "dev": p["dev"], "path": p["mount"], "info": size_text(p["size"])})
        return {"ok": True, "path": "", "parent": None, "title": "File", "items": items, "usb": len(items) - 1}

    def listing(self, path=None, dev=None):
        if dev:
            path = self.mount(dev)
        if not path:
            return self.sources()
        real, root = self.inside(path)
        try:
            names = sorted(os.listdir(real), key=natural)
        except NotADirectoryError:
            raise Refused("non è una cartella") from None
        except OSError:
            raise Refused("la cartella non si legge: la chiavetta è ancora collegata?") from None
        folders, files = [], []
        for name in names:
            if name.startswith(".") or name in HIDDEN:
                continue
            try:
                name.encode()  # i nomi con caratteri rotti non tornerebbero indietro uguali
                full = os.path.join(real, name)
                st = os.stat(full)
            except (UnicodeError, OSError):
                continue
            if os.path.isdir(full):
                folders.append({"kind": "cartella", "name": name, "path": full, "info": ""})
            elif kind_of(name):
                item = {"kind": kind_of(name), "name": name, "path": full, "info": size_text(st.st_size)}
                at = self.saved.get(self.key(name, st.st_size))
                if at:
                    item["resume"] = int(at)
                files.append(item)
        label = next((p["label"] for p in self.usb() if p["mount"] and os.path.realpath(p["mount"]) == root), "")
        base = "Memoria del mini PC" if root == self.home else "USB · " + (label or "senza nome")
        rest = real[len(root):].strip("/")
        return {"ok": True, "path": real, "parent": "" if real == root else os.path.dirname(real),
                "title": base + (" › " + rest.replace("/", " › ") if rest else ""),
                "items": (folders + files)[:MAX_ITEMS], "more": max(0, len(folders) + len(files) - MAX_ITEMS)}

    # ---- riproduzione
    @staticmethod
    def key(name, size):
        """Lo stesso film si riconosce anche se la chiavetta cambia nome o porta."""
        return f"{size}:{name}"

    def play(self, path, start=0):
        real, _ = self.inside(path)
        name = os.path.basename(real)
        kind = kind_of(name)
        if not kind or not os.path.isfile(real):
            raise Refused("questo file non si può aprire")
        opts = [f"alang={AUDIO}", f"slang={SUBS}", "sub-auto=fuzzy"]  # a parità, audio in italiano
        if kind == "immagine":
            opts.append("image-display-duration=inf")
        elif start and start > 0:
            opts.append(f"start={int(start)}")
        title = name.rpartition(".")[0] or name

        def opt(text):  # %n% = lunghezza in byte: virgole e simboli non rompono le opzioni
            k, _, v = text.partition("=")
            return f"{k}=%{len(v.encode())}%{v}"
        self.mpv.cmd("set_property", "force-media-title", title)
        r = self.mpv.cmd("loadfile", real, "replace", -1, ",".join(opt(o) for o in opts))
        if not r or r.get("error") != "success":
            raise Refused("il lettore non ha accettato il file")
        self.mpv.cmd("set_property", "pause", False)
        if kind != "immagine":
            with self.lock:
                self.current = (real, self.key(name, os.path.getsize(real)))
            threading.Thread(target=self.follow, args=(real,), daemon=True).start()
        return {"ok": True, "title": title}

    def get(self, prop):
        try:
            return (self.mpv.cmd("get_property", prop) or {}).get("data")
        except OSError:
            return None

    def follow(self, real, pause=5.0):
        """Finché il file è aperto ne ricorda il punto; se finisce o è quasi finito, lo dimentica."""
        missing, dirty = 0, False
        while missing < 3:
            time.sleep(pause)
            with self.lock:
                if not self.current or self.current[0] != real:
                    break  # ne è partito un altro: se ne occupa il suo
                key = self.current[1]
            if self.get("path") != real:
                missing += 1  # all'avvio mpv ci mette un attimo
                continue
            missing = 0
            pos, length = self.get("time-pos"), self.get("duration")
            if not isinstance(pos, (int, float)):
                continue
            ended = isinstance(length, (int, float)) and pos > length - EDGE
            with self.lock:
                if pos < EDGE or ended:
                    dirty = self.saved.pop(key, None) is not None or dirty
                else:
                    self.saved.pop(key, None)  # rimesso in fondo: è l'ultimo visto
                    self.saved[key] = round(pos)
                    dirty = True
                if dirty:
                    dirty = not self.save()
        with self.lock:
            if self.current and self.current[0] == real:
                self.current = None

    def save(self):
        for old in list(self.saved)[:-MAX_SAVED]:
            del self.saved[old]
        try:
            os.makedirs(os.path.dirname(self.store), mode=0o700, exist_ok=True)
            tmp = self.store + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.saved, f, ensure_ascii=False)
            os.replace(tmp, self.store)
            return True
        except OSError:
            return False
