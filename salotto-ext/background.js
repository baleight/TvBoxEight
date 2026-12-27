// Salotto: zoom del browser per sito, comandato dal telecomando (overlay A+ / A-).
const DEFAULT_ZOOM = { "www.youtube.com": 1.0, "www.instagram.com": 1.25 };
const MIN = 0.5, MAX = 3.0;

function hostOf(url) {
  try { return new URL(url).host; } catch { return null; }
}

async function getZoomFor(host) {
  const { zoom = {} } = await chrome.storage.local.get("zoom");
  return zoom[host] ?? DEFAULT_ZOOM[host] ?? 1.0;
}

async function applyZoom(tabId, url) {
  const host = hostOf(url);
  if (!host) return;
  const z = await getZoomFor(host);
  try { await chrome.tabs.setZoom(tabId, z); } catch { /* pagine interne */ }
}

chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status === "loading" && tab.url) applyZoom(tabId, tab.url);
});

// ---------- Tasti del telecomando come scorciatoie del browser ----------
// keyd traduce il tasto indietro (clic destro dell'air mouse) in Alt+Shift+K (breve)
// o Alt+Shift+H (tenuto), e il tasto menu in Alt+Shift+M. Essendo comandi
// dell'estensione, Chromium li consegna qui su QUALSIASI pagina, anche quelle di
// altre estensioni (es. il pannello di Unhook) dove i content script non girano.
const HOME_URL = "https://www.youtube.com/";

chrome.commands.onCommand.addListener(async (command, tab) => {
  tab = tab || (await chrome.tabs.query({ active: true, lastFocusedWindow: true }))[0];
  if (!tab) return;
  const url = tab.url || "";
  // Pagine senza Salotto (pannello Unhook, pagine interne): Indietro/Home le chiudono o tornano a YouTube.
  if (!/^https?:/.test(url)) {
    const others = await chrome.tabs.query({});
    if (others.length > 1) await chrome.tabs.remove(tab.id);
    else await chrome.tabs.update(tab.id, { url: HOME_URL });
    return;
  }
  try {
    await chrome.tabs.sendMessage(tab.id, { type: "remote", action: command });
  } catch {
    // Content script non pronto (pagina in caricamento o di errore)
    if (command === "back") chrome.tabs.goBack(tab.id).catch(() => chrome.tabs.update(tab.id, { url: HOME_URL }));
    else if (command === "home") chrome.tabs.update(tab.id, { url: HOME_URL });
  }
});

// ---------- SponsorBlock leggero ----------
// API con privacy: si manda solo l'inizio (4 caratteri) dello SHA-256 dell'ID video
// e si filtra la risposta in locale. Risultato in cache per la sessione.
const SB_CATEGORIES = ["sponsor", "selfpromo", "interaction"];
const sbCache = new Map();

async function sponsorSegments(videoId) {
  if (sbCache.has(videoId)) return sbCache.get(videoId);
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(videoId))))
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  const url = `https://sponsor.ajay.app/api/skipSegments/${hash.slice(0, 4)}?categories=${encodeURIComponent(JSON.stringify(SB_CATEGORIES))}`;
  let segs = [];
  try {
    const r = await fetch(url);
    if (r.ok) {
      const list = await r.json();
      const entry = list.find((x) => x.videoID === videoId);
      segs = entry ? entry.segments.filter((s) => s.actionType === "skip").map((s) => s.segment) : [];
    }
  } catch { /* rete assente: nessun salto */ }
  sbCache.set(videoId, segs);
  return segs;
}

// ---------- Lettore TV: servizio locale salotto-yt (mpv) ----------
const TV_SERVICE = "http://127.0.0.1:7788";
const TV_HEADERS = { "X-Salotto": "1" }; // il servizio rifiuta chi non la manda

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const tab = sender.tab;
  if (!tab) return;
  if (msg.type === "sponsor") {
    sponsorSegments(msg.id).then(sendResponse);
    return true;
  }
  if (msg.type === "tv") {
    // Servizio locale salotto-yt (mpv): lo chiama il background perché le pagine non
    // possono raggiungere 127.0.0.1 (Private Network Access).
    if (msg.op === "system") {
      if (!["terminal", "kiosk", "reboot", "poweroff", "suspend"].includes(msg.cmd)) return;
      fetch(`${TV_SERVICE}/system?op=${msg.cmd}`, { headers: TV_HEADERS, signal: AbortSignal.timeout(15000) })
        .then((r) => r.json())
        .catch((e) => ({ ok: false, error: String(e) }))
        .then(sendResponse);
      return true;
    }
    if (["audio", "speedtest", "pair", "pair-status", "pair-close", "unpair"].includes(msg.op)) {
      fetch(`${TV_SERVICE}/${msg.op}`, { headers: TV_HEADERS, signal: AbortSignal.timeout(60000) })
        .then((r) => r.json())
        .catch((e) => ({ ok: false, error: String(e) }))
        .then(sendResponse);
      return true;
    }
    if (msg.op === "media") {
      // Pannello "File": elenco di una cartella (o delle chiavette) e avvio di un file in mpv.
      if (!["elenco", "apri"].includes(msg.cmd)) return;
      const q = new URLSearchParams({ op: msg.cmd });
      if (typeof msg.path === "string" && msg.path.length <= 4096) q.set("path", msg.path);
      if (/^\/dev\/[\w\/-]{1,64}$/.test(msg.dev || "")) q.set("dev", msg.dev);
      if (Number.isFinite(msg.t) && msg.t > 0) q.set("t", String(Math.floor(msg.t)));
      fetch(`${TV_SERVICE}/media?${q}`, { headers: TV_HEADERS, signal: AbortSignal.timeout(45000) })
        .then((r) => r.json())
        .catch((e) => ({ ok: false, error: String(e) }))
        .then(sendResponse);
      return true;
    }
    if (msg.op === "game") {
      // Pannello "Giochi": apre la partita, la segue e la comanda.
      if (!["apri", "stato", "gioco", "modo", "tempo", "avvia", "svela", "avanti", "lobby", "chiudi"].includes(msg.cmd)) return;
      const q = new URLSearchParams({ op: msg.cmd });
      if (["facile", "confusa", "difficile", "classico", "imprevisti", "breve", "lunga"].includes(msg.mode)) q.set("mode", msg.mode);
      if (["impostore", "crono", "scarabocchio", "chi"].includes(msg.game)) q.set("game", msg.game);
      if (["10", "20", "30"].includes(msg.time)) q.set("time", msg.time);
      fetch(`${TV_SERVICE}/gioco?${q}`, { headers: TV_HEADERS, signal: AbortSignal.timeout(15000) })
        .then((r) => r.json())
        .catch((e) => ({ ok: false, error: String(e) }))
        .then(sendResponse);
      return true;
    }
    if (!["play", "prefetch"].includes(msg.op) || !/^[\w-]{11}$/.test(msg.id || "")) return;
    const q = new URLSearchParams({ v: msg.id, t: String(msg.t || 0), sb: String(msg.sb ?? 1) });
    fetch(`${TV_SERVICE}/${msg.op}?${q}`, { headers: TV_HEADERS, signal: AbortSignal.timeout(msg.op === "play" ? 70000 : 3000) })
      .then((r) => r.json())
      .catch((e) => ({ ok: false, error: String(e) }))
      .then(sendResponse);
    return true;
  }
  if (msg.type === "zoom") {
    (async () => {
      const host = hostOf(tab.url);
      const { zoom = {} } = await chrome.storage.local.get("zoom");
      const cur = zoom[host] ?? DEFAULT_ZOOM[host] ?? 1.0;
      const next = Math.min(MAX, Math.max(MIN, Math.round((cur + msg.delta) * 100) / 100));
      zoom[host] = next;
      await chrome.storage.local.set({ zoom });
      await chrome.tabs.setZoom(tab.id, next);
      sendResponse({ zoom: next });
    })();
    return true;
  }
});
