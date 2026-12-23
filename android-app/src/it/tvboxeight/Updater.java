package it.tvboxeight;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import org.json.JSONException;

/**
 * Aggiornamenti dell'app da GitHub. Tre controlli prima di installare: scaricata in https dal nostro
 * repository, impronta SHA-256 uguale a quella dichiarata, stesso pacchetto con versione più alta.
 * Il quarto lo fa Android: rifiuta un aggiornamento non firmato con la stessa chiave.
 */
final class Updater {
    private static final int MAX_BYTES = 50 << 20;

    private Updater() { }

    /** Versione nuova disponibile, o null. Va chiamato fuori dal thread principale. */
    static Release check(Context c) throws IOException {
        HttpURLConnection h = open("https://api.github.com/repos/" + Release.REPO + "/releases/latest");
        try {
            h.setRequestProperty("Accept", "application/vnd.github+json");
            if (h.getResponseCode() != 200) return null; // 404: ancora nessuna versione pubblicata
            try (InputStream in = h.getInputStream()) {
                return Release.newer(new String(Tv.read(in, 1 << 20), StandardCharsets.UTF_8), installed(c).versionName);
            }
        } catch (JSONException e) {
            throw new IOException(e);
        } finally {
            h.disconnect();
        }
    }

    static boolean allowed(Context c) {
        return Build.VERSION.SDK_INT < 26 || c.getPackageManager().canRequestPackageInstalls();
    }

    /** Android 12+ aggiorna senza chiedere, ma solo un'app che si è già aggiornata da sola una volta. */
    static boolean silent(Context c) {
        if (Build.VERSION.SDK_INT < 31 || !allowed(c)) return false;
        try {
            return c.getPackageName().equals(
                    c.getPackageManager().getInstallSourceInfo(c.getPackageName()).getInstallingPackageName());
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    /** Scarica, verifica e consegna ad Android; l'esito arriva a UpdateReceiver. */
    static void install(Context c, Release r) throws IOException {
        File apk = new File(c.getCacheDir(), "aggiornamento.apk");
        try {
            download(r, apk);
            PackageInfo info = c.getPackageManager().getPackageArchiveInfo(apk.getPath(), 0);
            if (info == null || !c.getPackageName().equals(info.packageName) || info.versionCode <= installed(c).versionCode) {
                throw new IOException("app scaricata non valida");
            }
            commit(c, apk);
        } finally {
            apk.delete();
        }
    }

    private static void download(Release r, File to) throws IOException {
        HttpURLConnection h = open(r.url);
        try (InputStream in = h.getInputStream(); OutputStream out = new FileOutputStream(to)) {
            MessageDigest sha = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[65536];
            int n, total = 0;
            while ((n = in.read(buf)) > 0) {
                if ((total += n) > MAX_BYTES) throw new IOException("file troppo grande");
                sha.update(buf, 0, n);
                out.write(buf, 0, n);
            }
            if (!Tv.hex(sha.digest()).equals(r.sha256)) throw new IOException("impronta del file non corretta");
        } catch (GeneralSecurityException e) {
            throw new IOException(e);
        } finally {
            h.disconnect();
        }
    }

    private static void commit(Context c, File apk) throws IOException {
        PackageInstaller installer = c.getPackageManager().getPackageInstaller();
        for (PackageInstaller.SessionInfo old : installer.getMySessions()) installer.abandonSession(old.getSessionId());
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        p.setSize(apk.length());
        if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = installer.createSession(p);
        try (PackageInstaller.Session s = installer.openSession(id)) {
            try (InputStream in = new FileInputStream(apk); OutputStream out = s.openWrite("app", 0, apk.length())) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                s.fsync(out);
            }
            // Mutabile perché Android ci scrive l'esito; l'Intent è esplicito e il ricevitore non è pubblico.
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            s.commit(PendingIntent.getBroadcast(c, id, new Intent(c, UpdateReceiver.class), flags).getIntentSender());
        } catch (IOException | RuntimeException e) {
            installer.abandonSession(id);
            throw e;
        }
    }

    private static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(10000);
        h.setReadTimeout(20000);
        h.setRequestProperty("User-Agent", "TvBoxEight");
        return h;
    }

    static PackageInfo installed(Context c) throws IOException {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException e) {
            throw new IOException(e);
        }
    }
}
