package it.tvboxeight;

import android.app.Activity;
import android.content.Intent;
import android.content.res.Configuration;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Riceve un video da "Condividi" o "Apri con", lo apre sulla TV e ne comanda la riproduzione.
 * L'anteprima è lo stesso video aperto anche sul telefono, senza audio, tenuto al passo con la TV.
 * Mentre si sposta il cursore si muove solo l'anteprima; la TV salta quando si lascia.
 */
public class PlayerActivity extends Activity implements SurfaceHolder.Callback {
    private static final Pattern LINK = Pattern.compile("https?://\\S+", Pattern.CASE_INSENSITIVE);
    private static final String UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36";
    private static final int DRIFT = 3000, SETTLE = 8000; // ms

    /** Video mandato alla TV da questo telefono. */
    private static final class Video {
        final String id, url;
        final Map<String, String> headers;

        Video(String id, String url, Map<String, String> headers) {
            this.id = id;
            this.url = url;
            this.headers = headers;
        }
    }

    private static Video last; // resta anche se si chiude la schermata e poi si riapre

    private final ExecutorService commands = Executors.newSingleThreadExecutor();
    private Tv tv;
    private FrameLayout frame;
    private SurfaceView screen;
    private TextView note, title, position, length, message;
    private SeekBar bar;
    private Button pause;
    private Button[] controls;
    private volatile int opening;    // cambia a ogni video aperto: ferma il lavoro di quello prima
    private volatile Thread polling;
    private volatile int seeks;      // cambia a ogni salto: scarta gli stati letti prima
    private boolean busy, dragging;

    private MediaPlayer preview;
    private boolean surface, prepared, seeking, failed;
    private int wanted = -1;         // ms, salto da fare appena finisce quello in corso
    private long lastSeek;
    private int retries;
    private float ratio = 16f / 9;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        tv = new Tv(this);
        build();
        // Dopo un ripristino o dalle app recenti non si invia due volte lo stesso video.
        boolean again = (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0;
        if (state == null && !again) open(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        open(intent);
    }

    @Override
    protected void onStart() {
        super.onStart();
        Thread t = new Thread(this::poll);
        polling = t;
        t.start();
    }

    @Override
    protected void onStop() {
        polling = null;
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        opening++;
        commands.shutdown();
        closePreview();
        super.onDestroy();
    }

    // ---- apertura sulla TV

    private void open(Intent intent) {
        if (intent.getAction() == null) return; // aperto dal menu dell'app: solo comandi
        int me = ++opening;
        busy = true;
        last = null;
        closePreview();
        failed = false;
        retries = 0;
        title.setText("");
        enable(false);
        show(me, "Apro il video sulla TV…");
        hint("L'anteprima arriva appena parte la TV");
        new Thread(() -> {
            String error;
            Video video = null;
            try {
                if (!tv.paired()) tv.connect(s -> show(me, s), () -> opening != me);
                if (opening != me) return;
                show(me, "Apro il video sulla TV…");
                Map<String, String> headers = headers(intent);
                JSONObject r = send(intent, headers);
                if (r.optBoolean("unpaired") && tv.connect(s -> show(me, s), () -> opening != me)) {
                    show(me, "Apro il video sulla TV…");
                    r = send(intent, headers);
                }
                error = r.optBoolean("ok") ? null : r.optString("error", "risposta non valida");
                if (error == null) {
                    String path = r.optString("preview");
                    String url = path.isEmpty() ? String.valueOf(link(intent)) : tv.url(path);
                    if (!headers.containsKey("User-Agent")) headers.put("User-Agent", UA);
                    // Un file mandato a un mini PC non aggiornato non ha un indirizzo per l'anteprima.
                    video = new Video(r.optString("id"), url.startsWith("content:") ? null : url, headers);
                }
            } catch (IOException | SecurityException e) {
                error = "non riesco a leggere il file";
            } catch (JSONException e) {
                error = "risposta della TV non valida";
            }
            String problem = error;
            Video ready = video;
            runOnUiThread(() -> {
                if (opening != me) return;
                busy = false;
                message.setText(problem == null ? "" : "Non riuscito: " + problem);
                hint("");
                last = ready;
                openPreview();
            });
        }).start();
    }

    private void show(int me, String text) {
        runOnUiThread(() -> {
            if (opening == me) message.setText(text);
        });
    }

    private static Uri link(Intent i) {
        if (!Intent.ACTION_SEND.equals(i.getAction())) return i.getData();
        CharSequence shared = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
        Matcher m = LINK.matcher(shared == null ? "" : shared);
        return m.find() ? Uri.parse(m.group()) : null;
    }

    private JSONObject send(Intent i, Map<String, String> headers) throws IOException, JSONException {
        JSONObject body = new JSONObject();
        String name = i.getStringExtra("title");
        if (name == null) name = i.getStringExtra(Intent.EXTRA_TITLE);
        if (name != null) body.put("title", name);
        if (!headers.isEmpty()) body.put("headers", new JSONObject(headers));

        Uri uri = link(i);
        if (uri == null) return new JSONObject().put("ok", false).put("error", "non c'è nessun link");
        if (!"content".equals(uri.getScheme())) return tv.post("/riproduci", body.put("url", uri.toString()));

        // File temporaneo di un'altra app (es. pc_video.m3u8): si manda il testo della playlist.
        String playlist;
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) throw new IOException();
            byte[] start = new byte[16];
            int n = Math.max(0, in.read(start));
            String head = new String(start, 0, n, StandardCharsets.UTF_8);
            if (!head.contains("#EXT")) {
                return new JSONObject().put("ok", false).put("error", "è un file salvato sul telefono, non un link");
            }
            byte[] rest = Tv.read(in, 1500 << 10);
            byte[] all = Arrays.copyOf(start, n + rest.length);
            System.arraycopy(rest, 0, all, n, rest.length);
            playlist = new String(all, StandardCharsets.UTF_8);
        }
        return tv.post("/file", body.put("playlist", playlist));
    }

    /** Intestazioni richieste da alcuni siti, nei due modi usati dalle app: elenco "headers" o Bundle. */
    private static Map<String, String> headers(Intent i) {
        Map<String, String> out = new HashMap<>();
        String[] list = i.getStringArrayExtra("headers");
        for (int k = 0; list != null && k + 1 < list.length; k += 2) {
            if (list[k] != null && list[k + 1] != null) out.put(list[k], list[k + 1]);
        }
        Bundle b = i.getBundleExtra("headers");
        if (b == null) b = i.getBundleExtra("android.media.intent.extra.HTTP_HEADERS");
        if (b != null) for (String k : b.keySet()) if (b.getString(k) != null) out.put(k, b.getString(k));
        // "user-agent" e "User-Agent" sono la stessa intestazione.
        String agent = null;
        for (Iterator<Map.Entry<String, String>> it = out.entrySet().iterator(); it.hasNext(); ) {
            Map.Entry<String, String> e = it.next();
            if (!"User-Agent".equalsIgnoreCase(e.getKey())) continue;
            agent = e.getValue();
            it.remove();
        }
        if (agent != null) out.put("User-Agent", agent);
        return out;
    }

    // ---- stato e comandi della TV

    private void poll() {
        Thread me = Thread.currentThread();
        while (polling == me) {
            int before = seeks;
            JSONObject s = tv.paired() ? tv.get("/stato") : null;
            runOnUiThread(() -> {
                if (polling == me && before == seeks && !busy && !dragging) update(s);
            });
            try {
                Thread.sleep(1000);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    private void update(JSONObject s) {
        if (s == null || !s.optBoolean("ok")) {
            enable(false);
            title.setText("La TV non risponde");
            follow(-1, true);
            return;
        }
        boolean playing = s.optBoolean("playing");
        enable(playing);
        if (!playing) {
            title.setText("Nessun video sulla TV");
            times(0, 0);
            closePreview();
            return;
        }
        title.setText(s.optString("title"));
        double pos = s.optDouble("pos", 0), duration = s.optDouble("duration", 0);
        boolean paused = s.optBoolean("paused");
        pause.setText(paused ? "Riprendi" : "Pausa");
        times((int) pos, (int) duration);
        bar.setEnabled(duration >= 1);
        // Un mini PC non aggiornato non manda "id": si considera che il video sia l'ultimo inviato.
        if (last == null || !s.optString("id", last.id).equals(last.id)) {
            closePreview();
            hint("Anteprima solo per i video mandati da qui");
            return;
        }
        if (preview == null) openPreview();
        follow(s.isNull("pos") || duration < 1 ? -1 : (int) (pos * 1000), paused);
    }

    private void times(int pos, int duration) {
        bar.setMax(Math.max(duration, 1));
        bar.setKeyProgressIncrement(10); // dopo setMax, che lo cambia
        bar.setProgress(Math.min(pos, duration));
        position.setText(clock(pos));
        length.setText(duration > 0 ? clock(duration) : "");
    }

    static String clock(int s) {
        return s >= 3600 ? String.format(Locale.ROOT, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60)
                : String.format(Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }

    private void command(String op, int pos) {
        if (commands.isShutdown()) return;
        seeks++;
        commands.execute(() -> {
            JSONObject r;
            try {
                JSONObject body = new JSONObject().put("op", op);
                if (op.equals("vai")) body.put("pos", pos);
                r = tv.post("/comando", body);
            } catch (JSONException e) {
                r = new JSONObject();
            }
            JSONObject result = r;
            runOnUiThread(() -> {
                seeks++;
                if (isDestroyed()) return;
                String error = result.optString("error", "risposta della TV non valida");
                if (error.equals("comando sconosciuto")) error = "il mini PC va aggiornato";
                message.setText(result.optBoolean("ok") ? "" : "Non riuscito: " + error);
                if (op.equals("stop") && result.optBoolean("ok")) finish();
            });
        });
    }

    /** Il cursore è stato lasciato: la TV va in quel punto. */
    private void go(int seconds) {
        position.setText(clock(seconds));
        seekPreview(seconds * 1000);
        command("vai", seconds);
    }

    private void enable(boolean on) {
        for (Button b : controls) b.setEnabled(on);
        bar.setEnabled(on);
    }

    // ---- anteprima sul telefono

    private void openPreview() {
        if (last == null || !surface || preview != null || failed) return;
        if (last.url == null) {
            noPreview();
            return;
        }
        hint("Carico l'anteprima…");
        MediaPlayer p = new MediaPlayer();
        preview = p;
        p.setOnPreparedListener(x -> {
            if (preview != p) return;
            prepared = true;
            hint("");
            if (wanted >= 0) seekPreview(wanted);
        });
        p.setOnVideoSizeChangedListener((x, w, h) -> {
            if (preview != p || w <= 0 || h <= 0) return;
            ratio = (float) w / h;
            resize();
        });
        p.setOnSeekCompleteListener(x -> {
            if (preview != p) return;
            seeking = false;
            lastSeek = SystemClock.elapsedRealtime();
            if (wanted >= 0) seekPreview(wanted);
        });
        p.setOnErrorListener((x, what, extra) -> {
            if (preview != p) return true;
            // Se stava funzionando si riapre: lo fa update() al prossimo stato della TV.
            if (prepared && retries++ < 3) closePreview();
            else noPreview();
            return true;
        });
        try {
            p.setDisplay(screen.getHolder());
            p.setVolume(0, 0);
            p.setDataSource(this, Uri.parse(last.url), last.headers);
            p.prepareAsync();
        } catch (IOException | RuntimeException e) {
            noPreview();
        }
    }

    /** Avviso sopra l'anteprima, che intanto si scurisce. */
    private void hint(String text) {
        note.setText(text);
        note.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void noPreview() {
        closePreview();
        failed = true;
        hint("Anteprima non disponibile per questo video.\nIl cursore funziona lo stesso.");
    }

    private void closePreview() {
        MediaPlayer p = preview;
        preview = null;
        prepared = seeking = false;
        wanted = -1;
        if (p != null) new Thread(p::release).start(); // può aspettare la rete
    }

    /** Un salto alla volta: mentre si trascina conta solo l'ultimo punto. */
    private void seekPreview(int ms) {
        wanted = ms;
        if (!prepared || seeking) return;
        wanted = -1;
        seeking = true;
        // Durante il trascinamento conta la rapidità, dopo la precisione.
        if (Build.VERSION.SDK_INT >= 26) preview.seekTo(ms, dragging ? MediaPlayer.SEEK_CLOSEST_SYNC : MediaPlayer.SEEK_CLOSEST);
        else preview.seekTo(ms);
    }

    /** Tiene l'anteprima al passo con la TV; ms negativo = posizione sconosciuta. */
    private void follow(int ms, boolean paused) {
        if (!prepared) return;
        if (paused && preview.isPlaying()) preview.pause();
        if (!paused && !preview.isPlaying()) preview.start();
        boolean settled = SystemClock.elapsedRealtime() - lastSeek > SETTLE;
        if (ms >= 0 && !seeking && settled && Math.abs(preview.getCurrentPosition() - ms) > DRIFT) seekPreview(ms);
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surface = true;
        if (!busy) openPreview();
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surface = false;
        closePreview();
    }

    // ---- aspetto

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    /** Larghezza piena, ma al massimo metà schermo in altezza: i comandi restano visibili. */
    private void resize() {
        int w = getResources().getDisplayMetrics().widthPixels, max = getResources().getDisplayMetrics().heightPixels / 2;
        int h = Math.min(Math.round(w / ratio), max);
        screen.setLayoutParams(new FrameLayout.LayoutParams(Math.min(w, Math.round(h * ratio)), h, Gravity.CENTER));
        frame.setLayoutParams(new LinearLayout.LayoutParams(-1, h));
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        resize();
    }

    private TextView text(int size, int color) {
        TextView t = new TextView(this);
        t.setTextSize(size);
        t.setTextColor(color);
        return t;
    }

    private void build() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        ScrollView scroll = new ScrollView(this);
        scroll.setFitsSystemWindows(true);
        scroll.addView(page);

        frame = new FrameLayout(this);
        frame.setBackgroundColor(0xFF000000);
        screen = new SurfaceView(this);
        screen.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        screen.getHolder().addCallback(this);
        frame.addView(screen);
        note = text(15, 0xFFFFFFFF);
        note.setGravity(Gravity.CENTER);
        note.setBackgroundColor(0xC0000000);
        hint("");
        frame.addView(note, new FrameLayout.LayoutParams(-1, -1));
        page.addView(frame);

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(16), dp(20), dp(24));
        page.addView(box);
        title = text(19, 0xFFFFFFFF);
        title.setMaxLines(2);
        box.addView(title);

        bar = new SeekBar(this);
        bar.setContentDescription("Punto del video sulla TV");
        bar.setMinimumHeight(dp(48));
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar b, int value, boolean user) {
                if (!user) return;
                position.setText(clock(value));
                if (dragging) seekPreview(value * 1000);
                else go(value); // tastiera o lettore dello schermo
            }

            @Override
            public void onStartTrackingTouch(SeekBar b) {
                dragging = true;
                if (prepared && preview.isPlaying()) preview.pause();
            }

            @Override
            public void onStopTrackingTouch(SeekBar b) {
                dragging = false;
                go(b.getProgress());
            }
        });
        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(-1, -2);
        wide.topMargin = dp(12);
        box.addView(bar, wide);
        LinearLayout clocks = new LinearLayout(this);
        position = text(15, MainActivity.MUTED);
        length = text(15, MainActivity.MUTED);
        clocks.addView(position, new LinearLayout.LayoutParams(0, -2, 1));
        clocks.addView(length);
        box.addView(clocks);

        LinearLayout row = new LinearLayout(this);
        pause = MainActivity.button(this, "Pausa", true);
        Button back = MainActivity.button(this, "-10 s", false), ahead = MainActivity.button(this, "+10 s", false);
        Button stop = MainActivity.button(this, "Chiudi il video sulla TV", false);
        controls = new Button[] {back, pause, ahead, stop};
        for (Button b : new Button[] {back, pause, ahead}) {
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(60), 1);
            p.setMargins(dp(3), 0, dp(3), 0);
            row.addView(b, p);
        }
        back.setOnClickListener(v -> command("indietro", 0));
        ahead.setOnClickListener(v -> command("avanti", 0));
        pause.setOnClickListener(v -> command("pausa", 0));
        stop.setOnClickListener(v -> command("stop", 0));
        LinearLayout.LayoutParams rowTop = new LinearLayout.LayoutParams(-1, -2);
        rowTop.topMargin = dp(16);
        box.addView(row, rowTop);
        LinearLayout.LayoutParams stopTop = new LinearLayout.LayoutParams(-1, -2);
        stopTop.topMargin = dp(12);
        box.addView(stop, stopTop);

        Button remote = MainActivity.button(this, "Telecomando", false);
        remote.setOnClickListener(v -> startActivity(new Intent(this, RemoteActivity.class)));
        LinearLayout.LayoutParams remoteTop = new LinearLayout.LayoutParams(-1, -2);
        remoteTop.topMargin = dp(12);
        box.addView(remote, remoteTop);

        message = text(17, 0xFFFFFFFF);
        message.setPadding(0, dp(16), 0, 0);
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        box.addView(message);
        enable(false);
        resize();
        setContentView(scroll);
    }
}
