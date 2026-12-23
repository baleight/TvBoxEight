package it.tvboxeight;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Riceve un video da "Condividi" o "Apri con" e lo manda alla TV. */
public class SendActivity extends Activity {
    private static final Pattern LINK = Pattern.compile("https?://\\S+", Pattern.CASE_INSENSITIVE);
    private TextView text;
    private Button button;
    private volatile boolean stopped;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        int p = Math.round(22 * getResources().getDisplayMetrics().density);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(p, p, p, p / 2);
        text = new TextView(this);
        text.setTextSize(18);
        text.setText("Apro il video sulla TV…");
        button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setText("Chiudi");
        button.setOnClickListener(v -> finish());
        box.addView(text);
        box.addView(button);
        setContentView(box);
        // Dopo una rotazione o un ripristino non si invia due volte lo stesso video.
        if (state != null) {
            finish();
            return;
        }
        Intent intent = getIntent();
        Tv tv = new Tv(this);
        new Thread(() -> {
            String message;
            boolean ok = false;
            try {
                if (!tv.paired()) tv.connect(this::progress, () -> stopped);
                progress("Apro il video sulla TV…");
                JSONObject r = send(tv, intent);
                if (r.optBoolean("unpaired") && tv.connect(this::progress, () -> stopped)) {
                    progress("Apro il video sulla TV…");
                    r = send(tv, intent);
                }
                ok = r.optBoolean("ok");
                message = ok ? (r.optBoolean("loading") ? "Sta caricando: " : "In riproduzione: ") + r.optString("title")
                        : "Non riuscito: " + r.optString("error", "risposta non valida");
            } catch (IOException | SecurityException e) {
                message = "Non riuscito: non riesco a leggere il file";
            } catch (JSONException e) {
                message = "Non riuscito: risposta della TV non valida";
            }
            show(message, ok);
        }).start();
    }

    @Override
    protected void onDestroy() {
        stopped = true;
        super.onDestroy();
    }

    private void progress(String message) {
        runOnUiThread(() -> text.setText(message));
    }

    private void show(String message, boolean ok) {
        runOnUiThread(() -> {
            if (isFinishing() || isDestroyed()) return;
            text.setText(message);
            if (ok) text.postDelayed(this::finish, 2500);
        });
    }

    private JSONObject send(Tv tv, Intent i) throws IOException, JSONException {
        JSONObject body = new JSONObject();
        String title = i.getStringExtra("title");
        if (title == null) title = i.getStringExtra(Intent.EXTRA_TITLE);
        if (title != null) body.put("title", title);
        JSONObject headers = headers(i);
        if (headers.length() > 0) body.put("headers", headers);

        Uri uri = i.getData();
        if (Intent.ACTION_SEND.equals(i.getAction())) {
            CharSequence shared = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
            Matcher m = LINK.matcher(shared == null ? "" : shared);
            uri = m.find() ? Uri.parse(m.group()) : null;
        }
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
    private static JSONObject headers(Intent i) throws JSONException {
        JSONObject out = new JSONObject();
        String[] list = i.getStringArrayExtra("headers");
        for (int k = 0; list != null && k + 1 < list.length; k += 2) out.put(String.valueOf(list[k]), list[k + 1]);
        Bundle b = i.getBundleExtra("headers");
        if (b == null) b = i.getBundleExtra("android.media.intent.extra.HTTP_HEADERS");
        if (b != null) for (String k : b.keySet()) if (b.getString(k) != null) out.put(k, b.getString(k));
        return out;
    }
}
