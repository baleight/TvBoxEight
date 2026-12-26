// TvBoxEight — telecomando e menu comuni a tutti i siti.
//
// Tasti (keyd sul mini PC -> scorciatoie dell'estensione, vedi background.js):
//   tasto casa/indietro breve -> Alt+Shift+K -> messaggio {action:"back"}
//   tasto casa/indietro lungo -> Alt+Shift+H -> messaggio {action:"home"}
//   tasto menu                -> Alt+Shift+M -> messaggio {action:"menu"}
// F8/F9 restano supportati da tastiera (F8 menu, F9 indietro, tenuto = Home).
//
// Menu: mezzaluna nell'angolo in alto a sinistra. Si apre portando il cursore
// nell'angolo (breve sosta) o col tasto menu; si chiude allontanandosi o con Indietro.
(() => {
  if (globalThis.Salotto) return;
  const { THEME, icon, mount, toast } = globalThis.SalottoUI;

  const LONG_PRESS_MS = 700;
  const HOMES = { "www.instagram.com": "https://www.instagram.com/" };
  const DEFAULT_HOME = "https://www.youtube.com/";
  const homeUrl = () => HOMES[location.host] || DEFAULT_HOME;
  const isYouTube = location.host.endsWith("youtube.com");

  // ---------- Navigazione spaziale generica ----------
  function isVisible(el) {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return false;
    if (r.bottom < 0 || r.top > innerHeight * 3 || r.right < 0 || r.left > innerWidth) return false;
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
    back: () => goBack(),
    home: () => location.assign(homeUrl()),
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
    games: () => openGame(),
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
  const KEEP_OPEN = new Set(["zoomIn", "zoomOut", "extra", "player", "castApp"]);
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
    (fanHost || kbHost)?.classList.toggle("keys", on);
    if (!on) (fanRoot || kbRoot)?.activeElement?.blur();
  }
  addEventListener("mousemove", (e) => {
    if (!keysMode || !(fanHost || kbHost)) return;
    if (!moveFrom) { moveFrom = [e.screenX, e.screenY]; return; }
    if (Math.hypot(e.screenX - moveFrom[0], e.screenY - moveFrom[1]) >= POINTER_MOVE_PX) setKeysMode(false);
  }, { passive: true, capture: true });

  // ---------- Menu a mezzaluna ----------
  // Pulsanti su tre archi concentrici attorno all'angolo in alto a sinistra.
  // Angolo 0° = lungo il bordo alto, 90° = lungo il bordo sinistro.
  // Raggi scelti perché tra due pulsanti vicini sullo stesso arco ci siano almeno ~120 px.
  const MENU = {
    main: [
      { r: 240, items: ["back", "home", "search"] },
      { r: 385, items: ["subs", "history", "extra", "reload"] },
      { r: 530, items: ["screen", "audio", "speed", "cast", "games", "system"] },
    ],
    screen: [
      { r: 240, items: ["menuMain"] },
      { r: 385, items: ["fullscreen", "zoomOut", "zoomIn", "player", "castApp"] },
    ],
    system: [
      { r: 240, items: ["menuMain"] },
      { r: 385, items: ["terminal", "kiosk", "suspend", "reboot", "poweroff"] },
    ],
  };
  let fanPage = "main";
  // Testo dei pulsanti; l'icona ha lo stesso nome del pulsante (vedi ui.js).
  const LABELS = {
    back: "Indietro", home: "Home", search: "Cerca",
    subs: "Iscrizioni", fullscreen: "Schermo intero", history: "Cronologia",
    extra: () => (extraOn() ? "Nascondi altro" : "Altri video"),
    zoomOut: "Più piccolo", zoomIn: "Più grande", reload: "Ricarica",
    screen: "Schermo", audio: "Sistema audio", speed: "Test internet",
    cast: () => (settings.cast === "wvc" ? "Web Video Caster" : "Invia dal telefono"),
    castApp: () => (settings.cast === "wvc" ? "App: Web Video Caster" : "App: TvBox Eight"), system: "Sistema",
    games: "Giochi",
    terminal: "Terminale", kiosk: "Riavvia browser", suspend: "Riposo", reboot: "Riavvia PC", poweroff: "Spegni",
    menuMain: "Menu",
    player: () => (settings.mpv ? "Lettore: TV" : "Lettore: YouTube"),
  };
  const ICONS = { menuMain: "back" };
  const phoneIcon = () => (settings.cast === "wvc" ? "cast" : "phone");
  const iconOf = (id) => (id === "cast" || id === "castApp" ? phoneIcon() : ICONS[id] || id);
  const RADIUS = 620; // raggio del fondo a quarto di cerchio
  const BTN = 112;    // diametro dei pulsanti

  // Con lo zoom della pagina lo spazio in px CSS diminuisce: menu e tastiera si rimpiccioliscono
  // quanto basta per restare interi sullo schermo.
  const fit = (w, h) => Math.min(1, (innerWidth - 16) / w, (innerHeight - 16) / h);
  function applyFit() {
    fanHost?.style.setProperty("--k", fit(RADIUS, RADIUS));
    kbHost?.style.setProperty("--k", fit(KB_W, KB_H));
  }
  addEventListener("resize", applyFit);

  const MENU_CSS = THEME + `
    .fan { position: fixed; left: 0; top: 0; box-sizing: border-box; width: ${RADIUS}px; height: ${RADIUS}px;
           z-index: 2147483647; border-bottom-right-radius: 100%; background: var(--surface);
           border: solid var(--line); border-width: 0 2px 2px 0;
           transform-origin: 0 0; scale: var(--k, 1); animation: open .16s ease-out;
           font: 600 17px/1.08 var(--font); color: var(--text); }
    @keyframes open { from { transform: translate(-40px, -40px); opacity: 0; } }
    button { all: unset; position: absolute; box-sizing: border-box; width: ${BTN}px; height: ${BTN}px;
             margin: ${-BTN / 2}px 0 0 ${-BTN / 2}px; border-radius: 50%; background: var(--button);
             display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
             text-align: center; cursor: pointer; transition: transform .1s; }
    button svg { font-size: 34px; }
    button .t { max-width: 90px; }
    :host(:not(.keys)) button:not(.armed):hover, button:focus { background: var(--accent); color: var(--on-accent); transform: scale(1.08); }
    button.armed, button.armed:hover, button.armed:focus { background: var(--danger); color: #fff; outline: 3px solid #fff; outline-offset: -2px; }
  `;

  let fanHost = null, fanRoot = null, fanByPointer = false;

  function fanButtons() { return fanRoot ? [...fanRoot.querySelectorAll("button")] : []; }

  function closeMenu() { fanHost?.remove(); fanHost = fanRoot = null; fanPage = "main"; armed = null; }

  function renderFan() {
    const fan = fanRoot.querySelector(".fan");
    fan.innerHTML = "";
    for (const ring of MENU[fanPage]) {
      const n = ring.items.length;
      ring.items.forEach((id, i) => {
        // Angolo minimo perché il pulsante non esca dal bordo alto/sinistro dello schermo,
        // poi distribuzione uniforme fino all'angolo simmetrico.
        const minDeg = (Math.asin((BTN / 2 + 8) / ring.r) * 180) / Math.PI;
        const deg = n === 1 ? 45 : minDeg + ((90 - 2 * minDeg) * i) / (n - 1);
        const a = (deg * Math.PI) / 180;
        const label = LABELS[id];
        const b = document.createElement("button");
        b.dataset.a = id;
        b.style.left = ring.r * Math.cos(a) + "px";
        b.style.top = ring.r * Math.sin(a) + "px";
        b.classList.toggle("armed", armed === id);
        b.innerHTML = `${icon(iconOf(id))}<span class="t">${armed === id ? "Sicuro? Premi OK" : typeof label === "function" ? label() : label}</span>`;
        b.addEventListener("click", () => runAction(id));
        fan.appendChild(b);
      });
    }
  }

  // Ridisegna i pulsanti (etichette cambiate) tenendo il fuoco dov'era.
  function rerender() {
    const focused = fanRoot?.activeElement?.dataset.a;
    renderFan();
    if (focused) fanRoot.querySelector(`button[data-a="${focused}"]`)?.focus();
  }

  function showPage(page) {
    const hadFocus = !!fanRoot.activeElement;
    fanPage = page;
    renderFan();
    if (hadFocus) fanButtons()[0]?.focus();
  }

  function runAction(id) {
    if (PAGES[id]) { armed = null; showPage(PAGES[id]); return; }
    if (CONFIRM.has(id) && armed !== id) {
      armed = id;
      clearTimeout(armedTimer);
      armedTimer = setTimeout(() => { if (armed === id) { armed = null; if (fanRoot) rerender(); } }, 5000);
      rerender();
      return;
    }
    if (KEEP_OPEN.has(id)) {
      ACTIONS[id]();
      const focused = fanRoot?.activeElement?.dataset.a;
      renderFan();
      if (focused) fanRoot.querySelector(`button[data-a="${focused}"]`)?.focus();
      return;
    }
    closeMenu();
    ACTIONS[id]();
  }

  function openMenu({ focusFirst = true } = {}) {
    if (fanHost) return;
    fanByPointer = !focusFirst;
    closeKeyboard();
    fanHost = document.createElement("salotto-menu");
    fanRoot = fanHost.attachShadow({ mode: "closed" });
    fanRoot.innerHTML = `<style>${MENU_CSS}</style><div class="fan"></div>`;
    renderFan();
    applyFit();
    mount(fanHost);
    setKeysMode(focusFirst);
    if (focusFirst) fanButtons()[0]?.focus();
  }

  const toggleMenu = () => (fanHost ? closeMenu() : openMenu());

  // Apertura col cursore: angolo in alto a sinistra, breve sosta.
  const CORNER_PX = 14, CORNER_DWELL_MS = 250;
  let cornerTimer = null;
  addEventListener("mousemove", (e) => {
    const inCorner = e.clientX <= CORNER_PX && e.clientY <= CORNER_PX;
    if (inCorner && !fanHost && !cornerTimer) {
      cornerTimer = setTimeout(() => { cornerTimer = null; openMenu({ focusFirst: false }); }, CORNER_DWELL_MS);
    } else if (!inCorner && cornerTimer) {
      clearTimeout(cornerTimer); cornerTimer = null;
    }
    // Chiusura: cursore lontano dalla mezzaluna (solo se aperta col cursore: aperta col tasto
    // menu, il tremolio dell'air mouse lontano dall'angolo la chiuderebbe subito).
    if (fanHost && fanByPointer && Math.hypot(e.clientX, e.clientY) > RADIUS * fit(RADIUS, RADIUS) + 60) closeMenu();
  }, { passive: true, capture: true });
  document.addEventListener("fullscreenchange", () => {
    // Riaggancia il menu dentro/fuori dall'elemento a schermo intero.
    if (fanHost) mount(fanHost);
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

  function closeKeyboard() {
    kbHost?.remove(); kbHost = kbRoot = kbType = kbErase = null;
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

  // ---------- Giochi: Impostore ----------
  // La partita vive sul mini PC (giochi.py): qui si mostra e si comanda. Indietro nasconde il
  // pannello senza chiudere la partita, che si riprende riaprendo "Giochi"; la chiude "Termina".
  const GAME_CSS = `
    .panel { box-sizing: border-box; width: 940px; }
    p { margin: 0 0 12px; font-size: 24px; font-weight: 400; color: var(--muted); }
    b { color: var(--text); }
    .cols { display: flex; align-items: flex-start; gap: 26px; margin-bottom: 8px; }
    .qr { flex: none; width: 230px; text-align: center; font-size: 21px; color: var(--muted); font-weight: 400; }
    .qr svg { width: 230px; height: 230px; border-radius: 12px; stroke: none; margin-bottom: 8px; }
    .who { flex: 1; min-width: 0; overflow-wrap: anywhere; }
    .big { margin: 18px 0; font-size: 44px; line-height: 1.2; color: var(--accent); overflow-wrap: anywhere; }
    ul { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-wrap: wrap; gap: 8px; }
    li { padding: 4px 16px; border-radius: 999px; background: var(--button); font-size: 24px; }
    li.away { opacity: .4; }
    .keys { grid-template-columns: repeat(3, 1fr); font-size: 26px; margin-top: 16px; }
    .two { grid-column: span 2; }
    button.on { outline: 3px solid var(--accent); outline-offset: -3px; }
    button.on:focus, :host(:not(.keys)) button.on:hover { outline-color: #fff; }
    button.armed, button.armed:hover, button.armed:focus { background: var(--danger); color: #fff; }
    #e { min-height: 30px; margin: 12px 0 0; color: var(--text); }
  `;
  const GAME_MODES = {
    facile: ["Facile", "l'impostore riceve un aiuto e sa di esserlo."],
    confusa: ["Confusing", "l'impostore riceve una parola simile e non sa di esserlo."],
    difficile: ["Difficile", "l'impostore non riceve niente e sa di esserlo."],
  };
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const gameOp = (cmd, mode) => chrome.runtime.sendMessage({ type: "tv", op: "game", cmd, mode })
    .catch((e) => ({ ok: false, error: String(e) }));

  function gameHtml(s, join, sure) {
    const present = s.players.filter((p) => !p.away).length;
    const people = s.players.length
      ? `<ul>${s.players.map((p) => `<li class="${p.away ? "away" : ""}">${esc(p.name)}${p.host ? " ★" : ""}</li>`).join("")}</ul>`
      : "<p>Ancora nessuno.</p>";
    const modes = Object.entries(GAME_MODES).map(([id, [name]]) =>
      `<button data-k="modo" data-m="${id}" class="${s.mode === id ? "on" : ""}">${name}</button>`).join("");
    const end = `<button data-k="chiudi" class="${sure === "chiudi" ? "armed" : ""}">${sure === "chiudi" ? "Sicuro? Premi OK" : "Termina la partita"}</button>`;
    const pick = `<p><b>${GAME_MODES[s.mode][0]}:</b> ${GAME_MODES[s.mode][1]}</p>`;
    const qr = (rows, label, text) => (rows?.length ? `<div class="qr">${qrSvg(rows, label)}${text}</div>` : "");
    let body, keys;
    if (s.phase === "attesa") {
      const codes = qr(join.wifi_qr, "Codice QR per entrare nel Wi-Fi", `1. Entra nel Wi-Fi<br><b>${esc(join.wifi)}</b>`)
        + qr(join.qr, "Codice QR per entrare nella partita", join.wifi_qr?.length ? "2. Entra nella partita" : "Entra nella partita");
      body = `<div class="cols">${codes}<div class="who">
          <p>Inquadra ${join.wifi_qr?.length ? "i codici" : "il codice"} con la fotocamera del telefono. Serve lo stesso Wi-Fi della TV.</p>
          <p>Senza fotocamera: <b>${esc(join.address)}/gioco#c=${esc(join.code)}</b></p>
          <p>Giocatori (${present}):</p>${people}</div></div>${pick}`;
      keys = `${modes}<button data-k="avvia" class="two">${present < s.min ? `Servono ${s.min} giocatori` : "Inizia"}</button>${end}`;
    } else if (s.phase === "round") {
      body = `<p>Round ${s.round} · modalità ${GAME_MODES[s.mode][0].toLowerCase()}</p>
        <p>Sul telefono tieni premuta la carta per vedere la tua parola. A turno dite una parola che c'entra, senza svelarla.</p>
        <div class="big">Inizia a parlare: ${esc(s.first)}</div>${people}`;
      keys = `<button data-k="svela" class="two ${sure === "svela" ? "armed" : ""}">${sure === "svela" ? "Sicuro? Premi OK" : "Svela l'impostore"}</button>${end}`;
    } else {
      const r = s.reveal;
      const had = r.mode === "facile" ? `Aveva l'aiuto: <b>${esc(r.had)}</b>`
        : r.mode === "confusa" ? `Aveva la parola: <b>${esc(r.had)}</b>` : "Non aveva nessuna parola.";
      body = `<div class="big">${r.impostor ? "L'impostore era " + esc(r.impostor) : "L'impostore è uscito dalla partita"}</div>
        <p>La parola era: <b>${esc(r.word)}</b>. ${had}</p>${people}${pick}`;
      keys = `${modes}<button data-k="avvia" class="two">Altro round</button>${end}`;
    }
    return `<h1>Impostore</h1>${body}<div class="keys">${keys}</div><p id="e" role="status"></p>`;
  }

  async function openGame() {
    const join = await gameOp("apri");
    if (!join?.ok) { toast("Non riuscito: " + (join?.error || "servizio non raggiungibile"), 6000, "warn"); return; }
    closeMenu(); closeKeyboard();
    kbHost = document.createElement("salotto-game");
    kbRoot = kbHost.attachShadow({ mode: "closed" });
    const root = kbRoot;
    root.innerHTML = `<style>${KB_CSS}${GAME_CSS}</style><div class="wrap"><div class="panel"></div></div>`;
    const panel = root.querySelector(".panel");
    let drawn = "", sure = null, sureTimer = 0, state = join;
    const draw = (first) => {
      const key = JSON.stringify([state.phase, state.round, state.mode, state.players, sure]);
      if (key === drawn) return;
      drawn = key;
      const b = root.activeElement, error = root.getElementById("e")?.textContent || "";
      const focused = b && `[data-k="${b.dataset.k}"]` + (b.dataset.m ? `[data-m="${b.dataset.m}"]` : "");
      panel.innerHTML = gameHtml(state, join, sure);
      root.getElementById("e").textContent = error;
      if (first) root.querySelector('[data-k="avvia"], [data-k="svela"]')?.focus();
      else if (focused) (root.querySelector(focused) || root.querySelector("button"))?.focus();
    };
    const take = (s) => {
      if (kbRoot !== root) return;
      if (s?.ok && s.open) { state = s; draw(); }
      else if (s?.ok) { ended = true; closeKeyboard(); toast("Partita terminata", 4000, "games"); }
      else root.getElementById("e").textContent = "Non riuscito: " + (s?.error || "servizio non raggiungibile");
    };
    let ended = false;
    const timer = setInterval(async () => take(await gameOp("stato")), 1500);
    kbClosed = () => {
      clearInterval(timer); clearTimeout(sureTimer);
      if (!ended) toast("Partita in pausa: riapri Giochi dal menu per continuare", 5000, "games");
    };
    panel.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const k = b.dataset.k;
      // Svela e Termina chiedono una seconda pressione: una per sbaglio rovinerebbe il round.
      if ((k === "svela" || k === "chiudi") && sure !== k) {
        sure = k;
        clearTimeout(sureTimer);
        sureTimer = setTimeout(() => { sure = null; draw(); }, 5000);
        draw();
        return;
      }
      sure = null;
      root.getElementById("e").textContent = "";
      const r = await gameOp(k, b.dataset.m);
      if (k === "chiudi" && r?.ok) { ended = true; if (kbRoot === root) closeKeyboard(); toast("Partita terminata", 4000, "games"); return; }
      take(r);
    });
    applyFit();
    mount(kbHost);
    setKeysMode(true);
    draw(true); // dopo mount: fuori dalla pagina il fuoco non si può dare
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
    if (fanHost) { if (fanPage !== "main") showPage("main"); else closeMenu(); return; }
    if (kbHost) { closeKeyboard(); return; }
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
    const root = fanRoot || kbRoot;
    if (root) {
      const buttons = [...root.querySelectorAll("button")];
      if (DIRS[e.key]) {
        const cur = root.activeElement || buttons[0];
        // Nella tastiera sinistra/destra restano sulla stessa riga (i tasti larghi sfalsano i centri).
        const sideways = kbRoot && (e.key === "ArrowLeft" || e.key === "ArrowRight");
        const pool = sideways ? buttons.filter((b) => b.offsetTop === cur.offsetTop) : buttons;
        const next = root.activeElement ? pickNext(cur, pool, DIRS[e.key]) : buttons[0];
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
    const root = fanRoot || kbRoot, host = fanHost || kbHost;
    if (!e.isTrusted || !root) return;
    if (keysMode && root.activeElement) stop(e);
    else if (e.target === host) e.preventDefault(); // col puntatore il fuoco non deve restare sul pulsante cliccato
  }, true);
  addEventListener("click", (e) => {
    if (!e.isTrusted) return;
    const root = fanRoot || kbRoot;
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
