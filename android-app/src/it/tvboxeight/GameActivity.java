package it.tvboxeight;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.WindowManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Giochi di società: mostra la pagina di gioco servita dal mini PC.
 * Si apre dal QR sulla TV (tvboxeight://gioco?a=indirizzo&c=codice) o dal pulsante "Giochi".
 * Chi gioca non è abbinato alla TV: la pagina riceve un gettone che vale solo per la partita.
 */
public class GameActivity extends Activity {
    static final String ADDRESS = "a", CODE = "c";
    private String origin, start;
    private WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); // la carta deve restare a portata di dito
        if (!read(getIntent())) {
            finish();
            return;
        }
        open();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (read(intent)) open(); // nuovo QR inquadrato con il gioco già aperto
    }

    /** Il link può venire da chiunque: solo indirizzi della rete di casa e codici fatti di lettere e cifre. */
    private boolean read(Intent intent) {
        Uri link = intent.getData();
        String address = link != null ? link.getQueryParameter(ADDRESS) : intent.getStringExtra(ADDRESS);
        String code = link != null ? link.getQueryParameter(CODE) : intent.getStringExtra(CODE);
        if (!Tv.homeAddress(address) || code == null || !code.matches("[A-Za-z0-9]{4,12}")) return false;
        origin = "http://" + address + ":" + Tv.PORT;
        start = origin + "/gioco?app=1#c=" + code;
        return true;
    }

    private void open() {
        if (web != null) web.destroy();
        web = new WebView(this);
        web.setBackgroundColor(0xFF0D0F12);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true); // il gettone resta salvato: riaprendo l'app si è ancora in partita
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !inside(request.getUrl()); // la pagina non porta altrove
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) unreachable();
            }
        });
        web.setFitsSystemWindows(true);
        setContentView(web);
        web.loadUrl(start);
    }

    private boolean inside(Uri u) {
        return u != null && (u.getScheme() + "://" + u.getEncodedAuthority()).equals(origin)
                && "/gioco".equals(u.getPath());
    }

    private void unreachable() {
        float d = getResources().getDisplayMetrics().density;
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(Math.round(24 * d), 0, Math.round(24 * d), 0);
        box.setFitsSystemWindows(true);
        TextView t = new TextView(this);
        t.setText("La TV non risponde.\n\nControlla che il telefono usi lo stesso Wi-Fi della TV e che sulla TV sia aperto \"Giochi\".");
        t.setTextSize(19);
        t.setTextColor(MainActivity.MUTED);
        box.addView(t);
        Button again = MainActivity.button(this, "Riprova", true);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = Math.round(24 * d);
        box.addView(again, p);
        again.setOnClickListener(v -> open());
        setContentView(box);
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }
}
