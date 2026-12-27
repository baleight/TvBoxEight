// TvBoxEight — aspetto comune: colori, icone SVG e messaggi a comparsa.
// Caricato prima di remote.js e degli script dei singoli siti.
(() => {
  if (globalThis.SalottoUI) return;

  // Colori usati da menu, tastiera e messaggi (la selezione nelle pagine è in overlay.css).
  const THEME = `
    :host { all: initial;
      --surface: #14161a; --button: #282c34; --line: #3a3f4a; --text: #f5f6f8; --muted: #b4bac6;
      --accent: #ffb224; --on-accent: #1a1200; --danger: #c9303a;
      --font: "Noto Sans", system-ui, sans-serif; }
    svg { display: block; width: 1em; height: 1em; fill: none; stroke: currentColor; stroke-width: 2;
          stroke-linecap: round; stroke-linejoin: round; flex: none; }
  `;

  // Icone 24x24 a tratto unico.
  const PATHS = {
    back: '<path d="M19 12H5M12 5l-7 7 7 7"/>',
    home: '<path d="M3 11l9-8 9 8M5 9.5V21h14V9.5M10 21v-6h4v6"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M16 16l5 5"/>',
    subs: '<rect x="3" y="9" width="18" height="12" rx="2"/><path d="M5 5.5h14M8 2h8M10.5 12.5v5l4-2.5z"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3.5 2"/>',
    extra: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
    reload: '<path d="M20 11a8 8 0 1 0-2.3 6.7M20 4v7h-7"/>',
    screen: '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="3"/><circle cx="8" cy="17" r="3"/>',
    audio: '<path d="M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11"/>',
    mute: '<path d="M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5"/>',
    speed: '<path d="M4.5 18a9 9 0 1 1 15 0M12 14l4-5"/><circle cx="12" cy="14" r="1"/>',
    cast: '<path d="M3 8V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5M3 12a8 8 0 0 1 8 8M3 16a4 4 0 0 1 4 4M3 20h.01"/>',
    phone: '<rect x="3" y="2" width="10" height="20" rx="2"/><path d="M7 18.5h2M16 12h6M19 9l3 3-3 3"/>',
    system: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    fullscreen: '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    zoomOut: '<path d="M3 19L8.5 5 14 19M5 14h7M16.5 8H22"/>',
    zoomIn: '<path d="M3 19L8.5 5 14 19M5 14h7M16.5 8H22M19.25 5.25v5.5"/>',
    player: '<path d="M7 4l13 8-13 8z"/>',
    terminal: '<path d="M4 6l6 6-6 6M12 18h8"/>',
    kiosk: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M15 13a3.2 3.2 0 1 0 .2 2.8M15.5 11.5v2h-2"/>',
    reboot: '<path d="M4 12a8 8 0 0 1 13.7-5.6L20 9M20 4v5h-5M20 12a8 8 0 0 1-13.7 5.6L4 15M4 20v-5h5"/>',
    suspend: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
    poweroff: '<path d="M12 3v9M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    erase: '<path d="M9 5h11a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H9l-6-7zM12 9.5l5 5M17 9.5l-5 5"/>',
    skip: '<path d="M5 5l10 7-10 7zM19 5v14"/>',
    media: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM10.5 11v5l4-2.5z"/>',
    games: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 8h.01M16 8h.01M12 12h.01M8 16h.01M16 16h.01"/>',
    youtube: '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="M10 9v6l5-3z"/>',
    impostore: '<path d="M3 11h18M6 11l2-6h8l2 6"/><circle cx="7.5" cy="16" r="3"/><circle cx="16.5" cy="16" r="3"/><path d="M10.5 16h3"/>',
    crono: '<path d="M6 3h12M6 21h12M7 3c0 5 5 6 5 9s-5 4-5 9M17 3c0 5-5 6-5 9s5 4 5 9"/>',
    scarabocchio: '<path d="M4 20l1-5L16 4l4 4L9 19zM13.5 6.5l4 4M13 21h8"/>',
    chi: '<path d="M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-8l-5 4v-4H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M9.8 8.7a2.3 2.3 0 1 1 3.4 2c-.8.4-1.2.8-1.2 1.6M12 14.4h.01"/>',
    warn: '<path d="M12 4L2.5 20h19zM12 10v4.5M12 17.5h.01"/>',
  };
  const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${PATHS[name] || ""}</svg>`;

  const mount = (el) => (document.fullscreenElement || document.body || document.documentElement).appendChild(el);

  // Un messaggio alla volta, in basso a destra. ms = 0: resta finché non si chiama remove().
  let current = null;
  function toast(text, ms = 2200, iconName = null) {
    current?.remove();
    const host = document.createElement("salotto-toast");
    const root = host.attachShadow({ mode: "closed" });
    root.innerHTML = `<style>${THEME}
      .box { position: fixed; right: 32px; bottom: 90px; z-index: 2147483647; box-sizing: border-box;
             max-width: calc(100vw - 64px); display: flex; align-items: center; gap: 16px;
             padding: 16px 24px; border-radius: 16px; background: var(--surface); color: var(--text);
             border: 1px solid var(--line); font: 600 26px/1.3 var(--font); pointer-events: none;
             animation: in .16s ease-out; }
      svg { font-size: 32px; color: var(--accent); }
      @keyframes in { from { transform: translateY(12px); opacity: 0; } }
    </style><div class="box" role="status">${iconName ? icon(iconName) : ""}<span></span></div>`;
    root.querySelector("span").textContent = text;
    mount(host);
    current = host;
    if (ms) setTimeout(() => host.remove(), ms);
    return host;
  }

  globalThis.SalottoUI = { THEME, icon, mount, toast };
})();
