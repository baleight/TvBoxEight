// TvBoxEight — telecomando e menu comuni a tutti i siti.
//
// Tasti (keyd sul mini PC -> scorciatoie dell'estensione, vedi background.js):
//   tasto casa/indietro breve -> Alt+Shift+K -> messaggio {action:"back"}
//   tasto casa/indietro lungo -> Alt+Shift+H -> messaggio {action:"home"}
//   tasto menu                -> Alt+Shift+M -> messaggio {action:"menu"}
// F8/F9 restano supportati da tastiera (F8 menu, F9 indietro, tenuto = Home).
//
// Menu: pannello al centro con App, Giochi e Strumenti. Si apre solo col tasto menu;
// si chiude con lo stesso tasto, con Indietro o con un clic fuori.
(() => {
  if (globalThis.Salotto) return;
  const { THEME, icon, mount, toast } = globalThis.SalottoUI;

  const LONG_PRESS_MS = 700;
  const HOMES = { "www.instagram.com": "https://www.instagram.com/" };
  const DEFAULT_HOME = "https://www.youtube.com/";
  const homeUrl = () => HOMES[location.host] || DEFAULT_HOME;
  const isYouTube = location.host.endsWith("youtube.com");

  // ---------- Navigazione spaziale generica ----------
  // above: quanti px sopra lo schermo accettare ancora.
  function isVisible(el, above = 0) {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return false;
    if (r.bottom < -above || r.top > innerHeight * 3 || r.right < 0 || r.left > innerWidth) return false;
    const s = getComputedStyle(el);
    return s.visibility !== "hidden" && s.display !== "none" && s.opacity !== "0";
  }

  // Candidato più vicino nella direzione data (up/down/left/right).
  function pickNext(current, candidates, dir) {
    const c = current.getBoundingClientRect();
    const cx = c.left + c.width / 2, cy = c.top + c.height / 2;
    let best = null, bestScore = Infinity;
    for (const el of candidates) {
      if (el === current) continue;
      const r = el.getBoundingClientRect();
      const dx = r.left + r.width / 2 - cx, dy = r.top + r.height / 2 - cy;
      let main, cross;
      switch (dir) {
        case "right": if (r.left < c.right - 2 && dx <= 4) continue; main = dx; cross = dy; break;
        case "left":  if (r.right > c.left + 2 && dx >= -4) continue; main = -dx; cross = dy; break;
        case "down":  if (r.top < c.bottom - 2 && dy <= 4) continue; main = dy; cross = dx; break;
        case "up":    if (r.bottom > c.top + 2 && dy >= -4) continue; main = -dy; cross = dx; break;
      }
      if (main <= 0) continue;
      const score = main + Math.abs(cross) * 2.5;
      if (score < bestScore) { bestScore = score; best = el; }
    }
    return best;
  }

  function focusEl(el) {
    if (!el) return false;
    document.querySelectorAll(".salotto-focus").forEach((e) => e.classList.remove("salotto-focus"));
    el.classList.add("salotto-focus");
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "center", inline: "nearest", behavior: "smooth" });
    return true;
  }

  const DIRS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" };

  // ---------- Impostazioni (chrome.storage.local) ----------
  const settings = { sponsor: true, mpv: true, cast: "tvbox" }; // cast: "tvbox" (app TvBoxEight) o "wvc" (Web Video Caster)
  chrome.storage.local.get("settings").then(({ settings: s }) => Object.assign(settings, s || {}));
  const saveSettings = () => chrome.storage.local.set({ settings });

  // "Altri video e commenti" sulla pagina del video: nascosti finché non li chiedi (per scheda).
  const extraOn = () => sessionStorage.getItem("salotto-extra") === "1";
  function applyExtra() { document.documentElement.classList.toggle("salotto-extra", extraOn()); }
  applyExtra();

  // ---------- Azioni ----------
  const ACTIONS = {
    youtube: () => location.assign(DEFAULT_HOME),
    search: () => openKeyboard(),
    subs: () => location.assign("https://www.youtube.com/feed/subscriptions"),
    history: () => location.assign("https://www.youtube.com/feed/history"),
    fullscreen: () => {
      if (document.fullscreenElement) document.exitFullscreen();
      else (document.querySelector("#movie_player") || document.documentElement).requestFullscreen?.();
    },
    zoomIn: () => chrome.runtime.sendMessage({ type: "zoom", delta: +0.1 }),
    zoomOut: () => chrome.runtime.sendMessage({ type: "zoom", delta: -0.1 }),
    extra: () => { sessionStorage.setItem("salotto-extra", extraOn() ? "0" : "1"); applyExtra(); },
    player: () => { settings.mpv = !settings.mpv; saveSettings(); },
    audio: async () => {
      const note = toast("Sistemo l'audio…", 0, "audio");
      const r = await chrome.runtime.sendMessage({ type: "tv", op: "audio" }).catch((e) => ({ ok: false, error: String(e) }));
      note.remove();
      if (r?.ok) toast(`Audio attivo · volume ${r.volume}%`, 4000, "audio");
      else toast("Audio non sistemato: " + (r?.error || "servizio non raggiungibile"), 4000, "mute");
    },
    speed: async () => {
      const note = toast("Misuro la velocità di internet… (15 secondi)", 0, "speed");
      const r = await chrome.runtime.sendMessage({ type: "tv", op: "speedtest" }).catch((e) => ({ ok: false, error: String(e) }));
      note.remove();
      toast(r?.ok
        ? `Scarica ${r.down} Mbit/s · Carica ${r.up ?? "?"} Mbit/s · Ritardo ${r.ping} ms`
        : "Test non riuscito: " + (r?.error || "servizio non raggiungibile"), 15000, r?.ok ? "speed" : "warn");
    },
    reload: () => location.reload(),
    // Una sola icona: l'app scelta in Schermo > App telefono.
    // Web Video Caster: pagina ricevitore; trova il telefono e apre il suo lettore.
    cast: () => (settings.cast === "wvc" ? location.assign("http://www.cast2tv.app/") : openPairing()),
    impostore: () => openGame("impostore"),
    crono: () => openGame("crono"),
    scarabocchio: () => openGame("scarabocchio"),
    chi: () => openGame("chi"),
    media: () => openMedia(),
    castApp: () => { settings.cast = settings.cast === "wvc" ? "tvbox" : "wvc"; saveSettings(); },
    terminal: () => systemOp("terminal", null),
    kiosk: () => systemOp("kiosk", "Riavvio il browser…"),
    suspend: () => systemOp("suspend", "Metto a riposo il mini PC…"),
    reboot: () => systemOp("reboot", "Riavvio il mini PC…"),
    poweroff: () => systemOp("poweroff", "Spengo il mini PC…"),
  };
  async function systemOp(cmd, text) {
    const note = text && toast(text, 0, cmd);
    const r = await chrome.runtime.sendMessage({ type: "tv", op: "system", cmd }).catch((e) => ({ ok: false, error: String(e) }));
    if (r?.ok) { if (cmd === "suspend") note?.remove(); return; }
    if (note) note.remove();
    toast("Non riuscito: " + (r?.error || "servizio non raggiungibile"), 6000, "warn");
  }
  // Comandi che chiedono una seconda pressione di conferma.
  const CONFIRM = new Set(["kiosk", "reboot", "poweroff"]);
  let armed = null, armedTimer = 0;
  // Azioni dopo le quali il menu resta aperto (si vede l'effetto subito).
  const KEEP_OPEN = new Set(["zoomIn", "zoomOut", "player", "castApp"]);
  // Pulsanti che cambiano pagina del menu (principale <-> impostazioni schermo).
  const PAGES = { screen: "screen", system: "system", menuMain: "main" };

  // ---------- Frecce o puntatore ----------
  // Nel menu e nella tastiera comanda un solo modo per volta. Con le frecce il puntatore fermo
  // su un altro pulsante non lo illumina e OK (clic) vale per quello scelto; uno spostamento
  // vero dell'air mouse (non il tremolio) ridà il comando al puntatore.
  const POINTER_MOVE_PX = 80;
  let keysMode = false, moveFrom = null;
  function setKeysMode(on) {
    keysMode = on; moveFrom = null;
    (menuHost || kbHost)?.classList.toggle("keys", on);
    if (!on) (menuRoot || kbRoot)?.activeElement?.blur();
  }
  addEventListener("mousemove", (e) => {
    if (!keysMode || !(menuHost || kbHost)) return;
    if (!moveFrom) { moveFrom = [e.screenX, e.screenY]; return; }
    if (Math.hypot(e.screenX - moveFrom[0], e.screenY - moveFrom[1]) >= POINTER_MOVE_PX) setKeysMode(false);
  }, { passive: true, capture: true });

  // ---------- Menu ----------
  // Pannello al centro, a sezioni: [titolo, pulsanti]. I pulsanti di una riga la riempiono tutta.
  const MENU = {
    main: [
      ["App", ["youtube", "search", "subs", "history", "media", "cast"]],
      ["Giochi", ["impostore", "crono", "scarabocchio", "chi"]],
      ["Strumenti", ["extra", "reload", "screen", "audio", "speed", "system"]],
    ],
    screen: [["Schermo", ["fullscreen", "zoomOut", "zoomIn", "player", "castApp", "menuMain"]]],
    system: [["Sistema", ["terminal", "kiosk", "suspend", "reboot", "poweroff", "menuMain"]]],
  };
  let menuPage = "main";
  // Testo dei pulsanti; l'icona ha lo stesso nome del pulsante (vedi ui.js).
  const LABELS = {
    youtube: "YouTube", search: "Cerca", subs: "Iscrizioni", history: "Cronologia", media: "USB e file",
    cast: () => (settings.cast === "wvc" ? "Web Video Caster" : "Invia dal telefono"),
    impostore: "Impostore", crono: "Crono Mania", scarabocchio: "Scarabocchio", chi: "Chi l'ha detto?",
    extra: () => (extraOn() ? "Nascondi altro" : "Altri video"),
    reload: "Ricarica", screen: "Schermo", audio: "Sistema audio", speed: "Test internet", system: "Sistema",
    fullscreen: "Schermo intero", zoomOut: "Più piccolo", zoomIn: "Più grande",
    player: () => (settings.mpv ? "Lettore: TV" : "Lettore: YouTube"),
    castApp: () => (settings.cast === "wvc" ? "App: Web Video Caster" : "App: TvBox Eight"),
    terminal: "Terminale", kiosk: "Riavvia browser", suspend: "Riposo", reboot: "Riavvia PC", poweroff: "Spegni",
    menuMain: "Torna al menu",
  };
  const ICONS = { menuMain: "back" };
  const phoneIcon = () => (settings.cast === "wvc" ? "cast" : "phone");
  const iconOf = (id) => (id === "cast" || id === "castApp" ? phoneIcon() : ICONS[id] || id);
  const MENU_W = 1120, MENU_H = 640; // ingombro del pannello, per adattarlo allo schermo

  // Con lo zoom della pagina lo spazio in px CSS diminuisce: menu e tastiera si rimpiccioliscono
  // quanto basta per restare interi sullo schermo.
  const fit = (w, h) => Math.min(1, (innerWidth - 16) / w, (innerHeight - 16) / h);
  function applyFit() {
    menuHost?.style.setProperty("--k", fit(MENU_W, MENU_H));
    kbHost?.style.setProperty("--k", fit(KB_W, KB_H));
  }
  addEventListener("resize", applyFit);

  const MENU_CSS = THEME + `
    .wrap { position: fixed; inset: 0; z-index: 2147483647; background: rgba(0,0,0,.78);
            display: flex; align-items: center; justify-content: center;
            font: 600 21px/1.15 var(--font); color: var(--text); }
    .panel { flex: none; box-sizing: border-box; width: ${MENU_W}px; scale: var(--k, 1); background: var(--surface);
             border: 2px solid var(--line); border-radius: 28px; padding: 26px 32px 32px; }
    h2 { margin: 0 0 12px; font-size: 25px; }
    .row { display: flex; gap: 12px; }
    .row + h2 { margin-top: 24px; }
    button { all: unset; flex: 1 1 0; min-width: 0; box-sizing: border-box; height: 134px; padding: 0 8px; border-radius: 18px;
             background: var(--button); display: flex; flex-direction: column; align-items: center; justify-content: center;
             gap: 12px; text-align: center; cursor: pointer; }
    button svg { font-size: 46px; }
    :host(:not(.keys)) button:not(.armed):hover, button:focus { background: var(--accent); color: var(--on-accent); }
    button.armed, button.armed:hover, button.armed:focus { background: var(--danger); color: #fff; outline: 3px solid #fff; outline-offset: -2px; }
  `;

  let menuHost = null, menuRoot = null;

  function closeMenu() { menuHost?.remove(); menuHost = menuRoot = null; menuPage = "main"; armed = null; }

  function renderMenu() {
    menuRoot.querySelector(".panel").innerHTML = MENU[menuPage].map(([title, items]) => `<h2>${title}</h2><div class="row">${items.map((id) => {
      const label = LABELS[id], sure = armed === id;
      return `<button data-a="${id}"${sure ? ' class="armed"' : ""}>${icon(iconOf(id))}<span>${sure ? "Sicuro? Premi OK" : typeof label === "function" ? label() : label}</span></button>`;
    }).join("")}</div>`).join("");
  }
  const focusButton = (id) => (menuRoot.querySelector(`button[data-a="${id}"]`) || menuRoot.querySelector("button")).focus();

  // Ridisegna i pulsanti (etichette cambiate) tenendo il fuoco dov'era.
  function rerender() {
    const focused = menuRoot.activeElement?.dataset.a;
    renderMenu();
    if (focused) focusButton(focused);
  }

  function showPage(page) {
    const hadFocus = !!menuRoot.activeElement, from = menuPage;
    armed = null;
    menuPage = page;
    renderMenu();
    if (hadFocus) focusButton(from); // tornando al menu il fuoco resta sulla pagina da cui si esce
  }

  function runAction(id) {
    if (PAGES[id]) { showPage(PAGES[id]); return; }
    if (CONFIRM.has(id) && armed !== id) {
      armed = id;
      clearTimeout(armedTimer);
      armedTimer = setTimeout(() => { if (armed === id) { armed = null; if (menuRoot) rerender(); } }, 5000);
      rerender();
      return;
    }
    if (KEEP_OPEN.has(id)) { ACTIONS[id](); rerender(); return; }
    closeMenu();
    ACTIONS[id]();
  }

  // Frecce: sinistra e destra lungo la riga, su e giù sulla riga accanto, al pulsante più vicino.
  // (Le righe hanno pulsanti di larghezza diversa: con pickNext se ne salterebbe una.)
  function menuNext(cur, dir) {
    if (dir === "left") return cur.previousElementSibling;
    if (dir === "right") return cur.nextElementSibling;
    const rows = [...menuRoot.querySelectorAll(".row")];
    const row = rows[rows.indexOf(cur.parentElement) + (dir === "down" ? 1 : -1)];
    const middle = (b) => b.offsetLeft + b.offsetWidth / 2;
    return row && [...row.children].reduce((a, b) => (Math.abs(middle(b) - middle(cur)) < Math.abs(middle(a) - middle(cur)) ? b : a));
  }

  function openMenu() {
    if (menuHost) return;
    closeKeyboard();
    menuHost = document.createElement("salotto-menu");
    menuRoot = menuHost.attachShadow({ mode: "closed" });
    menuRoot.innerHTML = `<style>${MENU_CSS}</style><div class="wrap"><div class="panel"></div></div>`;
    menuRoot.querySelector(".wrap").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b) runAction(b.dataset.a);
      else if (e.target === e.currentTarget) closeMenu(); // clic fuori dal pannello
    });
    renderMenu();
    applyFit();
    mount(menuHost);
    setKeysMode(true);
    menuRoot.querySelector("button").focus();
  }

  const toggleMenu = () => (menuHost ? closeMenu() : openMenu());

  document.addEventListener("fullscreenchange", () => {
    // Riaggancia il menu dentro/fuori dall'elemento a schermo intero.
    if (!menuHost) return;
    const focused = menuRoot.activeElement?.dataset.a;
    mount(menuHost);
    if (focused) focusButton(focused); // spostarlo nella pagina toglie il fuoco
  });

  // ---------- Tastiera a schermo per la ricerca ----------
  const KB_W = 980, KB_H = 620; // ingombro del pannello, per adattarlo allo schermo
  const KB_CSS = THEME + `
    .wrap { position: fixed; inset: 0; z-index: 2147483647; background: rgba(0,0,0,.78);
            display: flex; align-items: center; justify-content: center;
            font: 600 30px/1.2 var(--font); color: var(--text); }
    .panel { flex: none; scale: var(--k, 1); background: var(--surface); border: 2px solid var(--line);
             border-radius: 28px; padding: 28px 36px; }
    h1 { margin: 0 0 18px; font-size: 34px; }
    .field { background: #000; border: 3px solid var(--line); border-radius: 16px; padding: 12px 20px;
             height: 46px; line-height: 46px; font-size: 36px; margin-bottom: 20px; white-space: pre;
             width: 844px; overflow: hidden; display: flex; justify-content: flex-start; }
    .field::after { content: ""; flex: none; width: 3px; margin: 4px 0 4px 3px; background: var(--accent); }
    .keys { display: grid; grid-template-columns: repeat(10, 80px); grid-auto-rows: 64px; gap: 10px; }
    button { all: unset; box-sizing: border-box; background: var(--button); border-radius: 14px;
             display: flex; align-items: center; justify-content: center; gap: 14px; cursor: pointer; }
    :host(:not(.keys)) button:hover, button:focus { background: var(--accent); color: var(--on-accent); }
    .space { grid-column: span 4; } .wide { grid-column: span 3; }
    .hint { margin-top: 18px; font-size: 21px; color: var(--muted); }
  `;
  let kbHost = null, kbRoot = null, kbType = null, kbErase = null;

  let kbClosed = null; // cosa fare quando il pannello si chiude
  let kbBack = null;   // Indietro dentro il pannello: true se l'ha usato (per esempio per salire di una cartella)

  function closeKeyboard() {
    kbHost?.remove(); kbHost = kbRoot = kbType = kbErase = kbBack = null;
    const f = kbClosed; kbClosed = null; f?.();
  }

  // ---------- Invia dal telefono: finestra in cui un telefono può abbinarsi ----------
  const PAIR_CSS = `
    .panel { box-sizing: border-box; width: 860px; }
    p { margin: 0 0 14px; font-size: 25px; font-weight: 400; color: var(--muted); }
    b { color: var(--text); }
    .state { margin: 26px 0; font-size: 42px; color: var(--accent); }
    .keys { grid-template-columns: 1fr 1fr; font-size: 27px; margin-top: 24px; }
    .cols { display: flex; align-items: center; gap: 28px; }
    .cols svg { flex: none; width: 320px; height: 320px; border-radius: 14px; stroke: none; }
    .cols .state { font-size: 34px; }
  `;
  // QR dai quadratini mandati dal mini PC: fondo bianco con il margine di 4 che serve a leggerlo.
  function qrSvg(rows, label = "Codice QR per collegare il telefono") {
    const size = rows.length + 8;
    const path = rows.map((row, y) => [...row].map((c, x) => (c === "#" ? `M${x + 4} ${y + 4}h1v1h-1z` : "")).join("")).join("");
    return `<svg viewBox="0 0 ${size} ${size}" shape-rendering="crispEdges" role="img" aria-label="${label}">
      <rect width="${size}" height="${size}" fill="#fff"/><path d="${path}" fill="#000"/></svg>`;
  }
  const tvOp = (op) => chrome.runtime.sendMessage({ type: "tv", op }).catch((e) => ({ ok: false, error: String(e) }));

  async function openPairing() {
    const r = await tvOp("pair");
    if (!r?.ok) { toast("Non riuscito: " + (r?.error || "servizio non raggiungibile"), 6000, "warn"); return; }
    closeMenu(); closeKeyboard();
    kbHost = document.createElement("salotto-pair");
    kbRoot = kbHost.attachShadow({ mode: "closed" });
    const root = kbRoot;
    const qr = r.qr?.length ? qrSvg(r.qr) : "";
    root.innerHTML = `<style>${KB_CSS}${PAIR_CSS}</style><div class="wrap"><div class="panel">
      <h1>Invia dal telefono</h1>
      <div class="cols">${qr}<div>
      <p>${qr ? "Inquadra il codice con la fotocamera del telefono, oppure apri" : "Apri"} l'app <b>TvBoxEight</b>: si collega da sola. Il telefono deve usare lo stesso Wi-Fi.</p>
      <div class="state" id="s" role="status">Aspetto il telefono…</div>
      <p>Senza app, apri nel browser del telefono: <b id="a"></b></p>
      </div></div>
      <p id="n"></p>
      <div class="keys"><button data-k="close">Chiudi</button><button data-k="unpair">Scollega tutti i telefoni</button></div>
    </div></div>`;
    root.getElementById("a").textContent = r.address;
    const status = root.getElementById("s");
    if (r.phones) root.getElementById("n").textContent = `Telefoni già collegati: ${r.phones}. Per inviare un video non serve rifarlo.`;
    const timer = setInterval(async () => {
      const s = await tvOp("pair-status");
      if (!s?.ok || kbRoot !== root) return;
      if (s.paired) status.textContent = "Collegato: " + s.paired;
      else if (!s.active) status.textContent = "Tempo scaduto: chiudi e riapri";
      if (s.paired || !s.active) clearInterval(timer);
    }, 2000);
    kbClosed = () => { clearInterval(timer); tvOp("pair-close"); };
    let sure = false;
    root.querySelector('[data-k="close"]').addEventListener("click", closeKeyboard);
    root.querySelector('[data-k="unpair"]').addEventListener("click", async (e) => {
      const b = e.currentTarget;
      if (!sure) { sure = true; b.textContent = "Sicuro? Premi OK"; return; }
      const u = await tvOp("unpair");
      closeKeyboard();
      toast(u?.ok ? "Telefoni scollegati" : "Non riuscito: " + (u?.error || "servizio non raggiungibile"), 4000, u?.ok ? "phone" : "warn");
    });
    applyFit();
    mount(kbHost);
    setKeysMode(true);
    root.querySelector("button").focus();
  }

  // ---------- Giochi: Impostore, Crono Mania, Scarabocchio e Chi l'ha detto? ----------
  // La partita vive sul mini PC (giochi.py): qui si mostra e si comanda. Indietro nasconde il
  // pannello senza chiudere la partita, che si riprende riaprendo "Giochi"; la chiude "Termina".
  // --c è il colore del gioco, lo stesso sul telefono (gioco.html); il giallo resta il pulsante scelto.
  const GAME_CSS = `
    .panel { box-sizing: border-box; width: 1200px; min-height: 676px; padding: 24px 32px 14px; display: flex; flex-direction: column; }
    header { display: flex; align-items: center; gap: 16px; margin-bottom: 16px; }
    header .logo { display: grid; place-items: center; width: 58px; height: 58px; border-radius: 16px; background: var(--c); color: #14161a; font-size: 36px; }
    h1 { margin: 0; font-size: 34px; }
    .stage { flex: 1; text-align: right; font-size: 24px; font-weight: 400; color: var(--muted); }
    .dots { display: flex; gap: 7px; }
    .dots i { width: 13px; height: 13px; border-radius: 50%; background: var(--line); } .dots .past { background: var(--c); }
    .body { flex: 1; display: flex; flex-direction: column; justify-content: center; }
    .body.new { animation: new .2s ease-out; }
    @keyframes new { from { opacity: 0; transform: translateY(14px); } }
    @media (prefers-reduced-motion: reduce) { .body.new { animation: none; } }
    p { margin: 0 0 12px; font-size: 25px; font-weight: 400; color: var(--muted); }
    b { color: var(--text); }
    .mid { text-align: center; }
    .cols { display: flex; align-items: flex-start; gap: 28px; margin-bottom: 14px; }
    .qr { flex: none; width: 216px; text-align: center; font-size: 21px; font-weight: 400; overflow-wrap: anywhere; }
    .qr svg { width: 216px; height: 216px; border-radius: 16px; stroke: none; margin-bottom: 8px; }
    .who { flex: 1; min-width: 0; overflow-wrap: anywhere; }
    .who h2 { margin: 0 0 10px; font-size: 27px; }
    .big { margin: 8px 0 16px; font-size: 54px; line-height: 1.15; color: var(--c); overflow-wrap: anywhere; }
    .event { margin: 8px 0 24px; font-size: 48px; line-height: 1.2; overflow-wrap: anywhere; }
    .clock { display: flex; align-items: center; gap: 22px; margin-bottom: 18px; }
    .clock span { flex: none; min-width: 84px; font-size: 66px; line-height: 1; color: var(--c); text-align: right; font-variant-numeric: tabular-nums; }
    .clock div { flex: 1; height: 20px; border-radius: 10px; background: var(--button); overflow: hidden; }
    .clock i { display: block; height: 100%; width: 100%; border-radius: 10px; background: var(--c); transform-origin: 0 0; transition: transform .25s linear; }
    .clock.low span { color: #ff8a80; } .clock.low i { background: #ff8a80; }
    .av { display: grid; place-items: center; flex: none; width: 36px; height: 36px; border-radius: 50%; color: #14161a; font-size: 20px; font-weight: 700; line-height: 1; }
    ul, ol { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-wrap: wrap; gap: 10px; }
    .mid ul { justify-content: center; }
    li { display: flex; align-items: center; gap: 10px; padding: 6px 18px 6px 6px; border-radius: 999px; background: var(--button); font-size: 25px; }
    li.away { opacity: .4; }
    li.free { padding: 6px; background: none; } li.free .av { box-sizing: border-box; border: 3px dashed var(--line); }
    ol { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; }
    ol li { border-radius: 14px; padding: 6px 18px 6px 12px; }
    ol .r { width: 26px; text-align: center; color: var(--muted); }
    ol .n { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
    ol .g { max-width: 210px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: var(--muted); font-size: 22px; font-weight: 400; }
    ol .up { color: #5fd38a; } ol b { min-width: 34px; text-align: right; font-size: 28px; }
    .podium { display: flex; justify-content: center; align-items: flex-end; gap: 14px; margin: 4px 0 16px; }
    .podium div { width: 230px; display: flex; flex-direction: column; align-items: center; gap: 6px; font-size: 26px; }
    .podium .av { width: 58px; height: 58px; font-size: 32px; }
    .podium .n { max-width: 100%; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
    .podium .base { box-sizing: border-box; width: 100%; border-radius: 14px 14px 0 0; background: var(--button); font-size: 24px; justify-content: center; }
    .podium .p1 .base { height: 124px; background: var(--c); color: #14161a; } .podium .p2 .base { height: 90px; } .podium .p3 .base { height: 66px; }
    .podium .base strong { font-size: 32px; line-height: 1; }
    .keys { grid-template-columns: repeat(6, 1fr); font-size: 26px; margin-top: 10px; }
    .games { grid-template-columns: repeat(4, 1fr); grid-auto-rows: 72px; font-size: 24px; margin-top: 4px; }
    .games svg { font-size: 34px; color: var(--g); } .games button:focus svg, :host(:not(.keys)) .games button:hover svg { color: inherit; }
    .c2 { grid-column: span 2; } .c3 { grid-column: span 3; } .c4 { grid-column: span 4; }
    button.on { outline: 3px solid var(--c); outline-offset: -3px; }
    button:focus, :host(:not(.keys)) button:hover { background: var(--accent); color: var(--on-accent); }
    button.on:focus, :host(:not(.keys)) button.on:hover { outline-color: #fff; }
    button.armed, button.armed:hover, button.armed:focus { background: var(--danger); color: #fff; }
    #e { min-height: 30px; margin: 8px 0 0; font-size: 23px; color: var(--text); text-align: center; }
    svg.paper { flex: none; width: 370px; height: 370px; background: #fff; border-radius: 16px; stroke-width: 12; }
    .twist { display: inline-block; padding: 6px 18px; border-radius: 12px; background: var(--c); color: #14161a; font-weight: 600; }
    li.done { background: #5fd38a; color: #14161a; }
    .show { display: flex; flex-direction: column; align-items: center; gap: 8px; }
    .show .event { margin: 40px 0; text-align: center; font-size: 56px; }
    .said { display: flex; align-items: center; justify-content: center; gap: 12px; }
    .cards { display: flex; gap: 12px; justify-content: center; margin: 4px 0 16px; }
    .card { flex: 1; min-width: 0; max-width: 210px; box-sizing: border-box; padding: 10px; border: 3px solid var(--line);
            border-radius: 16px; font-size: 21px; text-align: center; overflow-wrap: anywhere; }
    .card.top { border-color: var(--c); }
    .card .h { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 19px; color: var(--muted); white-space: nowrap; }
    .card .h .av { width: 28px; height: 28px; font-size: 16px; }
    .card .h .n { overflow: hidden; text-overflow: ellipsis; }
    .card svg.paper { width: 100%; height: auto; aspect-ratio: 1; border-radius: 10px; }
    .card .v { height: 34px; margin-top: 6px; font-size: 28px; color: var(--c); }
  `;
  // Colore dei giocatori, nell'ordine in cui sono entrati: lo stesso sul telefono (gioco.html).
  const COLORS = ["#ffb224", "#5cb8ff", "#ff8fa3", "#5fd38a", "#c3a6ff", "#ff9f5a", "#4fd6cf", "#f2e05c", "#f59ae8", "#a9c7a0", "#9fb4ff", "#d8b08c"];
  // Disegno di Scarabocchio dai tratti mandati dal mini PC, che li ha già controllati: interi tra 0 e 1000.
  const INKS = ["#111111", "#e03131", "#1971c2", "#2f9e44", "#f08c00"];
  const paper = (strokes) => `<svg class="paper" viewBox="0 0 1000 1000">${strokes.map((k) =>
    `<polyline stroke="${INKS[k.c]}" points="${(k.p.length === 2 ? k.p.concat(k.p) : k.p).join(" ")}"/>`).join("")}</svg>`;
  const TWISTS = { unico: "un solo tratto, senza staccare il dito", meta: "tempo dimezzato",
                   svanisce: "inchiostro che svanisce", mano: "si disegna con l'altra mano" };
  const TASKS = { scrivi: "Scrivete una frase da far disegnare", disegna: "Disegnate quello che leggete", indovina: "Scrivete che cosa vedete" };
  const GAMES = {
    impostore: { name: "Impostore", color: "#ff8fa3", modes: {
      facile: ["Facile", "l'impostore riceve un aiuto e sa di esserlo."],
      confusa: ["Confusing", "l'impostore riceve una parola simile e non sa di esserlo."],
      difficile: ["Difficile", "l'impostore non riceve niente e sa di esserlo."] } },
    crono: { name: "Crono Mania", color: "#5cb8ff", modes: {
      facile: ["Facile", "sul telefono quattro anni tra cui scegliere. 1 punto a chi indovina."],
      difficile: ["Difficile", "l'anno si scrive. 3 punti all'anno esatto, 2 a chi va più vicino, 1 a chi sbaglia di 10 anni al massimo."] } },
    scarabocchio: { name: "Scarabocchio", color: "#5fd38a", modes: {
      classico: ["Classico", "scrivi una frase, il vicino la disegna, il successivo scrive che cosa vede. Da 3 a 6 giocatori."],
      imprevisti: ["Imprevisti", "come il classico, ma a ogni giro di disegni c'è una regola in più. Da 3 a 6 giocatori."] } },
    chi: { name: "Chi l'ha detto?", color: "#c3a6ff", modes: {
      breve: ["Breve", "tre domande. Si risponde in segreto, poi si indovina chi ha scritto cosa: 1 punto a chi indovina, 1 all'autore per chi sbaglia."],
      lunga: ["Lunga", "sei domande. Si risponde in segreto, poi si indovina chi ha scritto cosa: 1 punto a chi indovina, 1 all'autore per chi sbaglia."] } },
  };
  // Chiedono una seconda pressione. "salta" è "avanti" quando manda avanti senza aspettare tutti.
  const GAME_SURE = new Set(["svela", "chiudi", "lobby", "salta"]);
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const gameOp = (cmd, opts = {}) => chrome.runtime.sendMessage({ type: "tv", op: "game", cmd, ...opts })
    .catch((e) => ({ ok: false, error: String(e) }));

  function gameHtml(s, join, sure) {
    const game = GAMES[s.game], crono = s.game === "crono";
    const present = s.players.filter((p) => !p.away).length;
    const face = (name) => `<span class="av" aria-hidden="true" style="background:${COLORS[s.players.findIndex((p) => p.name === name)] || "#b4bac6"}">${esc(([...name][0] || "?").toUpperCase())}</span>`;
    const chip = (p, cls = "") => `<li class="${cls}${p.away ? " away" : ""}">${face(p.name)}<span>${esc(p.name)}${p.host ? " ★" : ""}</span></li>`;
    // In attesa si vedono anche i posti che mancano per cominciare.
    const people = (free = 0) => `<ul>${s.players.map((p) => chip(p)).join("")}${'<li class="free"><span class="av"></span></li>'.repeat(Math.max(0, free))}</ul>`;
    // Classifica: accanto al nome ciò che ha risposto all'ultima domanda e i punti presi.
    const gained = Object.fromEntries((s.results || []).map((r) => [r.name, r]));
    const ranking = [...s.players].sort((a, b) => b.score - a.score);
    const rank = (p) => 1 + ranking.filter((q) => q.score > p.score).length;
    const list = (players) => `<ol>${players.map((p) => {
      const r = gained[p.name];
      return `<li class="${p.away ? "away" : ""}"><span class="r">${rank(p)}</span>${face(p.name)}<span class="n">${esc(p.name)}</span>
        <span class="g">${!r ? "" : r.answer == null ? (r.points ? "" : "—") : esc(r.answer)}</span>${r?.points ? `<span class="up">+${r.points}</span>` : ""}<b>${p.score}</b></li>`;
    }).join("")}</ol>`;
    const board = list(ranking);
    const key = (k, text, cls = "", data = "") =>
      `<button data-k="${k}" ${data} class="${cls} ${sure === k ? "armed" : ""}">${sure === k ? "Sicuro? Premi OK" : text}</button>`;
    const n = Object.keys(game.modes).length;
    // I giochi stanno su una riga loro: quattro pulsanti non entrano nella griglia a sei colonne.
    const games = `<div class="keys games">${Object.entries(GAMES).map(([id, g]) => key("gioco", icon(id) + g.name, s.game === id ? "on" : "", `data-g="${id}" style="--g:${g.color}"`)).join("")}</div>`;
    const pickers = Object.entries(game.modes).map(([id, [name]]) => key("modo", name, `c${6 / n}` + (s.mode === id ? " on" : ""), `data-m="${id}"`)).join("")
      + (crono ? [10, 20, 30].map((t) => key("tempo", t + " secondi", "c2" + (s.time === t ? " on" : ""), `data-t="${t}"`)).join("") : "");
    const pick = `${games}<p style="margin:12px 0 2px"><b>${game.modes[s.mode][0]}:</b> ${game.modes[s.mode][1]}</p>`;
    const missing = s.min - present;
    const start = (text) => key("avvia", missing > 0 ? (missing === 1 ? "Manca 1 giocatore" : `Mancano ${missing} giocatori`) : text, "c4", "data-main") + key("chiudi", "Termina la partita", "c2");
    const qr = (rows, label, text) => (rows?.length ? `<div class="qr">${qrSvg(rows, label)}${text}</div>` : "");
    const clock = `<div class="clock"><span id="t"></span><div><i id="tb"></i></div></div>`;
    const ready = (what) => `<p>${what} <b>${s.answered} su ${s.asked}</b></p>`;
    const go = (text, cls = "c4") => key("avanti", text, cls, "data-main") + key("lobby", "Interrompi la partita", "c2");
    let stage = "", step = 0, steps = 0, body, keys;  // step e steps: i pallini in alto a destra
    if (["domanda", "risposta", "scrittura", "sospetti", "autore"].includes(s.phase)) { stage = `Domanda ${s.round} di ${s.total}`; step = s.round; steps = s.total; }
    if (["mostra", "voto", "esito"].includes(s.phase)) { stage = `Foglio ${s.sheet + 1} di ${s.total}`; step = s.sheet + 1; steps = s.total; }
    if (s.phase === "attesa") {
      const codes = qr(join.wifi_qr, "Codice QR per entrare nel Wi-Fi", `1. Entra nel Wi-Fi<br><b>${esc(join.wifi)}</b>`)
        + qr(join.qr, "Codice QR per entrare nella partita", join.wifi_qr?.length ? "2. Entra nella partita" : "Entra nella partita");
      body = `<div class="cols">${codes}<div class="who">
          <h2>Inquadra ${join.wifi_qr?.length ? "i codici" : "il codice"} con il telefono</h2>
          <p>Serve lo stesso Wi-Fi della TV. Senza fotocamera apri<br><b>${esc(join.address)}/gioco#c=${esc(join.code)}</b></p>
          <h2>Giocatori (${present})</h2>${people(missing)}</div></div>${pick}`;
      keys = pickers + start("Inizia");
    } else if (s.phase === "round") {
      stage = `Round ${s.round} · ${game.modes[s.mode][0]}`;
      body = `<div class="mid"><p>Inizia a parlare</p><div class="big">${esc(s.first)}</div>
        <p>Sul telefono tieni premuta la carta per vedere la tua parola.<br>A turno dite una parola che c'entra, senza svelarla.</p>${people()}</div>`;
      keys = key("svela", "Svela l'impostore", "c4", "data-main") + key("chiudi", "Termina la partita", "c2");
    } else if (s.phase === "svelato") {
      const r = s.reveal;
      stage = `Round ${s.round}`;
      const had = r.mode === "facile" ? `Aveva l'aiuto: <b>${esc(r.had)}</b>`
        : r.mode === "confusa" ? `Aveva la parola: <b>${esc(r.had)}</b>` : "Non aveva nessuna parola.";
      body = `<div class="mid"><p>${r.impostor ? "L'impostore era" : "Round interrotto"}</p><div class="big">${r.impostor ? esc(r.impostor) : "L'impostore è uscito"}</div>
        <p>La parola era: <b>${esc(r.word)}</b>. ${had}</p>${people()}</div>${pick}`;
      keys = pickers + start("Altro round");
    } else if (s.phase === "domanda") {
      body = `<div class="mid"><p>In che anno?</p><div class="event">${esc(s.event)}</div></div>${clock}
        <div class="mid">${ready(`${s.kind === "facile" ? "Scegli" : "Scrivi"} l'anno sul telefono. Hanno risposto`)}</div>`;
      keys = go("Chiudi la domanda");
    } else if (s.phase === "risposta") {
      body = `<div class="mid"><p>${esc(s.event)}</p><div class="big">${s.year}</div></div>${board}
        <p class="mid">${s.last ? "Era l'ultima domanda: classifica finale" : "Prossima domanda"} tra <b id="t"></b> secondi.</p>`;
      keys = go(s.last ? "Vai alla classifica" : "Prossima domanda");
    } else if (s.phase === "scrittura") {
      body = `<div class="mid"><div class="event">${esc(s.question)}</div></div>${clock}
        <div class="mid"><p>Rispondete sul telefono: nessuno saprà chi ha scritto cosa.</p>${ready("Hanno risposto")}</div>`;
      keys = go("Chiudi le risposte");
    } else if (s.phase === "sospetti") {
      body = `<div class="mid"><p>${esc(s.question)}</p><div class="big">«${esc(s.text)}»</div></div>${clock}
        <div class="mid"><p>Risposta ${s.n} di ${s.of}: chi l'ha detto? Scegliete il nome sul telefono.</p>${ready("Hanno scelto")}</div>`;
      keys = go("Svela chi l'ha detto");
    } else if (s.phase === "autore") {
      body = `<div class="mid"><p>«${esc(s.text)}»</p><div class="big">L'ha detto ${esc(s.author)}</div></div>${board}
        <p class="mid">${s.last ? "Era l'ultima: classifica finale" : "Si continua"} tra <b id="t"></b> secondi.</p>`;
      keys = go(s.last ? "Vai alla classifica" : "Avanti");
    } else if (s.phase === "passo") {
      stage = `Passaggio ${s.round} di ${s.total}`; step = s.round; steps = s.total;
      body = `<div class="mid"><p>Guardate il telefono</p><div class="big">${TASKS[s.kind]}</div>
        ${s.twist ? `<p><span class="twist">Imprevisto: ${TWISTS[s.twist]}</span></p>` : ""}</div>${clock}
        <div class="mid"><p>Hanno consegnato <b>${s.done.length} su ${s.total}</b></p>
        <ul>${s.players.filter((p) => p.playing).map((p) => chip(p, s.done.includes(p.name) ? "done" : "")).join("")}</ul></div>`;
      keys = key("salta", "Salta l'attesa", "c3") + key("lobby", "Interrompi la partita", "c3");
    } else if (s.phase === "mostra") {
      const i = s.entries.length - 1, e = s.entries[i];
      const said = `${face(e.by)}<span><b>${esc(e.by)}</b> ${e.k === "d" ? "ha disegnato" : i ? "ha visto" : "ha scritto"}${e.auto ? " (tempo scaduto)" : ""}</span>`;
      body = `<div class="show"><p>Il foglio di <b>${esc(s.owner)}</b> · passaggio ${i + 1} di ${s.total}</p>
        <p class="said">${said}</p>${e.k === "d" ? paper(e.v) : `<div class="event">${esc(e.v)}</div>`}</div>`;
      keys = go(s.shown < s.total ? "Avanti" : "Al voto");
    } else if (s.phase === "voto" || s.phase === "esito") {
      const best = s.votes ? Math.max(...s.votes) : 0;
      const cards = `<div class="cards">${s.entries.map((e, i) => `<div class="card ${best && s.votes[i] === best ? "top" : ""}">
        <div class="h">${face(e.by)}<span class="n">${esc(e.by)}</span></div>${e.k === "d" ? paper(e.v) : esc(e.v)}
        ${s.votes ? `<div class="v">${s.votes[i] ? "+" + s.votes[i] : ""}</div>` : ""}</div>`).join("")}</div>`;
      if (s.phase === "voto") {
        body = `<p class="mid">Qual è il passaggio più divertente? Lo votate sul telefono. Hanno votato <b>${s.done.length} su ${s.total}</b></p>${cards}${clock}`;
        keys = key("salta", "Chiudi il voto", "c3") + key("lobby", "Interrompi la partita", "c3");
      } else {
        body = `<p class="mid">Ecco i voti per il foglio di <b>${esc(s.owner)}</b></p>${cards}${board}`;
        keys = go(s.sheet + 1 < s.total ? "Prossimo foglio" : "Vai alla classifica");
      }
    } else {
      stage = "Classifica finale";
      const top = ranking.filter((p) => rank(p) === 1).map((p) => esc(p.name));
      const place = (p) => (p ? `<div class="p${rank(p)}">${face(p.name)}<span class="n">${esc(p.name)}</span><div class="base"><strong>${rank(p)}°</strong>${p.score} ${p.score === 1 ? "punto" : "punti"}</div></div>` : "");
      body = `<div class="mid"><div class="big" style="margin-top:0">${!top.length ? "Partita finita" : top.length > 3 ? `Pari merito in ${top.length}` : top.length > 1 ? "Pari: " + top.join(", ") : "Ha vinto " + top[0]}</div></div>
        <div class="podium">${place(ranking[1])}${place(ranking[0])}${place(ranking[2])}</div>${ranking.length > 3 ? list(ranking.slice(3)) : ""}`;
      // "Cambia gioco" riporta alla sala, dove si scelgono gioco e modalità.
      keys = start("Gioca ancora").replace("c4", "c2") + key("gioco", "Cambia gioco", "c2", `data-g="${s.game}"`);
    }
    const dots = steps ? `<span class="dots">${Array.from({ length: steps }, (_, i) => `<i class="${i < step ? "past" : ""}"></i>`).join("")}</span>` : "";
    return `<header><span class="logo">${icon(s.game)}</span><h1>${game.name}</h1><span class="stage">${stage}</span>${dots}</header>
      <div class="body">${body}</div><div class="keys">${keys}</div><p id="e" role="status"></p>`;
  }

  async function openGame(game) {
    const join = await gameOp("apri");
    if (!join?.ok) { toast("Non riuscito: " + (join?.error || "servizio non raggiungibile"), 6000, "warn"); return; }
    // Sala già aperta su un altro gioco: si cambia, ma una partita in corso ha la precedenza.
    let first = join, playing = false;
    if (game && join.game !== game) {
      const r = await gameOp("gioco", { game });
      if (r?.ok && r.open) first = r; else playing = true;
    }
    closeMenu(); closeKeyboard();
    kbHost = document.createElement("salotto-game");
    kbRoot = kbHost.attachShadow({ mode: "closed" });
    const root = kbRoot;
    root.innerHTML = `<style>${KB_CSS}${GAME_CSS}</style><div class="wrap"><div class="panel"></div></div>`;
    const panel = root.querySelector(".panel");
    let drawn = "", sure = null, sureTimer = 0, state = first, ended = false, shown = "", seen = "", until = 0;
    // Il tempo lo tiene il mini PC; tra una risposta e l'altra il conto alla rovescia scorre da solo.
    const showTime = () => {
      const t = root.getElementById("t");
      if (!t) return;
      const left = Math.max(0, (until - performance.now()) / 1000);
      t.textContent = Math.ceil(left);
      const bar = root.getElementById("tb");
      if (!bar) return;
      bar.style.transform = `scaleX(${Math.min(1, left / state.time)})`;
      t.parentElement.classList.toggle("low", left <= 5);
    };
    const draw = () => {
      if (state.left != null) until = performance.now() + state.left * 1000;
      const key = JSON.stringify([{ ...state, left: 0 }, sure]);
      if (key === drawn) return;
      drawn = key;
      const b = root.activeElement, error = root.getElementById("e")?.textContent || "";
      const focused = b && `[data-k="${b.dataset.k}"]` + ["m", "g", "t"].map((d) => (b.dataset[d] ? `[data-${d}="${b.dataset[d]}"]` : "")).join("");
      panel.style.setProperty("--c", GAMES[state.game].color);
      panel.innerHTML = gameHtml(state, join, sure);
      // Con tanti giocatori o quattro giochi il pannello è più alto del previsto: si rimpicciolisce quanto basta.
      root.host.style.setProperty("--k", Math.min(1, (innerWidth - 16) / panel.offsetWidth, (innerHeight - 16) / panel.offsetHeight));
      root.getElementById("e").textContent = error;
      // Vista nuova: il fuoco va sul pulsante che manda avanti il gioco.
      const view = state.game + state.phase, scene = [view, state.round, state.n, state.sheet, state.shown].join();
      if (scene !== seen) panel.querySelector(".body").classList.add("new"); // solo a scena nuova, non a ogni risposta arrivata
      seen = scene;
      const next = (view === shown && focused && root.querySelector(focused)) || root.querySelector("[data-main]") || root.querySelector("button");
      shown = view;
      next?.focus();
      showTime();
    };
    const take = (s) => {
      if (kbRoot !== root) return;
      if (s?.ok && s.open) { state = s; draw(); }
      else if (s?.ok) { ended = true; closeKeyboard(); toast("Partita terminata", 4000, "games"); }
      else root.getElementById("e").textContent = "Non riuscito: " + (s?.error || "servizio non raggiungibile");
    };
    const timer = setInterval(async () => take(await gameOp("stato")), 1000);
    const ticker = setInterval(showTime, 250);
    kbClosed = () => {
      clearInterval(timer); clearInterval(ticker); clearTimeout(sureTimer);
      if (!ended) toast("Partita in pausa: riapri il gioco dal menu per continuare", 5000, "games");
    };
    panel.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const k = b.dataset.k;
      // Una pressione per sbaglio rovinerebbe il round o la partita.
      if (GAME_SURE.has(k) && sure !== k) {
        sure = k;
        clearTimeout(sureTimer);
        sureTimer = setTimeout(() => { sure = null; draw(); }, 5000);
        draw();
        return;
      }
      sure = null;
      root.getElementById("e").textContent = "";
      const r = await gameOp(k === "salta" ? "avanti" : k, { mode: b.dataset.m, game: b.dataset.g, time: b.dataset.t });
      if (k === "chiudi" && r?.ok) { ended = true; if (kbRoot === root) closeKeyboard(); toast("Partita terminata", 4000, "games"); return; }
      take(r);
    });
    applyFit();
    mount(kbHost);
    setKeysMode(true);
    draw(); // dopo mount: fuori dalla pagina il fuoco non si può dare
    if (playing) root.getElementById("e").textContent = `Prima finite o interrompete la partita a ${GAMES[state.game].name}.`;
  }

  // ---------- File: chiavette USB e memoria del mini PC ----------
  // L'elenco lo fa il mini PC (media.py), che apre i file in mpv come i video di YouTube.
  const MEDIA_CSS = `
    .panel { box-sizing: border-box; width: 940px; }
    p { margin: 0 0 12px; font-size: 23px; font-weight: 400; color: var(--muted); overflow-wrap: anywhere; }
    .list { display: flex; flex-direction: column; gap: 6px; height: 416px; overflow-y: auto; scrollbar-width: none; }
    .list button { flex: none; justify-content: flex-start; gap: 16px; min-height: 58px; padding: 0 20px; font-size: 25px; }
    .list svg { font-size: 30px; }
    .list .n { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
    .list .i { flex: none; font-size: 21px; font-weight: 400; opacity: .75; }
    .list .none { margin: auto; text-align: center; }
    .keys { grid-template-columns: 1fr 1fr; font-size: 26px; margin-top: 16px; }
    #e { min-height: 30px; margin: 12px 0 0; color: var(--text); }
  `;
  const MEDIA_ICONS = { fonte: "system", cartella: "media", video: "player", audio: "audio", immagine: "screen", su: "back" };
  const mediaOp = (cmd, opts = {}) => chrome.runtime.sendMessage({ type: "tv", op: "media", cmd, ...opts })
    .catch((e) => ({ ok: false, error: String(e) }));
  const clockText = (s) => `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

  async function openMedia() {
    const first = await mediaOp("elenco");
    if (!first?.ok) { toast("Non riuscito: " + (first?.error || "servizio non raggiungibile"), 6000, "warn"); return; }
    closeMenu(); closeKeyboard();
    kbHost = document.createElement("salotto-media");
    kbRoot = kbHost.attachShadow({ mode: "closed" });
    const root = kbRoot;
    root.innerHTML = `<style>${KB_CSS}${MEDIA_CSS}</style><div class="wrap"><div class="panel">
      <h1>File</h1><p id="w"></p><div class="list"></div>
      <div class="keys"><button data-k="up">Indietro</button><button data-k="close">Chiudi</button></div>
      <p id="e" role="status"></p></div></div>`;
    const list = root.querySelector(".list"), note = (t) => { root.getElementById("e").textContent = t; };
    let view = first, ask = null, drawn = "", busy = false;
    const row = (kind, name, info, data) => {
      const b = document.createElement("button");
      b.innerHTML = `${icon(MEDIA_ICONS[kind])}<span class="n"></span><span class="i"></span>`;
      b.querySelector(".n").textContent = name;
      b.querySelector(".i").textContent = info || "";
      Object.assign(b.dataset, data);
      return b;
    };
    const draw = (focus) => {
      const key = JSON.stringify([view, ask]);
      if (key === drawn) return;
      drawn = key;
      const keep = focus ?? root.activeElement?.dataset.i;
      root.getElementById("w").textContent = ask ? ask.name : view.path ? view.title : view.usb
        ? "Scegli da dove guardare." : "Nessuna chiavetta collegata: inseriscila e comparirà qui.";
      root.querySelector('[data-k="up"]').textContent = ask ? "Annulla" : view.path ? "Cartella sopra" : "Aggiorna";
      if (ask) {  // film già iniziato: da dove ripartire
        list.replaceChildren(row("video", "Riprendi da " + clockText(ask.resume), "", { i: 0, t: ask.resume }), row("su", "Dall'inizio", "", { i: 1, t: 0 }));
      } else {
        const rows = view.items.map((it, i) => row(it.kind, it.name, it.resume ? "visto fino a " + clockText(it.resume) : it.info, { i }));
        if (!rows.length) rows.push(Object.assign(document.createElement("p"), { className: "none", textContent: "Qui non ci sono film, musica o foto." }));
        if (view.more) rows.push(Object.assign(document.createElement("p"), { className: "none", textContent: `…e altri ${view.more}: dividili in cartelle per vederli.` }));
        list.replaceChildren(...rows);
      }
      (list.querySelector(`button[data-i="${keep ?? 0}"]`) || list.querySelector("button") || root.querySelector('[data-k="up"]')).focus();
    };
    const go = async (opts, focus) => {
      if (busy) return;
      busy = true; note("");
      const r = await mediaOp("elenco", opts);
      busy = false;
      if (kbRoot !== root) return;
      if (r?.ok) { view = r; ask = null; draw(focus ?? 0); }
      else note("Non riuscito: " + (r?.error || "servizio non raggiungibile"));
    };
    const play = async (it, t) => {
      if (busy) return;
      busy = true; note("Apro " + it.name + "…");
      const r = await mediaOp("apri", { path: it.path, t });
      busy = false;
      if (kbRoot !== root) return;
      note(r?.ok ? "" : "Non riuscito: " + (r?.error || "servizio non raggiungibile"));
      if (r?.ok && ask) { ask = null; draw(view.items.indexOf(it)); }
    };
    const up = () => {
      if (ask) { const i = view.items.indexOf(ask); ask = null; draw(i); return true; }
      if (!view.path) return false;
      const from = view.path;  // tornando su, il fuoco resta sulla cartella da cui si esce
      mediaOp("elenco", { path: view.parent }).then((r) => {
        if (kbRoot !== root) return;
        if (!r?.ok) { view = first; ask = null; draw(0); go({}); return; }  // chiavetta staccata: si torna all'inizio
        view = r; draw(Math.max(0, r.items.findIndex((it) => it.path === from)));
      });
      return true;
    };
    kbBack = up;
    // All'inizio l'elenco si aggiorna da solo: una chiavetta appena inserita compare senza fare nulla.
    const timer = setInterval(async () => {
      if (view.path || ask || busy) return;
      const r = await mediaOp("elenco");
      if (kbRoot === root && r?.ok && !view.path && !ask && !busy) { view = r; draw(); }
    }, 3000);
    kbClosed = () => clearInterval(timer);
    root.querySelector(".panel").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.k === "close") return closeKeyboard();
      if (b.dataset.k === "up") { if (!up()) go({}); return; }
      if (ask) return play(ask, +b.dataset.t);
      const it = view.items[+b.dataset.i];
      if (it.kind === "fonte") go(it.path ? { path: it.path } : { dev: it.dev });
      else if (it.kind === "cartella") go({ path: it.path });
      else if (it.resume) { ask = it; draw(0); }
      else play(it, 0);
    });
    applyFit();
    mount(kbHost);
    setKeysMode(true);
    draw(0); // dopo mount: fuori dalla pagina il fuoco non si può dare
  }

  function openKeyboard() {
    closeMenu(); closeKeyboard();
    const keys = "1234567890qwertyuiopasdfghjklèzxcvbnmàòù".split("");
    kbHost = document.createElement("salotto-keyboard");
    kbRoot = kbHost.attachShadow({ mode: "closed" });
    kbRoot.innerHTML = `<style>${KB_CSS}</style><div class="wrap"><div class="panel">
      <h1>Cerca su YouTube</h1>
      <div class="field" id="f"></div>
      <div class="keys">
        ${keys.map((k) => `<button data-k="${k}">${k}</button>`).join("")}
        <button class="space" data-k=" ">Spazio</button>
        <button class="wide" data-k="erase">${icon("erase")}Cancella</button>
        <button class="wide" data-k="enter">${icon("search")}Cerca</button>
      </div>
      <div class="hint">Frecce + OK, oppure punta e clicca · Indietro per chiudere</div></div></div>`;
    applyFit();
    mount(kbHost);
    let text = "";
    const field = kbRoot.getElementById("f");
    const render = () => (field.textContent = text);
    kbType = (ch) => { text += ch; render(); };
    kbErase = () => { text = text.slice(0, -1); render(); };
    kbRoot.querySelector(".wrap").addEventListener("click", (e) => {
      if (e.target.classList.contains("wrap")) closeKeyboard();
    });
    kbRoot.querySelectorAll("button[data-k]").forEach((b) => b.addEventListener("click", () => {
      const k = b.dataset.k;
      if (k === "erase") kbErase();
      else if (k === "enter") {
        const q = text.trim();
        closeKeyboard();
        if (q) location.assign("https://www.youtube.com/results?search_query=" + encodeURIComponent(q));
      } else kbType(k);
    }));
    setKeysMode(true);
    kbRoot.querySelector("button")?.focus();
  }

  // ---------- Indietro / Home ----------
  function goBack() {
    if (menuHost) { if (menuPage !== "main") showPage("main"); else closeMenu(); return; }
    if (kbHost) { if (!kbBack?.()) closeKeyboard(); return; }
    if (document.fullscreenElement) { document.exitFullscreen(); return; }
    if (globalThis.Salotto.siteBack?.()) return;
    if (history.length > 1) history.back();
    else location.assign(homeUrl());
  }
  const goHome = () => { closeMenu(); closeKeyboard(); location.assign(homeUrl()); };

  // ---------- Tasti ----------
  let backTimer = null, backLong = false;
  const stop = (e) => { e.preventDefault(); e.stopImmediatePropagation(); };

  function onKeyDown(e) {
    // Dentro menu o tastiera: frecce e OK li gestisce Salotto.
    const root = menuRoot || kbRoot;
    if (root) {
      const buttons = [...root.querySelectorAll("button")];
      if (DIRS[e.key]) {
        const cur = root.activeElement || buttons[0], dir = DIRS[e.key];
        // Nella tastiera sinistra/destra restano sulla stessa riga (i tasti larghi sfalsano i centri).
        const sideways = kbRoot && (e.key === "ArrowLeft" || e.key === "ArrowRight");
        const pool = sideways ? buttons.filter((b) => b.offsetTop === cur.offsetTop) : buttons;
        const next = !root.activeElement ? buttons[0] : menuRoot ? menuNext(cur, dir) : pickNext(cur, pool, dir);
        setKeysMode(true);
        next && next.focus();
        stop(e); return;
      }
      if (e.key === "Enter") { root.activeElement?.click(); stop(e); return; }
      if (kbRoot && e.key === "Backspace") { kbErase?.(); stop(e); return; }
      if (kbRoot && e.key.length === 1 && !e.ctrlKey && !e.altKey) { kbType?.(e.key); stop(e); return; }
      if (e.key === "Escape") { closeMenu(); closeKeyboard(); stop(e); return; }
    }

    if (e.key === "F8") { stop(e); if (!e.repeat) toggleMenu(); return; }
    if (e.key === "F9" && e.shiftKey) { stop(e); if (!e.repeat) goHome(); return; }
    if (e.key === "F9") {
      stop(e);
      if (e.repeat || backTimer) return;
      backLong = false;
      backTimer = setTimeout(() => { backLong = true; goHome(); }, LONG_PRESS_MS);
      return;
    }

    if (DIRS[e.key] && globalThis.Salotto.siteArrow?.(e, DIRS[e.key])) stop(e);
  }

  function onKeyUp(e) {
    if (e.key !== "F9") return;
    stop(e);
    if (backTimer) {
      clearTimeout(backTimer); backTimer = null;
      if (!backLong) goBack();
    }
  }

  // Il tasto OK del telecomando è un clic sinistro nel punto del cursore. Se con le frecce
  // è stato scelto qualcosa (pulsante del menu/tastiera o elemento evidenziato nella pagina)
  // e il cursore è altrove, il clic vale per l'elemento scelto.
  // Il mousedown fuori dal menu toglierebbe il fuoco al pulsante scelto prima che arrivi il clic.
  addEventListener("mousedown", (e) => {
    const root = menuRoot || kbRoot, host = menuHost || kbHost;
    if (!e.isTrusted || !root) return;
    if (keysMode && root.activeElement) stop(e);
    else if (e.target === host) e.preventDefault(); // col puntatore il fuoco non deve restare sul pulsante cliccato
  }, true);
  addEventListener("click", (e) => {
    if (!e.isTrusted) return;
    const root = menuRoot || kbRoot;
    let target = null;
    if (root) {
      if (keysMode && root.activeElement) target = root.activeElement;
    } else {
      const marked = document.querySelector(".salotto-focus");
      if (marked && isVisible(marked) && !marked.contains(e.target)) target = marked;
    }
    if (!target) return;
    stop(e);
    target.click();
  }, true);

  addEventListener("keydown", onKeyDown, true);
  addEventListener("keyup", onKeyUp, true);

  // Comandi del telecomando arrivati come scorciatoie dell'estensione (vedi background.js).
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type !== "remote") return;
    if (msg.action === "back") goBack();
    else if (msg.action === "home") goHome();
    else if (msg.action === "menu") toggleMenu();
  });

  globalThis.Salotto = {
    pickNext, focusEl, isVisible, openMenu, closeMenu, settings,
    isYouTube, siteBack: null, siteArrow: null,
  };
})();
