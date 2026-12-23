"""Compila TvBoxEight.apk con il solo Android SDK (niente Gradle): python build.py
La chiave di firma sta fuori dal progetto, in ~/.tvboxeight: conservala, serve per gli aggiornamenti."""
import os, re, secrets, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SDK = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or sys.exit("Imposta ANDROID_HOME"))
BT, JAR = SDK / "build-tools/35.0.0", SDK / "platforms/android-35/android.jar"
WIN = os.name == "nt"
OUT = HERE / "build"
KEYS = Path.home() / ".tvboxeight"


def run(*a):
    subprocess.run([str(x) for x in a], check=True)


def java(jar, main, *a):
    run("java", "-cp", BT / "lib" / jar, main, *a)


VERSION = re.search(r'versionName="(\d{1,3})\.(\d{1,2})\.(\d{1,2})"', (HERE / "AndroidManifest.xml").read_text(encoding="utf-8"))
CODE = sum(int(n) * k for n, k in zip(VERSION.groups(), (10000, 100, 1)))  # come Release.code()
shutil.rmtree(OUT, ignore_errors=True)
(OUT / "classes").mkdir(parents=True)
exe = ".exe" if WIN else ""
run(BT / f"aapt2{exe}", "compile", "--dir", HERE / "res", "-o", OUT / "res.zip")
run(BT / f"aapt2{exe}", "link", "-I", JAR, "--manifest", HERE / "AndroidManifest.xml", "--version-code", CODE, "-o", OUT / "base.apk", OUT / "res.zip")
run("javac", "-Xlint:all,-options", "-encoding", "UTF-8", "--release", "17", "-cp", JAR, "-d", OUT / "classes",
    *sorted((HERE / "src").rglob("*.java")))
java("d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", "24", "--lib", JAR, "--output", OUT,
     *sorted((OUT / "classes").rglob("*.class")))
with zipfile.ZipFile(OUT / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
    z.write(OUT / "classes.dex", "classes.dex")
run(BT / f"zipalign{exe}", "-f", "4", OUT / "base.apk", OUT / "aligned.apk")
store, pw = KEYS / "android.keystore", KEYS / "android.pass"
if not store.exists():
    KEYS.mkdir(mode=0o700, exist_ok=True)
    pw.write_text(secrets.token_urlsafe(24))
    pw.chmod(0o600)
    run("keytool", "-genkeypair", "-keystore", store, "-storepass:file", pw, "-alias", "tvboxeight", "-keyalg", "RSA",
        "-keysize", "3072", "-validity", "10000", "-dname", "CN=TvBoxEight")
java("apksigner.jar", "com.android.apksigner.ApkSignerTool", "sign", "--ks", store, "--ks-pass", f"file:{pw}",
     "--out", OUT / "TvBoxEight.apk", OUT / "aligned.apk")
java("apksigner.jar", "com.android.apksigner.ApkSignerTool", "verify", OUT / "TvBoxEight.apk")
print("Pronto:", OUT / "TvBoxEight.apk")
