package it.tvboxeight;

import android.app.Activity;
import android.content.res.Configuration;
import android.graphics.Rect;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayDeque;
import java.util.Collections;
import org.json.JSONException;
import org.json.JSONObject;

/** Telecomando del mini PC: touchpad per il cursore, frecce per passare da un video all'altro, volume. */
public class RemoteActivity extends Activity {
    private static final float SPEED = 1.6f;  // punti sulla TV per ogni dp del dito
    private static final int NOTCH = 24;      // dp di due dita per uno scatto della rotella
    private static final int REPEAT = 160;    // ms, tasto tenuto premuto
    private static final int MAX_KEYS = 5;    // oltre, la TV è in ritardo: i tasti in più si perdono

    private final Object lock = new Object();
    private final ArrayDeque<String> keys = new ArrayDeque<>();
    private float dx, dy, wheel;              // movimento non ancora mandato
    private volatile Thread sending;
    private Tv tv;
    private TextView message;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        tv = new Tv(this);
        build();
    }

    @Override
    protected void onStart() {
        super.onStart();
        clear();
        Thread t = new Thread(this::send);
        sending = t;
        t.start();
    }

    @Override
    protected void onStop() {
        Thread t = sending;
        sending = null;
        if (t != null) t.interrupt();
        super.onStop();
    }

    // ---- invio alla TV

    /** Un messaggio alla volta: il movimento fatto nell'attesa si somma e parte con quello dopo. */
    private void send() {
        Thread me = Thread.currentThread();
        Tv.Link link = null;
        try {
            while (sending == me) {
                if (link == null) {
                    show(me, "Cerco la TV…");
                    link = tv.link();
                    clear(); // ciò che si è premuto nell'attesa non deve partire tutto insieme
                    if (link == null) {
                        show(me, tv.paired() ? "Non trovo la TV. Controlla che sia accesa e che il telefono usi il Wi-Fi di casa."
                                : "Telefono non collegato: torna alla prima schermata per collegarlo.");
                        Thread.sleep(3000);
                        continue;
                    }
                    show(me, "");
                }
                JSONObject r = link.post("/telecomando", next());
                if (sending != me) return;
                if (r == null) {
                    link = null;
                } else if (r.optBoolean("ok")) {
                    show(me, "");
                } else {
                    String error = r.optString("error", "risposta della TV non valida");
                    show(me, error.equals("non trovato")
                            ? "Il telecomando richiede la versione 1.10.0 anche sul mini PC: va aggiornato." : "Non riuscito: " + error);
                }
            }
        } catch (InterruptedException | JSONException e) {
            // schermata chiusa
        }
    }

    /** Aspetta che ci sia qualcosa da mandare. */
    private JSONObject next() throws InterruptedException, JSONException {
        synchronized (lock) {
            while (keys.isEmpty() && (int) dx == 0 && (int) dy == 0 && (int) wheel == 0) lock.wait();
            JSONObject body = new JSONObject().put("dx", (int) dx).put("dy", (int) dy).put("scorri", (int) wheel);
            dx -= (int) dx; // il resto conta per i movimenti lenti
            dy -= (int) dy;
            wheel -= (int) wheel;
            if (!keys.isEmpty()) body.put("tasto", keys.poll());
            return body;
        }
    }

    private void clear() {
        synchronized (lock) {
            keys.clear();
            dx = dy = wheel = 0;
        }
    }

    private void key(String name) {
        synchronized (lock) {
            if (keys.size() < MAX_KEYS) keys.add(name);
            lock.notifyAll();
        }
    }

    private void move(float x, float y, float notches) {
        synchronized (lock) {
            dx += x;
            dy += y;
            wheel += notches;
            lock.notifyAll();
        }
    }

    private void show(Thread me, String text) {
        runOnUiThread(() -> {
            if (sending == me && !text.contentEquals(message.getText())) message.setText(text);
        });
    }

    // ---- touchpad

    /** Un dito muove il cursore, un tocco fa clic, due dita scorrono la pagina. */
    private final class Pad implements View.OnTouchListener {
        private final float density = getResources().getDisplayMetrics().density;
        private final int slop = ViewConfiguration.get(RemoteActivity.this).getScaledTouchSlop();
        private float x, y, startX, startY;
        private boolean tap;

        @Override
        public boolean onTouch(View v, MotionEvent e) {
            int action = e.getActionMasked();
            // Il dito che si sta alzando non conta: il centro non deve saltare.
            int gone = action == MotionEvent.ACTION_POINTER_UP ? e.getActionIndex() : -1;
            float cx = 0, cy = 0;
            int n = 0;
            for (int i = 0; i < e.getPointerCount(); i++) {
                if (i == gone) continue;
                cx += e.getX(i);
                cy += e.getY(i);
                n++;
            }
            cx /= n;
            cy /= n;
            switch (action) {
                case MotionEvent.ACTION_DOWN:
                    startX = cx;
                    startY = cy;
                    tap = true;
                    break;
                case MotionEvent.ACTION_MOVE:
                    if (tap && Math.hypot(cx - startX, cy - startY) < slop) return true; // forse è un tocco
                    tap = false;
                    if (n == 1) move((cx - x) / density * SPEED, (cy - y) / density * SPEED, 0);
                    else move(0, 0, (cy - y) / density / NOTCH);
                    break;
                case MotionEvent.ACTION_UP:
                    if (tap && e.getEventTime() - e.getDownTime() < ViewConfiguration.getLongPressTimeout()) v.performClick();
                    break;
                default:
                    tap = false; // secondo dito o gesto interrotto
            }
            x = cx;
            y = cy;
            return true;
        }
    }

    // ---- aspetto

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private Button button(String text, String name, String key, boolean main, boolean repeat) {
        Button b = MainActivity.button(this, text, main);
        b.setContentDescription(name);
        if (text.length() == 1) b.setTextSize(24);
        b.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
            key(key);
        });
        if (repeat) b.setOnLongClickListener(v -> {
            v.post(new Runnable() {
                @Override
                public void run() {
                    if (!v.isPressed() || sending == null) return;
                    key(key);
                    v.postDelayed(this, REPEAT);
                }
            });
            return true;
        });
        return b;
    }

    /** Riga di tasti larghi uguali; null lascia un posto vuoto. */
    private LinearLayout row(int height, Button... buttons) {
        LinearLayout row = new LinearLayout(this);
        row.setBaselineAligned(false); // scritte di grandezza diversa, tasti alla stessa altezza
        for (Button b : buttons) {
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(height), 1);
            p.setMargins(dp(3), 0, dp(3), 0);
            row.addView(b == null ? new View(this) : b, p);
        }
        return row;
    }

    private void build() {
        boolean wide = getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
        FrameLayout root = new FrameLayout(this);
        root.setFitsSystemWindows(true);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(wide ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(12), dp(16), dp(12));
        root.addView(page, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.VERTICAL);
        page.addView(top, wide ? new LinearLayout.LayoutParams(0, -1, 1) : new LinearLayout.LayoutParams(-1, 0, 1));

        message = new TextView(this);
        message.setTextSize(16);
        message.setTextColor(0xFFFFFFFF);
        message.setMinHeight(dp(28));
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        top.addView(message);

        TextView pad = new TextView(this);
        pad.setText("Trascina per muovere il cursore\nTocca per fare clic\nDue dita per scorrere");
        pad.setContentDescription("Touchpad: tocca per fare clic sulla TV");
        pad.setGravity(Gravity.CENTER);
        pad.setTextSize(15);
        pad.setTextColor(MainActivity.MUTED);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(0xFF1E2127);
        shape.setCornerRadius(dp(20));
        shape.setStroke(dp(1), 0xFF3A3F4A);
        pad.setBackground(shape);
        pad.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
            key("ok");
        });
        pad.setOnTouchListener(new Pad());
        // Vicino al bordo il gesto "indietro" di Android ruberebbe il dito.
        if (Build.VERSION.SDK_INT >= 29) pad.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) ->
                v.setSystemGestureExclusionRects(Collections.singletonList(new Rect(0, 0, r - l, b - t))));
        LinearLayout.LayoutParams fill = new LinearLayout.LayoutParams(-1, 0, 1);
        fill.topMargin = dp(8);
        top.addView(pad, fill);

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams side = wide ? new LinearLayout.LayoutParams(0, -1, 1) : new LinearLayout.LayoutParams(-1, -2);
        if (wide) side.leftMargin = dp(16);
        else side.topMargin = dp(12);
        page.addView(panel, side);
        int h = wide ? 56 : 64;
        panel.addView(row(h, null, button("↑", "Su", "su", false, true), null));
        panel.addView(row(h, button("←", "Sinistra", "sinistra", false, true), button("OK", "OK", "ok", true, false),
                button("→", "Destra", "destra", false, true)));
        panel.addView(row(h, null, button("↓", "Giù", "giu", false, true), null));
        panel.addView(row(h, button("Indietro", "Indietro", "indietro", false, false), button("Home", "Home", "home", false, false),
                button("Menu", "Menu", "menu", false, false)));
        panel.addView(row(h, button("Vol −", "Abbassa il volume", "volume-", false, true), button("Muto", "Muto", "muto", false, false),
                button("Vol +", "Alza il volume", "volume+", false, true)));
        setContentView(root);
    }
}
