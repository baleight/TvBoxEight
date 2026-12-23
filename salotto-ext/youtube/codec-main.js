// Salotto — codec (gira nel "MAIN world" della pagina, prima degli script di YouTube).
// Il Celeron J3160 decodifica in hardware solo H.264: VP8/VP9/AV1 finirebbero in
// software (misurato: AV1 1080p = 264% CPU e 49% fotogrammi persi). Dico a YouTube
// che quei codec non sono supportati, così sceglie H.264 (avc1).
// Inoltre Chromium 156 non riesce a usare VA-API col driver i965 (fallback a FFmpeg
// misurato con CDP Media), quindi anche l'H.264 è decodificato in software: limito
// risoluzione e fotogrammi/s (YouTube li passa come parametri width/height/framerate).
(() => {
  const BLOCKED = /vp0?8|vp0?9|av01|av1/i;
  const MAX_HEIGHT = 720, MAX_FPS = 30;
  const param = (type, name) => {
    const m = type.match(new RegExp(name + "=(\\d+)"));
    return m ? Number(m[1]) : 0;
  };
  const isBlocked = (type) =>
    typeof type === "string" &&
    (BLOCKED.test(type) || param(type, "height") > MAX_HEIGHT || param(type, "framerate") > MAX_FPS);

  function patchIsTypeSupported(MS) {
    if (!MS || !MS.isTypeSupported) return;
    const orig = MS.isTypeSupported.bind(MS);
    MS.isTypeSupported = (type) => (isBlocked(type) ? false : orig(type));
  }
  patchIsTypeSupported(window.MediaSource);
  patchIsTypeSupported(window.ManagedMediaSource);
  patchIsTypeSupported(window.WebKitMediaSource);

  const origCanPlay = HTMLMediaElement.prototype.canPlayType;
  HTMLMediaElement.prototype.canPlayType = function (type) {
    return isBlocked(type) ? "" : origCanPlay.call(this, type);
  };

  const mc = navigator.mediaCapabilities;
  if (mc && mc.decodingInfo) {
    const origInfo = mc.decodingInfo.bind(mc);
    mc.decodingInfo = (cfg) => {
      const v = cfg && cfg.video;
      const ct = v && v.contentType;
      if (isBlocked(ct) || (v && (v.height > MAX_HEIGHT || v.framerate > MAX_FPS))) return Promise.resolve({ supported: false, smooth: false, powerEfficient: false });
      return origInfo(cfg);
    };
  }
})();
