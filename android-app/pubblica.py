"""Pubblica su GitHub la versione scritta in AndroidManifest.xml: python pubblica.py "Novità"
Contiene l'app del telefono e il pacchetto firmato del mini PC: tutti e due si aggiornano da soli.
Prima aumenta la versione, uguale, in AndroidManifest.xml e in salotto-ext/manifest.json.
    python pubblica.py --pacchetto    prepara solo il pacchetto del mini PC, senza pubblicare"""
import io, json, os, re, subprocess, sys, tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, OWNER = "baleight/TvBoxEight", "baleight"


def code(v):
    a, b, c = map(int, re.fullmatch(r"(\d{1,3})\.(\d{1,2})\.(\d{1,2})", v).groups())
    return a * 10000 + b * 100 + c


def minipc(version):
    """Pacchetto con tvbox-deploy, salotto-ext e VERSION, firmato con la chiave in ~/.tvboxeight."""
    out = HERE / "build" / "TvBoxEight-minipc.tar.gz"
    out.parent.mkdir(exist_ok=True)
    root = HERE.parent
    with tarfile.open(out, "w:gz") as t:
        def add(name, data):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o755 if name.endswith(".sh") else 0o644
            t.addfile(info, io.BytesIO(data))
        add("VERSION", (version + "\n").encode())
        for top in ("tvbox-deploy", "salotto-ext"):
            for p in sorted((root / top).rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    data = p.read_bytes()
                    if p.suffix not in (".png", ".jpg"):
                        data = data.replace(b"\r\n", b"\n")  # su Linux gli a capo di Windows rompono gli script
                    add(p.relative_to(root).as_posix(), data)
    sig = Path(str(out) + ".sig")
    sig.unlink(missing_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(Path.home() / ".tvboxeight/aggiornamenti"),
                    "-n", "tvboxeight-minipc", str(out)], check=True)
    return out, sig


if len(sys.argv) != 2:
    sys.exit(__doc__)
version = re.search(r'versionName="([^"]+)"', (HERE / "AndroidManifest.xml").read_text(encoding="utf-8")).group(1)
ext = json.loads((HERE.parent / "salotto-ext/manifest.json").read_text(encoding="utf-8"))["version"]
if ext != version:
    sys.exit(f"Versioni diverse: app {version}, estensione {ext}. Rendile uguali.")
if sys.argv[1] == "--pacchetto":
    print("Pronto:", minipc(version)[0])
    sys.exit()
# Usa l'account del progetto solo per questi comandi, senza cambiare quello attivo in gh.
token = subprocess.run(["gh", "auth", "token", "-u", OWNER], check=True, capture_output=True, text=True).stdout.strip()
env = {**os.environ, "GH_TOKEN": token}
tags = json.loads(subprocess.run(["gh", "release", "list", "-R", REPO, "--json", "tagName"], check=True,
                                 capture_output=True, text=True, env=env).stdout)
old = [t["tagName"][1:] for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t["tagName"])]
if old and code(version) <= max(map(code, old)):
    sys.exit(f"La versione {version} non è più nuova di {max(old, key=code)}: aumenta versionName.")
subprocess.run([sys.executable, str(HERE / "build.py")], check=True)
pack, sig = minipc(version)  # dopo build.py, che svuota la cartella build
subprocess.run(["gh", "release", "create", f"v{version}", str(HERE / "build/TvBoxEight.apk"), str(pack), str(sig), "-R", REPO,
                "--title", f"TvBoxEight {version}", "--notes", sys.argv[1], "--latest"], check=True, env=env)
