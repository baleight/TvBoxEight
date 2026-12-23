// Salotto — Instagram: blocca anche la navigazione interna (SPA) verso i Reel,
// che declarativeNetRequest non vede perché la pagina non si ricarica.
(() => {
  const REEL = /^\/(reels?|[^/]+\/reels?)(\/|$)/;

  function guard() {
    if (REEL.test(location.pathname)) location.replace("https://www.instagram.com/");
  }

  guard();
  if (globalThis.navigation) navigation.addEventListener("navigatesuccess", guard);
  setInterval(guard, 1000);

  // Ferma i video dei Reel che partissero in autoplay prima di essere nascosti.
  // Raggruppato in un solo controllo per frame: il mini PC è poco potente.
  let pending = false;
  new MutationObserver(() => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      document.querySelectorAll('article:has(a[href*="/reel/"]) video').forEach((v) => v.pause());
    });
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
