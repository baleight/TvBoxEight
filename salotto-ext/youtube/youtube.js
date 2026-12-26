// Salotto — YouTube: navigazione con le frecce tra miniature, pulsanti e player.
(() => {
  const S = globalThis.Salotto;
  if (!S) return;
  const { toast } = globalThis.SalottoUI;

  // Shorts aperti dalla navigazione interna di YouTube -> player normale.
  function shortsGuard() {
    const m = location.pathname.match(/^\/shorts\/([A-Za-z0-9_-]+)/);
    if (m) location.replace("https://www.youtube.com/watch?v=" + m[1]);
  }
  shortsGuard();
  addEventListener("yt-navigate-finish", shortsGuard);
  if (globalThis.navigation) navigation.addEventListener("navigatesuccess", shortsGuard);

  const SELECTOR = [
    'a[href^="/watch"]',
    'a[href^="/@"]', 'a[href^="/channel"]', 'a[href^="/playlist"]', 'a[href^="/feed"]', 'a[href="/"]',
    "yt-chip-cloud-chip-renderer", "button", "input#search", "input[name=search_query]",
    "#movie_player",
  ].join(",");

  // Riquadro di un video: per le frecce è una fermata sola (niente canale, minuti, tre puntini).
  const CARD = "yt-lockup-view-model, ytd-video-renderer, ytd-grid-video-renderer, " +
    "ytd-compact-video-renderer, ytd-playlist-video-renderer";
  const cardOf = (el) => el.closest("ytd-rich-item-renderer") || el.closest(CARD);

  // Un solo candidato per video: tieni l'elemento più grande (di solito la miniatura).
  function candidates() {
    const byKey = new Map();
    for (const el of document.querySelectorAll(SELECTOR)) {
      const card = cardOf(el);
      // Riquadro uscito in parte sopra lo schermo: conta ancora la miniatura, non il titolo rimasto.
      if (!S.isVisible(el, card ? innerHeight : 0)) continue;
      const href = el.getAttribute("href") || "";
      if (card && !/^\/(watch|playlist)/.test(href)) continue;
      const key = card || (href.startsWith("/watch") ? href.split("&")[0] : el);
      const r = el.getBoundingClientRect();
      const area = r.width * r.height;
      const prev = byKey.get(key);
      if (!prev || prev.area < area) byKey.set(key, { el, area });
    }
    return [...byKey.values()].map((v) => v.el);
  }

  let last = null;      // ultimo elemento scelto con le frecce
  let anchor = null;    // posizione del cursore al primo movimento dopo una freccia
  let marking = false;  // c'è un'evidenziazione delle frecce attiva
  function current() {
    // Si parte solo da ciò che il telecomando ha evidenziato (o dal campo di ricerca):
    // il focus lasciato da YouTube sulla barra in alto non conta.
    const marked = document.querySelector(".salotto-focus");
    if (marked && S.isVisible(marked)) return marked;
    // Evidenziazione tolta dal cursore: si riparte dall'ultimo scelto, se è ancora sullo schermo.
    if (last && last.isConnected && S.isVisible(last)) {
      const r = last.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) return last;
    }
    const a = document.activeElement;
    return a && a.tagName === "INPUT" && S.isVisible(a) ? a : null;
  }

  // Prima pressione di una freccia: parti dal primo video visibile, non dal logo.
  function firstInView(list) {
    const videos = list.filter((el) => (el.getAttribute("href") || "").startsWith("/watch"));
    const pool = videos.length ? videos : list;
    return pool
      .filter((el) => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; })
      .sort((a, b) => {
        const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
        return ra.top - rb.top || ra.left - rb.left;
      })[0] || list[0];
  }

  S.siteArrow = (e, dir) => {
    // Video a schermo intero: frecce native (avanti/indietro 5 s, volume).
    if (document.fullscreenElement) return false;
    const act = document.activeElement;
    // Player selezionato: sinistra/destra = avanti/indietro nel video.
    if (act && act.closest && act.closest("#movie_player") && (dir === "left" || dir === "right")) return false;
    // Nel campo di ricerca sinistra/destra spostano il cursore nel testo.
    if (act && act.tagName === "INPUT" && (dir === "left" || dir === "right")) return false;

    let list = candidates();
    const cur = current();
    // Da un video, di lato si va solo a ciò che sta davvero di lato. A destra solo sulla stessa
    // riga: dopo l'ultimo video non si salta alla barra in alto.
    if (cur && (dir === "left" || dir === "right") && cardOf(cur)) {
      const c = cur.getBoundingClientRect();
      list = list.filter((el) => {
        const r = el.getBoundingClientRect();
        return dir === "left" ? r.right <= c.left + 2 : r.left >= c.right - 2 && r.top < c.bottom && r.bottom > c.top;
      });
    }
    const next = cur ? S.pickNext(cur, list, dir) : firstInView(list);
    if (next) { S.focusEl(next); last = next; marking = true; anchor = null; return true; }
    // Niente in quella direzione: scorri la pagina (YouTube carica altri video).
    if (dir === "down" || dir === "up") {
      scrollBy({ top: (dir === "down" ? 1 : -1) * innerHeight * 0.6, behavior: "smooth" });
      return true;
    }
    return false;
  };

  // OK sul player = play/pausa.
  addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    const act = document.activeElement;
    if (act && act.id === "movie_player") {
      const v = act.querySelector("video");
      if (v) { v.paused ? v.play() : v.pause(); e.preventDefault(); e.stopImmediatePropagation(); }
    }
  }, true);

  // ---------- Pubblicità: saltata subito ----------
  // Bloccarla (uBO) fa aspettare YouTube fino a 15 s prima del video (misurato), quindi
  // su YouTube la lascio partire e la porto subito alla fine, muta, cliccando "Salta".
  let mutedByUs = false;
  function skipAd() {
    const p = document.querySelector("#movie_player");
    const v = p && p.querySelector("video");
    if (!p || !v) return;
    if (p.classList.contains("ad-showing") || p.classList.contains("ad-interrupting")) {
      if (!v.muted) { v.muted = true; mutedByUs = true; }
      if (isFinite(v.duration) && v.duration > 0 && v.currentTime < v.duration - 0.1) v.currentTime = v.duration - 0.05;
      p.querySelectorAll(".ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-slot button")
        .forEach((b) => b.click());
    } else if (mutedByUs) {
      v.muted = false; mutedByUs = false;
    }
  }
  // Osserva solo le classi del player (economico), non tutto il documento.
  let watchedPlayer = null;
  const playerObserver = new MutationObserver(skipAd);
  function hookPlayer() {
    const p = document.querySelector("#movie_player");
    if (p && p !== watchedPlayer) {
      watchedPlayer = p;
      playerObserver.observe(p, { attributes: true, attributeFilter: ["class"] });
      skipAd();
    }
  }
  addEventListener("yt-navigate-finish", hookPlayer);
  addEventListener("yt-player-updated", hookPlayer);
  document.addEventListener("DOMContentLoaded", hookPlayer);
  setInterval(() => { hookPlayer(); skipAd(); }, 1000);

  // ---------- Pagina del video: modalità cinema (video grande) ----------
  if (!/(^|;\s*)wide=1/.test(document.cookie)) {
    document.cookie = "wide=1; domain=.youtube.com; path=/; max-age=31536000; secure";
  }

  // ---------- SponsorBlock leggero ----------
  // Una sola richiesta per video (fatta da background.js con hash parziale dell'ID,
  // così il server non sa quale video guardi); poi un controllo su "timeupdate".
  let segments = [], segVideo = null, segForId = null;
  function onTime() {
    const v = segVideo;
    if (!v || !S.settings.sponsor || !segments.length) return;
    if (document.querySelector("#movie_player.ad-showing")) return;
    for (const [start, end] of segments) {
      if (v.currentTime >= start && v.currentTime < end - 0.4) {
        v.currentTime = end;
        toast("Sponsor saltato", 2200, "skip");
        break;
      }
    }
  }
  async function loadSegments() {
    if (location.pathname !== "/watch") return;
    const id = new URLSearchParams(location.search).get("v");
    const v = document.querySelector("#movie_player video");
    if (v && v !== segVideo) {
      segVideo?.removeEventListener("timeupdate", onTime);
      segVideo = v;
      v.addEventListener("timeupdate", onTime);
    }
    if (!id || id === segForId) return;
    segForId = id; segments = [];
    try {
      segments = (await chrome.runtime.sendMessage({ type: "sponsor", id })) || [];
    } catch { segments = []; }
  }
  addEventListener("yt-navigate-finish", loadSegments);
  setInterval(loadSegments, 2000);

  // ---------- Lettore TV (mpv, servizio salotto-yt sul mini PC) ----------
  // Il video parte in mpv: decodifica hardware e niente pubblicità. Per partire subito
  // il servizio prepara in anticipo i video su cui il cursore si ferma e i primi della pagina.
  const WATCH = 'a[href*="/watch?"]';
  const idOf = (href) => {
    try {
      const u = new URL(href, location.href);
      const id = u.searchParams.get("v") || "";
      if (u.pathname !== "/watch" || !/^[\w-]{11}$/.test(id)) return null;
      return { id, t: parseInt(u.searchParams.get("t") || "0", 10) || 0 };
    } catch { return null; }
  };
  const tv = (op, id, extra = {}) =>
    chrome.runtime.sendMessage({ type: "tv", op, id, ...extra }).catch((e) => ({ ok: false, error: String(e) }));

  const asked = new Map(); // id -> quando l'ho chiesto (gli indirizzi valgono qualche ora)
  function prefetch(id) {
    if (!S.settings.mpv) return;
    const at = asked.get(id);
    if (at && Date.now() - at < 3 * 3600e3) return;
    asked.set(id, Date.now());
    tv("prefetch", id);
  }

  let starting = false;
  async function playTv(v, fallbackHref) {
    if (starting) return;
    starting = true;
    const note = toast("Avvio sul lettore TV…", 0, "player");
    const r = await tv("play", v.id, { t: v.t, sb: S.settings.sponsor ? 1 : 0 });
    note.remove();
    starting = false;
    if (r?.ok) return true;
    if (fallbackHref) {
      toast("Lettore TV non disponibile: apro YouTube", 2200, "warn");
      sessionStorage.setItem("salotto-notv", v.id);
      location.assign(fallbackHref);
    }
    return false;
  }

  // Clic (o OK del telecomando) su un video: parte in mpv invece che nella pagina di YouTube.
  addEventListener("click", (e) => {
    if (!S.settings.mpv || e.button !== 0 || e.ctrlKey || e.shiftKey) return;
    const a = e.target.closest?.(WATCH);
    const v = a && idOf(a.href);
    if (!v) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    playTv(v, a.href);
  }, true);

  // Cursore (o evidenziazione delle frecce) fermo su un video per un attimo: preparalo.
  let dwellTimer = 0, dwellId = null;
  function dwell(target) {
    const a = target?.closest?.(WATCH);
    const v = a && idOf(a.href);
    if (v?.id === dwellId) return;
    clearTimeout(dwellTimer);
    dwellId = v?.id || null;
    if (v) dwellTimer = setTimeout(() => prefetch(v.id), 600);
  }
  addEventListener("mouseover", (e) => dwell(e.target), { passive: true });
  addEventListener("focusin", (e) => dwell(e.target));

  // Primi video visibili della pagina (home, iscrizioni, ricerca): preparati quando la pagina è ferma.
  let pageTimer = 0;
  function prefetchVisible(n) {
    clearTimeout(pageTimer);
    pageTimer = setTimeout(() => {
      if (!S.settings.mpv || location.pathname === "/watch") return;
      const seen = new Set();
      for (const a of document.querySelectorAll(WATCH)) {
        const r = a.getBoundingClientRect();
        if (r.height < 40 || r.bottom < 0 || r.top > innerHeight) continue;
        const v = idOf(a.href);
        if (!v || seen.has(v.id)) continue;
        seen.add(v.id);
        prefetch(v.id);
        if (seen.size >= n) break;
      }
    }, 2500);
  }
  addEventListener("yt-navigate-finish", () => prefetchVisible(8));
  addEventListener("scroll", () => prefetchVisible(4), { passive: true });
  prefetchVisible(8);

  // Pagina /watch aperta in altro modo (link esterno, fine video, cronologia): passa a mpv.
  async function watchPage() {
    if (!S.settings.mpv || location.pathname !== "/watch") return;
    const v = idOf(location.href);
    if (!v || sessionStorage.getItem("salotto-notv") === v.id) return;
    const pause = () => document.querySelectorAll("video").forEach((el) => el.pause());
    pause();
    const stopAutoplay = setInterval(pause, 300);
    const ok = await playTv(v, null);
    clearInterval(stopAutoplay);
    if (ok) {
      if (history.length > 1) history.back();
      else location.replace("https://www.youtube.com/");
    }
  }
  addEventListener("yt-navigate-finish", watchPage);

  // Quando si muove il puntatore (air mouse) si toglie l'evidenziazione delle frecce.
  // Solo per uno spostamento vero: l'air mouse trema sempre un po' (e si muove quando premi
  // un tasto), e ogni tremolio cancellava la selezione appena fatta.
  const POINTER_MOVE_PX = 80;
  addEventListener("mousemove", (e) => {
    if (!marking) return;
    if (!anchor) { anchor = [e.screenX, e.screenY]; return; }
    if (Math.hypot(e.screenX - anchor[0], e.screenY - anchor[1]) < POINTER_MOVE_PX) return;
    marking = false; anchor = null;
    document.querySelectorAll(".salotto-focus").forEach((el) => el.classList.remove("salotto-focus"));
  }, { passive: true });
})();
