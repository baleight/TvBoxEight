package it.tvboxeight;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.IOException;
import org.json.JSONException;
import org.json.JSONObject;

/** Collegamento automatico alla TV, invio di un link incollato, accesso al player e ai giochi. */
public class MainActivity extends Activity {
    static final int ACCENT = 0xFFFFB224, ON_ACCENT = 0xFF1A1200, BUTTON = 0xFF282C34, MUTED = 0xFFB4BAC6;
    private Tv tv;
    private TextView message;
    private volatile Thread connecting;
    static volatile boolean visible;
    private String target; // TV indicata dal QR, finché non è collegata
    private LinearLayout banner;
    private Release update;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        tv = new Tv(this);
        build();
        UpdateJob.schedule(this);
        if (state == null) readLink(getIntent().getData());
    }

    /** tvboxeight://abbina?a=indirizzo, aperto dalla pagina del QR. */
    private void readLink(Uri link) {
        if (link == null || !"tvboxeight".equals(link.getScheme())) return;
        String address = link.getQueryParameter("a");
        if (!Tv.homeAddress(address)) return;
        if (!tv.paired()) {
            target = address;
            return;
        }
        new AlertDialog.Builder(this)
            .setMessage("Questo telefono è già collegato a una TV. Vuoi collegarlo a quella del codice QR? Se è la stessa non cambia niente.")
            .setPositiveButton("Collega", (d, w) -> {
                target = address;
                connect();
            })
            .setNegativeButton("Annulla", null)
            .show();
    }

    @Override
    protected void onStart() {
        super.onStart();
        visible = true;
        if (tv.paired() != (findViewById(R_LINK) != null)) build();
        if (target != null || !tv.paired()) connect();
        if (update == null) checkUpdate();
    }

    @Override
    protected void onStop() {
        visible = false;
        connecting = null; // ferma la ricerca quando l'app non è in primo piano
        super.onStop();
    }

    private void checkUpdate() {
        new Thread(() -> {
            try {
                Release r = Updater.check(this);
                if (r != null) runOnUiThread(() -> {
                    update = r;
                    if (!isDestroyed()) showUpdate();
                });
            } catch (IOException e) {
                // senza internet si riprova alla prossima apertura
            }
        }).start();
    }

    private void showUpdate() {
        banner.removeAllViews();
        if (update == null) return;
        TextView info = label(banner, "È pronta la versione " + update.version + ".", 16);
        Button b = button("Aggiorna l'app", true);
        banner.addView(b, top(8));
        b.setOnClickListener(v -> {
            if (!Updater.allowed(this)) {
                info.setText("Attiva \"Consenti da questa origine\", torna qui e premi di nuovo. Serve solo la prima volta.");
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
                return;
            }
            b.setEnabled(false);
            info.setText("Scarico l'aggiornamento…");
            Release r = update;
            new Thread(() -> {
                String result;
                try {
                    Updater.install(this, r);
                    result = "Installo la versione " + r.version + "…";
                } catch (IOException | RuntimeException e) {
                    result = "Aggiornamento non riuscito: riprova.";
                }
                String text = result;
                runOnUiThread(() -> {
                    info.setText(text);
                    b.setEnabled(true);
                });
            }).start();
        });
    }

    private void connect() {
        String to = target;
        Thread t = new Thread(() -> {
            Thread me = Thread.currentThread();
            boolean ok = tv.connect(to, s -> runOnUiThread(() -> {
                if (connecting == me) message.setText(s);
            }), () -> connecting != me);
            if (ok) runOnUiThread(() -> {
                if (isDestroyed()) return;
                target = null;
                build();
                message.setText("Collegato alla TV.");
            });
        });
        connecting = t;
        t.start();
    }

    private static final int R_LINK = 1001;

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void build() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(24), dp(20), dp(24));
        ScrollView scroll = new ScrollView(this);
        scroll.setFitsSystemWindows(true);
        scroll.addView(box);

        TextView h = label(box, "TvBoxEight", 28);
        h.setTextColor(0xFFFFFFFF);
        banner = new LinearLayout(this);
        banner.setOrientation(LinearLayout.VERTICAL);
        box.addView(banner);
        showUpdate();
        message = new TextView(this);
        message.setTextSize(17);
        message.setPadding(0, dp(16), 0, dp(16));
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (tv.paired()) buildSend(box);
        else {
            message.setTextSize(20);
            box.addView(message);
        }
        setContentView(scroll);
    }

    private void buildSend(LinearLayout box) {
        Button remote = button("Telecomando", true);
        box.addView(remote, top(20));
        remote.setOnClickListener(v -> startActivity(new Intent(this, RemoteActivity.class)));
        Button games = button("Giochi", false);
        box.addView(games, top(12));
        games.setOnClickListener(v -> openGame(games));
        label(box, "Da un'altra app scegli TvBoxEight in \"Condividi\" o \"Apri con\", oppure incolla qui un link.", 16);
        EditText link = field(box, "Link del video", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        link.setId(R_LINK);
        Button play = button("Riproduci sulla TV", true);
        box.addView(play, top(16));
        play.setOnClickListener(v -> {
            String url = link.getText().toString().trim();
            if (url.isEmpty()) message.setText("Prima incolla il link di un video.");
            else startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url), this, PlayerActivity.class));
        });
        Button player = button("Apri il player", false);
        box.addView(player, top(12));
        player.setOnClickListener(v -> startActivity(new Intent(this, PlayerActivity.class)));
        box.addView(message);
        Button forget = button("Scollega questa TV", false);
        box.addView(forget, top(24));
        forget.setOnClickListener(v -> {
            tv.forget();
            target = null;
            build();
            connect();
        });
    }

    /** Entra nella partita aperta sulla TV: il telefono abbinato non ha bisogno di inquadrare il QR. */
    private void openGame(Button b) {
        b.setEnabled(false);
        message.setText("Cerco la partita sulla TV…");
        new Thread(() -> {
            String code = null, error;
            try {
                JSONObject r = tv.post("/gioco/codice", new JSONObject());
                if (r.optBoolean("ok")) code = r.optString("code");
                error = r.optString("error", "risposta della TV non valida");
                if (error.equals("non trovato")) error = "i giochi richiedono la versione 1.12.0 anche sul mini PC: va aggiornato";
            } catch (JSONException e) {
                error = "risposta della TV non valida";
            }
            String found = code, text = "Non riuscito: " + error + ".";
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                b.setEnabled(true);
                message.setText(found == null ? text : "");
                if (found != null) startActivity(new Intent(this, GameActivity.class)
                        .putExtra(GameActivity.ADDRESS, tv.address()).putExtra(GameActivity.CODE, found));
            });
        }).start();
    }

    private LinearLayout.LayoutParams top(int margin) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(margin);
        return p;
    }

    private TextView label(LinearLayout box, String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(MUTED);
        box.addView(t, top(8));
        return t;
    }

    private EditText field(LinearLayout box, String name, int type) {
        TextView l = label(box, name, 15);
        EditText e = new EditText(this);
        e.setId(View.generateViewId());
        l.setLabelFor(e.getId());
        e.setInputType(type);
        e.setSingleLine(true);
        e.setTextSize(18);
        e.setMinHeight(dp(52));
        box.addView(e, new LinearLayout.LayoutParams(-1, -2));
        return e;
    }

    private Button button(String s, boolean main) {
        return button(this, s, main);
    }

    static Button button(Context c, String s, boolean main) {
        float d = c.getResources().getDisplayMetrics().density;
        Button b = new Button(c);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(main ? 17 : 15);
        b.setMinHeight(Math.round(56 * d));
        b.setPadding(Math.round(4 * d), 0, Math.round(4 * d), 0);
        b.setTextColor(main ? ON_ACCENT : 0xFFFFFFFF);
        b.setBackgroundTintList(ColorStateList.valueOf(main ? ACCENT : BUTTON));
        return b;
    }
}
