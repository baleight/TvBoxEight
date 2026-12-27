"""Prove del pannello "File" (chiavette USB e memoria del mini PC): python -m unittest discover tests

Girano anche al computer: mpv, lsblk e udisksctl sono finti, i file stanno in una cartella temporanea.
"""
import json
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tvbox-deploy", "salotto-yt"))
import media  # noqa: E402


class Mpv:
    def __init__(self):
        self.sent, self.props, self.accept = [], {}, True

    def cmd(self, *a):
        self.sent.append(a)
        if a[0] == "get_property":
            return {"error": "success", "data": self.props.get(a[1])}
        return {"error": "success" if self.accept else "invalid parameter"}


def touch(*parts, size=0):
    path = os.path.join(*parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(size)
    return path


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        base = os.path.realpath(self.dir.name)
        self.home, self.stick, self.other = (os.path.join(base, n) for n in ("casa", "chiavetta", "altro"))
        for d in (self.home, self.stick, self.other):
            os.makedirs(d)
        self.mounted, self.calls, self.mountable = False, [], True
        self.mpv = Mpv()
        self.m = media.Media(self.mpv, lambda *a: None, self.home, os.path.join(base, "conf", "media.json"), self.run_fake)

    def run_fake(self, *cmd, timeout=30):
        self.calls.append(cmd)
        if cmd[0] == "udisksctl":
            self.mounted = self.mountable
            return types.SimpleNamespace(stdout="", stderr="" if self.mountable else "Error mounting", returncode=0)
        disks = [
            {"path": "/dev/sda", "type": "disk", "fstype": "ext4", "size": 5, "mountpoint": "/", "hotplug": False, "tran": "sata"},
            {"path": "/dev/sdb", "pkname": None, "type": "disk", "fstype": None, "size": 32 << 30, "hotplug": True, "tran": "usb"},
            {"path": "/dev/sdb1", "pkname": "/dev/sdb", "type": "part", "fstype": "exfat", "label": "FILM", "size": 32 << 30,
             "mountpoint": self.stick if self.mounted else None, "hotplug": True, "tran": None},
        ]
        return types.SimpleNamespace(stdout=json.dumps({"blockdevices": disks}), stderr="", returncode=0)


class Sources(Case):
    def test_usb_parts(self):
        self.assertEqual(self.m.usb(), [{"dev": "/dev/sdb1", "label": "FILM", "size": 32 << 30, "mount": ""}])
        nested = {"blockdevices": [
            {"path": "/dev/sdc", "type": "disk", "fstype": None, "hotplug": False, "tran": "usb", "children": [
                {"path": "/dev/sdc1", "type": "part", "fstype": "ntfs", "label": None, "size": "100", "mountpoint": "/media/tv/x", "hotplug": False},
                {"path": "/dev/sdc2", "type": "part", "fstype": "swap", "size": 1, "hotplug": False}]},
            {"path": "/dev/nvme0n1p1", "type": "part", "fstype": "vfat", "size": 1, "hotplug": False, "tran": "nvme"},
            {"path": "/dev/sdd", "type": "disk", "fstype": "vfat", "label": "INTERA", "size": 8, "hotplug": True, "tran": "usb"}]}
        self.assertEqual(media.usb_parts(json.dumps(nested)), [
            {"dev": "/dev/sdd", "label": "INTERA", "size": 8, "mount": ""},  # chiavetta senza partizioni
            {"dev": "/dev/sdc1", "label": "", "size": 100, "mount": "/media/tv/x"}])
        for bad in ("", "{}", "[]", "non json"):
            self.assertEqual(media.usb_parts(bad), [])

    def test_sources_and_mount(self):
        s = self.m.listing()
        self.assertEqual((s["path"], s["usb"], [i["name"] for i in s["items"]]), ("", 1, ["Memoria del mini PC", "USB · FILM"]))
        self.assertEqual((s["items"][1]["dev"], s["items"][1]["path"], s["items"][1]["info"]), ("/dev/sdb1", "", "32 GB"))
        touch(self.stick, "Film.mkv")
        with self.assertRaises(media.Refused):  # non ancora montata: fuori dalle cartelle ammesse
            self.m.listing(self.stick)
        r = self.m.listing(dev="/dev/sdb1")
        self.assertEqual((r["path"], r["parent"], r["title"], [i["name"] for i in r["items"]]), (self.stick, "", "USB · FILM", ["Film.mkv"]))
        self.assertIn(("udisksctl", "mount", "-b", "/dev/sdb1", "-o", "ro", "--no-user-interaction"), self.calls)
        self.calls.clear()
        self.m.listing(dev="/dev/sdb1")  # già montata: non si rimonta
        self.assertFalse([c for c in self.calls if c[0] == "udisksctl"])

    def test_mount_refused(self):
        self.mountable = False
        with self.assertRaises(media.Refused):
            self.m.listing(dev="/dev/sdb1")
        with self.assertRaises(media.Refused):  # mai i dischi del mini PC
            self.m.listing(dev="/dev/sda")
        self.assertEqual([c for c in self.calls if c[0] == "udisksctl"], [("udisksctl", "mount", "-b", "/dev/sdb1", "-o", "ro", "--no-user-interaction")])

        def missing(*cmd, timeout=30):
            raise FileNotFoundError(cmd[0])
        self.m.run = missing
        self.assertEqual(self.m.listing()["usb"], 0)  # senza lsblk resta la memoria del mini PC


class Listing(Case):
    def test_folder(self):
        for name in ("Episodio 10.mkv", "Episodio 2.mkv", "episodio 1.MP4", "note.txt", ".nascosto.mp4", "canzone.mp3", "foto.JPG", "senza estensione"):
            touch(self.home, "Video", name, size=1536)
        os.makedirs(os.path.join(self.home, "Video", "Serie"))
        os.makedirs(os.path.join(self.home, "salotto-yt"))
        os.makedirs(os.path.join(self.home, ".config"))
        self.assertEqual([i["name"] for i in self.m.listing(self.home)["items"]], ["Video"])
        r = self.m.listing(os.path.join(self.home, "Video"))
        self.assertEqual([(i["kind"], i["name"]) for i in r["items"]], [
            ("cartella", "Serie"), ("audio", "canzone.mp3"), ("video", "episodio 1.MP4"), ("video", "Episodio 2.mkv"),
            ("video", "Episodio 10.mkv"), ("immagine", "foto.JPG")])
        self.assertEqual((r["title"], r["parent"], r["more"], r["items"][1]["info"]), ("Memoria del mini PC › Video", self.home, 0, "1,5 kB"))
        self.assertEqual(self.m.listing(self.home)["parent"], "")

    def test_limits(self):
        touch(self.other, "segreto.mkv")
        os.symlink(self.other, os.path.join(self.home, "scorciatoia"))
        bad = [self.other, os.path.join(self.home, "scorciatoia"), os.path.join(self.home, "..", "altro"), "/", "/etc",
               os.path.join(self.home, ".config"), os.path.join(self.home, "salotto-yt"), "a\x00b", 7, self.home + "x"]
        for path in bad:
            with self.assertRaises(media.Refused, msg=path):
                self.m.listing(path)
            with self.assertRaises(media.Refused, msg=path):
                self.m.play(path)
        with self.assertRaises(media.Refused):
            self.m.play(os.path.join(self.home, "scorciatoia", "segreto.mkv"))
        with self.assertRaises(media.Refused):
            self.m.listing(touch(self.home, "film.mkv"))  # un file non è una cartella
        with self.assertRaises(media.Refused):
            self.m.listing(os.path.join(self.home, "non c'è"))
        self.assertEqual(self.mpv.sent, [])

    def test_many(self):
        old, media.MAX_ITEMS = media.MAX_ITEMS, 5
        self.addCleanup(setattr, media, "MAX_ITEMS", old)
        for i in range(8):
            touch(self.home, f"{i}.mp4")
        r = self.m.listing(self.home)
        self.assertEqual((len(r["items"]), r["more"]), (5, 3))


class Play(Case):
    def test_play(self):
        film = touch(self.home, "Il film, parte 1 [1080p].mkv", size=4096)
        self.m.follow = lambda real, pause=5.0: None
        self.assertEqual(self.m.play(film, 125), {"ok": True, "title": "Il film, parte 1 [1080p]"})
        load = next(c for c in self.mpv.sent if c[0] == "loadfile")
        self.assertEqual(load[1:4], (film, "replace", -1))
        self.assertEqual(load[4], "alang=%14%ita,it,italian,slang=%6%ita,it,sub-auto=%5%fuzzy,start=%3%125")
        self.assertIn(("set_property", "pause", False), self.mpv.sent)
        self.mpv.sent.clear()
        self.m.play(touch(self.home, "foto.png"), 30)
        self.assertIn("image-display-duration=%3%inf", self.mpv.sent[1][4])
        self.assertNotIn("start=", self.mpv.sent[1][4])
        for path in (touch(self.home, "note.txt"), self.home, os.path.join(self.home, "manca.mkv")):
            with self.assertRaises(media.Refused):
                self.m.play(path)
        self.mpv.accept = False
        with self.assertRaises(media.Refused):
            self.m.play(film)

    def test_resume(self):
        film = touch(self.home, "film.mkv", size=4096)
        key = media.Media.key("film.mkv", 4096)
        self.m.current = (film, key)
        self.mpv.props = {"path": film, "time-pos": 1234.6, "duration": 6000}
        ticks = []

        def sleep(pause):  # tre giri: a metà, quasi alla fine, poi mpv chiuso
            ticks.append(pause)
            if len(ticks) == 2:
                self.assertEqual(self.m.listing(self.home)["items"][0]["resume"], 1235)
                with open(self.m.store, encoding="utf-8") as f:
                    self.assertEqual(json.load(f), {key: 1235})
                self.mpv.props["time-pos"] = 5990
            if len(ticks) == 3:
                self.assertNotIn("resume", self.m.listing(self.home)["items"][0])
                self.mpv.props = {}
        old, media.time.sleep = media.time.sleep, sleep
        self.addCleanup(setattr, media.time, "sleep", old)
        self.m.follow(film)
        self.assertEqual((len(ticks), self.m.current, self.m.saved), (5, None, {}))
        # il punto vale anche dopo un riavvio, e per lo stesso film su un'altra chiavetta
        self.m.saved[key] = 77.0
        self.m.save()
        again = media.Media(self.mpv, lambda *a: None, self.home, self.m.store, self.run_fake)
        self.assertEqual(again.listing(self.home)["items"][0]["resume"], 77)
        with open(self.m.store, "w") as f:
            f.write("rotto")
        self.assertEqual(media.Media(self.mpv, lambda *a: None, self.home, self.m.store, self.run_fake).saved, {})


if __name__ == "__main__":
    unittest.main()
