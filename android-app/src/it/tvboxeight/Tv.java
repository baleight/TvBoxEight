package it.tvboxeight;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONException;
import org.json.JSONObject;

/** Trova il mini PC sul Wi-Fi e gli parla. I metodi di rete vanno chiamati fuori dal thread principale. */
class Tv {
    static final int PORT = 7790;
    private static final String WIFI = "(wlan|swlan|ap|eth)\\d.*";
    private final SharedPreferences prefs;

    /** TV trovata: proven = è quella a cui questo telefono è abbinato; ready = accetta un nuovo telefono. */
    private static final class Found {
        final String address;
        final boolean proven, ready;

        Found(String address, boolean proven, boolean ready) {
            this.address = address;
            this.proven = proven;
            this.ready = ready;
        }
    }

    Tv(Context c) {
        prefs = c.getSharedPreferences("tv", Context.MODE_PRIVATE);
    }

    boolean paired() {
        return prefs.contains("token");
    }

    void forget() {
        prefs.edit().remove("token").apply();
    }

    /** Indirizzo ammesso da un link di abbinamento: solo la rete di casa, perché il link può venire da chiunque. */
    static boolean homeAddress(String a) {
        return a != null && (a.equals("tvbox.local") || a.matches("(10(\\.\\d{1,3}){3}|(192\\.168|169\\.254|172\\.(1[6-9]|2\\d|3[01]))(\\.\\d{1,3}){2})"));
    }

    /** Cerca la TV e si abbina appena sulla TV è aperto "Invia dal telefono". Riprova finché non è fermato. */
    boolean connect(Consumer<String> progress, BooleanSupplier stopped) {
        return connect(null, progress, stopped);
    }

    /** Come sopra; con target (dal QR) si collega a quella TV, anche se il telefono era abbinato a un'altra. */
    boolean connect(String target, Consumer<String> progress, BooleanSupplier stopped) {
        progress.accept("Cerco la TV sul Wi-Fi…");
        while (!stopped.getAsBoolean()) {
            Found f = target == null ? find() : who(target, 3000);
            while (f != null && !stopped.getAsBoolean()) {
                if (f.proven) prefs.edit().putString("address", f.address).apply();
                if (f.proven || f.ready && pair(f.address)) return true;
                progress.accept("TV trovata.\n\nSulla TV apri il menu e premi \"Invia dal telefono\": mi collego da solo.");
                if (!pause()) return false;
                f = who(f.address, 3000);
            }
            if (stopped.getAsBoolean()) break;
            progress.accept("Non trovo ancora la TV, continuo a cercare.\n\nControlla che sia accesa e che il telefono usi il Wi-Fi di casa.");
            if (!pause()) return false;
        }
        return false;
    }

    JSONObject post(String path, JSONObject body) throws JSONException {
        Found f = find();
        if (f == null) f = wake();
        if (f == null) return error("non trovo la TV: controlla che sia accesa e che il telefono usi il Wi-Fi di casa");
        if (!f.proven) return error("telefono non collegato alla TV").put("unpaired", true);
        prefs.edit().putString("address", f.address).apply();
        JSONObject r = request(f.address, path, body, prefs.getString("token", null), 45000);
        return r != null ? r : error("la TV non risponde");
    }

    /** TV già riconosciuta: manda molti messaggi di fila senza ripetere il controllo ogni volta. */
    final class Link {
        private final String address;

        private Link(String address) {
            this.address = address;
        }

        /** null se la TV non risponde: serve un nuovo link(). */
        JSONObject post(String path, JSONObject body) {
            return request(address, path, body, prefs.getString("token", null), 6000);
        }
    }

    /** Trova la TV, se serve la risveglia. null se non c'è o se il telefono non è abbinato. */
    Link link() {
        if (!paired()) return null;
        Found f = find();
        if (f == null) f = wake();
        if (f == null || !f.proven) return null;
        prefs.edit().putString("address", f.address).apply();
        return new Link(f.address);
    }

    /** Lettura rapida, da ripetere spesso: non cerca né risveglia la TV. null se non risponde. */
    JSONObject get(String path) {
        String last = prefs.getString("address", null);
        Found f = last == null ? null : who(last, 2000);
        return f == null || !f.proven ? null : request(last, path, null, prefs.getString("token", null), 4000);
    }

    /** Ultimo indirizzo a cui la TV ha risposto. */
    String address() {
        return prefs.getString("address", "tvbox.local");
    }

    /** Indirizzo completo di una risorsa della TV. */
    String url(String path) {
        return "http://" + address() + ":" + PORT + path;
    }

    private boolean pair(String address) {
        try {
            JSONObject r = request(address, "/abbina", new JSONObject().put("name", Build.MANUFACTURER + " " + Build.MODEL), null, 6000);
            if (r == null || !r.optBoolean("ok")) return false;
            // il mac è della TV di prima: quello nuovo arriva alla prossima ricerca
            prefs.edit().putString("address", address).putString("token", r.getString("token")).remove("mac").apply();
            return true;
        } catch (JSONException e) {
            return false;
        }
    }

    /** TV a riposo: la risveglia con Wake-on-LAN e aspetta che risponda (circa mezzo minuto). */
    private Found wake() {
        String last = prefs.getString("address", null);
        byte[] packet = magic(prefs.getString("mac", ""));
        if (packet == null || last == null) return null;
        for (int i = 0; i < 9; i++) {
            try (DatagramSocket s = new DatagramSocket()) {
                s.setBroadcast(true);
                for (InetAddress a : broadcasts()) s.send(new DatagramPacket(packet, packet.length, a, 9));
            } catch (IOException e) {
                // si riprova al giro dopo
            }
            if (!pause()) return null;
            Found f = who(last, 1500);
            if (f != null && f.proven) return f;
        }
        return find(); // risvegliata con un altro indirizzo?
    }

    /** Pacchetto di risveglio: 6 byte FF e 16 volte l'indirizzo della scheda; null se non è valido. */
    static byte[] magic(String mac) {
        if (mac == null || !mac.matches("([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")) return null;
        byte[] p = new byte[102];
        String[] b = mac.split(":");
        for (int i = 0; i < p.length; i++) p[i] = i < 6 ? (byte) 0xFF : (byte) Integer.parseInt(b[i % 6], 16);
        return p;
    }

    /** Solo la rete Wi-Fi: il pacchetto non deve uscire dalla rete mobile. */
    List<InetAddress> broadcasts() throws IOException {
        List<InetAddress> out = new ArrayList<>();
        for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
            if (!n.isUp() || !n.getName().matches(WIFI)) continue;
            for (InterfaceAddress ia : n.getInterfaceAddresses()) if (ia.getBroadcast() != null) out.add(ia.getBroadcast());
        }
        return out;
    }

    // ---- ricerca

    /** Prima l'ultimo indirizzo usato; se è cambiato, tvbox.local e tutti gli indirizzi del Wi-Fi insieme. */
    private Found find() {
        String last = prefs.getString("address", null);
        Found other = last == null ? null : who(last, 2000);
        if (other != null && (other.proven || !paired())) return other;
        List<String> all = new ArrayList<>(hosts());
        all.add("tvbox.local");
        ExecutorService pool = Executors.newFixedThreadPool(64);
        try {
            ExecutorCompletionService<Found> answers = new ExecutorCompletionService<>(pool);
            for (String a : all) answers.submit(() -> who(a, 800));
            long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(8);
            for (int i = 0; i < all.size(); i++) {
                Future<Found> done = answers.poll(end - System.nanoTime(), TimeUnit.NANOSECONDS);
                if (done == null) break;
                Found f = done.get();
                if (f == null) continue;
                if (f.proven || !paired()) return f;
                other = f;
            }
        } catch (InterruptedException | ExecutionException e) {
            // si usa quello che si è trovato fin qui
        } finally {
            pool.shutdownNow();
        }
        return other;
    }

    /** I vicini di rete (blocco /24) sul Wi-Fi; mai la rete mobile o una VPN. */
    List<String> hosts() {
        List<String> out = new ArrayList<>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || !n.getName().matches(WIFI)) continue;
                for (InterfaceAddress ia : n.getInterfaceAddresses()) {
                    if (!(ia.getAddress() instanceof Inet4Address) || !ia.getAddress().isSiteLocalAddress()) continue;
                    String own = ia.getAddress().getHostAddress();
                    String net = own.substring(0, own.lastIndexOf('.') + 1);
                    for (int i = 1; i < 255; i++) if (!own.equals(net + i)) out.add(net + i);
                }
            }
        } catch (SocketException e) {
            // nessuna rete: resta tvbox.local
        }
        return out;
    }

    /** Chiede "sei la TV?". Se siamo abbinati pretende la prova: il segreto va solo alla TV giusta. */
    private Found who(String address, int timeout) {
        try {
            byte[] random = new byte[16];
            new SecureRandom().nextBytes(random);
            String nonce = hex(random), token = prefs.getString("token", null);
            String key = token == null ? "" : sha256(token);
            String id = token == null ? "" : sha256(key).substring(0, 16);
            JSONObject r = request(address, "/chi?n=" + nonce + "&id=" + id, null, null, timeout);
            if (r == null || !"TvBoxEight".equals(r.optString("app"))) return null;
            boolean proven = false;
            if (token != null) {
                Mac mac = Mac.getInstance("HmacSHA256");
                mac.init(new SecretKeySpec(key.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
                proven = hex(mac.doFinal(nonce.getBytes(StandardCharsets.UTF_8))).equals(r.optString("proof"));
                String card = r.optString("mac");
                if (proven && magic(card) != null) prefs.edit().putString("mac", card).apply();
            }
            return new Found(address, proven, r.optBoolean("ready"));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    // ---- http

    /** body null = GET. Ritorna null se la TV non risponde o non risponde in JSON. */
    private static JSONObject request(String address, String path, JSONObject body, String token, int timeout) {
        HttpURLConnection c = null;
        boolean reuse = false; // letta tutta la risposta, la connessione serve per la richiesta dopo
        try {
            c = (HttpURLConnection) new URL("http", address, PORT, path).openConnection();
            c.setConnectTimeout(Math.min(timeout, 6000));
            c.setReadTimeout(Math.max(timeout, 2000));
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            if (token != null) c.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                c.setRequestMethod("POST");
                c.setRequestProperty("Content-Type", "application/json");
                c.setRequestProperty("X-TvBox", "1");
                byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(data.length);
                try (OutputStream o = c.getOutputStream()) {
                    o.write(data);
                }
            }
            int status = c.getResponseCode();
            try (InputStream in = status < 400 ? c.getInputStream() : c.getErrorStream()) {
                String text = new String(read(in, 64 << 10), StandardCharsets.UTF_8);
                reuse = true;
                return new JSONObject(text);
            }
        } catch (IOException | JSONException e) {
            return null;
        } finally {
            if (c != null && !reuse) c.disconnect();
        }
    }

    private static JSONObject error(String text) throws JSONException {
        return new JSONObject().put("ok", false).put("error", text);
    }

    private static boolean pause() {
        try {
            Thread.sleep(2000);
            return true;
        } catch (InterruptedException e) {
            return false;
        }
    }

    private static String sha256(String s) throws GeneralSecurityException {
        return hex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));
    }

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x));
        return s.toString();
    }

    /** Legge al massimo max byte; oltre, errore. */
    static byte[] read(InputStream in, int max) throws IOException {
        if (in == null) return new byte[0];
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) {
            if (out.size() + n > max) throw new IOException("troppo grande");
            out.write(buf, 0, n);
        }
        return out.toByteArray();
    }
}
