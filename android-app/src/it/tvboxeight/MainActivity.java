package it.tvboxeight;

import android.app.Activity;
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

/** Collegamento automatico alla TV, invio di un link incollato e telecomando essenziale. */
public class MainActivity extends Activity {
    private static final int ACCENT = 0xFFFFB224, ON_ACCENT = 0xFF1A1200, BUTTON = 0xFF282C34, MUTED = 0xFFB4BAC6;
    private Tv tv;
    private TextView message;
    private volatile Thread connecting;
    static volatile boolean visible;
    private LinearLayout banner;
    private Release update;

    private interface Call {
        JSONObject run() throws JSONException;
    }

    private interface Done {
        void run(JSONObject r);
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        tv = new Tv(this);
        build();
        UpdateJob.schedule(this);
    }

    @Override
    protected void onStart() {
        super.onStart();
        visible = true;
        if (tv.paired() != (findViewById(R_LINK) != null)) build();
        if (!tv.paired()) connect();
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
        Thread t = new Thread(() -> {
            Thread me = Thread.currentThread();
            boolean ok = tv.connect(s -> runOnUiThread(() -> {
                if (connecting == me) message.setText(s);
            }), () -> connecting != me);
            if (ok) runOnUiThread(() -> {
                if (isDestroyed()) return;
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
        label(box, "Da un'altra app scegli TvBoxEight in \"Condividi\" o \"Apri con\", oppure incolla qui un link.", 16);
        EditText link = field(box, "Link del video", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        link.setId(R_LINK);
        Button play = button("Riproduci sulla TV", true);
        box.addView(play, top(16));
        play.setOnClickListener(v -> call(play, "Apro il video sulla TV…",
                () -> tv.post("/riproduci", new JSONObject().put("url", link.getText().toString().trim())),
                r -> message.setText((r.optBoolean("loading") ? "Sta caricando: " : "In riproduzione: ") + r.optString("title"))));
        LinearLayout row = new LinearLayout(this);
        String[][] ops = {{"-10 s", "indietro"}, {"Pausa", "pausa"}, {"+10 s", "avanti"}, {"Chiudi", "stop"}};
        for (String[] op : ops) {
            Button b = button(op[0], false);
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(56), 1);
            p.setMargins(dp(3), 0, dp(3), 0);
            row.addView(b, p);
            b.setOnClickListener(v -> call(b, "", () -> tv.post("/comando", new JSONObject().put("op", op[1])), r -> { }));
        }
        box.addView(row, top(20));
        box.addView(message);
        Button forget = button("Scollega questa TV", false);
        box.addView(forget, top(24));
        forget.setOnClickListener(v -> {
            tv.forget();
            build();
            connect();
        });
    }

    private void call(Button b, String waiting, Call what, Done done) {
        b.setEnabled(false);
        message.setText(waiting);
        new Thread(() -> {
            JSONObject r;
            try {
                r = what.run();
            } catch (JSONException e) {
                r = new JSONObject();
            }
            JSONObject result = r;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                b.setEnabled(true);
                if (result.optBoolean("ok")) {
                    done.run(result);
                    return;
                }
                if (result.optBoolean("unpaired")) {
                    tv.forget();
                    build();
                    connect();
                    return;
                }
                message.setText("Non riuscito: " + result.optString("error", "risposta della TV non valida"));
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
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(main ? 17 : 15);
        b.setMinHeight(dp(56));
        b.setPadding(dp(4), 0, dp(4), 0);
        b.setTextColor(main ? ON_ACCENT : 0xFFFFFFFF);
        b.setBackgroundTintList(ColorStateList.valueOf(main ? ACCENT : BUTTON));
        return b;
    }
}
