(function () {
  const API_TOKEN = '__VEL_AUTH_TOKEN__';
  const WINDOW_FRAMELESS = __VEL_FRAMELESS__;
  const APP_REGION_ENABLED = __VEL_APP_REGION_ENABLED__;
  if (window.__VEL_CHROME_MOUNTED && document.getElementById('vel-chrome-host')) return;
  window.__VEL_CHROME_MOUNTED = true;

  function reportError(err) {
    const msg = String(err && err.stack ? err.stack : err);
    console.error('[VEL CHROME]', msg);
    if (window.pywebview && window.pywebview.api && window.pywebview.api.log_error) {
      try { window.pywebview.api.log_error(API_TOKEN, msg); } catch (_) {}
    }
  }

  try {
    const THEMES = {
      crimson: { name: 'GX RED', accent: '#fa1e4e', accent2: '#ff6086', glow: 'rgba(250,30,78,0.48)', soft: 'rgba(250,30,78,0.22)', border: 'rgba(250,30,78,0.62)' },
      cyan:    { name: 'CYAN',   accent: '#00f0ff', accent2: '#7df9ff', glow: 'rgba(0,240,255,0.45)', soft: 'rgba(0,240,255,0.18)', border: 'rgba(0,240,255,0.62)' },
      violet:  { name: 'VIOLET', accent: '#b042ff', accent2: '#d593ff', glow: 'rgba(176,66,255,0.48)', soft: 'rgba(176,66,255,0.22)', border: 'rgba(176,66,255,0.62)' },
      lime:    { name: 'LIME',   accent: '#39ff14', accent2: '#92ff7d', glow: 'rgba(57,255,20,0.42)', soft: 'rgba(57,255,20,0.18)', border: 'rgba(57,255,20,0.62)' }
    };

    const BACKGROUND_FIT_MODES = ['fill', 'fit', 'stretch', 'tile', 'center', 'span'];

    function safeBackgroundFitMode(value) {
      return typeof value === 'string' && BACKGROUND_FIT_MODES.indexOf(value) !== -1 ? value : 'fill';
    }

    function safeHexColor(value, fallback) {
      return typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
    }

    function rgbaFromHex(hex, alpha) {
      const safe = safeHexColor(hex, '#fa1e4e');
      const value = parseInt(safe.slice(1), 16);
      return 'rgba(' + ((value >> 16) & 255) + ',' + ((value >> 8) & 255) + ',' + (value & 255) + ',' + alpha + ')';
    }

    function themeForConfig(cfg) {
      const key = (cfg && cfg.theme) || 'crimson';
      if (typeof key === 'string' && key.startsWith('custom:')) {
        const name = key.slice(7);
        const custom = ((cfg && cfg.custom_themes) || []).find(item => item && item.name === name);
        if (custom) {
          const accent = safeHexColor(custom.a, THEMES.crimson.accent);
          const accent2 = safeHexColor(custom.b, THEMES.crimson.accent2);
          return {
            name: custom.name,
            accent: accent,
            accent2: accent2,
            glow: rgbaFromHex(accent, 0.48),
            soft: rgbaFromHex(accent, 0.22),
            border: rgbaFromHex(accent, 0.62)
          };
        }
      }
      return THEMES[key] || THEMES.crimson;
    }

    const POST_PATTERNS = [
      /instagram\.com\/(?:p|reel|reels|tv)\/[A-Za-z0-9_-]+|instagram\.com\/stories\/[^/]+\/\d+/i,
      /tiktok\.com\/@[^/]+\/video\/\d+/i,
      /tiktok\.com\/t\/[A-Za-z0-9]+/i,
      /(?:x|twitter)\.com\/[^/]+\/status\/\d+/i,
      /youtube\.com\/(?:watch\?[^#]*v=[A-Za-z0-9_-]+|shorts\/[A-Za-z0-9_-]+)/i,
      /reddit\.com\/r\/[^/]+\/comments\/[a-z0-9]+/i
    ];

    const SVG_NS = 'http://www.w3.org/2000/svg';
    function svgIcon(parts, size, opts) {
      const o = opts || {};
      const svg = document.createElementNS(SVG_NS, 'svg');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('width', String(size || 17));
      svg.setAttribute('height', String(size || 17));
      svg.setAttribute('fill', o.fill ? 'currentColor' : 'none');
      svg.setAttribute('stroke', o.fill ? 'none' : 'currentColor');
      if (!o.fill) {
        svg.setAttribute('stroke-width', String(o.sw || 2.1));
        svg.setAttribute('stroke-linecap', 'round');
        svg.setAttribute('stroke-linejoin', 'round');
      }
      parts.forEach(p => {
        const node = document.createElementNS(SVG_NS, p[0]);
        Object.keys(p[1]).forEach(k => node.setAttribute(k, String(p[1][k])));
        svg.appendChild(node);
      });
      return svg;
    }

    const ICONS = {
      logo: () => svgIcon([['path', { d: 'M4 5l8 15 8-15h-4l-4 8-4-8H4z' }]], 20, { sw: 2.4 }),
      home: () => svgIcon([['path', { d: 'M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z' }]], 17),
      tiktok: () => svgIcon([['path', { d: 'M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-2.88 2.5 2.89 2.89 0 0 1-2.89-2.89 2.89 2.89 0 0 1 2.89-2.89c.28 0 .54.04.79.1v-3.5a6.37 6.37 0 0 0-.79-.05A6.34 6.34 0 0 0 3.15 15a6.34 6.34 0 0 0 6.34 6.34 6.34 6.34 0 0 0 6.34-6.34V8.71a8.19 8.19 0 0 0 4.76 1.52v-3.4a4.85 4.85 0 0 1-1-.14z' }]], 17, { fill: true }),
      insta: () => svgIcon([['rect', { x: 2, y: 2, width: 20, height: 20, rx: 5 }], ['circle', { cx: 12, cy: 12, r: 4 }], ['circle', { cx: 17.5, cy: 6.5, r: 1.2, fill: 'currentColor', stroke: 'none' }]], 17, { sw: 2 }),
      x: () => svgIcon([['path', { d: 'M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z' }]], 16, { fill: true }),
      yt: () => svgIcon([['path', { d: 'M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.6 12 3.6 12 3.6s-7.5 0-9.4.5A3 3 0 0 0 .5 6.2 31.3 31.3 0 0 0 0 12a31.3 31.3 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.5 9.4.5 9.4.5s7.5 0 9.4-.5a3 3 0 0 0 2.1-2.1A31.3 31.3 0 0 0 24 12a31.3 31.3 0 0 0-.5-5.8zM9.6 15.6V8.4l6.3 3.6-6.3 3.6z' }]], 17, { fill: true }),
      dl: () => svgIcon([['path', { d: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4' }], ['polyline', { points: '7 10 12 15 17 10' }], ['line', { x1: 12, y1: 15, x2: 12, y2: 3 }]], 15, { sw: 2.3 }),
      grid: () => svgIcon([['rect', { x: 3, y: 3, width: 7, height: 7 }], ['rect', { x: 14, y: 3, width: 7, height: 7 }], ['rect', { x: 3, y: 14, width: 7, height: 7 }], ['rect', { x: 14, y: 14, width: 7, height: 7 }]], 14, { sw: 2.1 }),
      film: () => svgIcon([['polygon', { points: '5 3 19 12 5 21 5 3' }]], 26, { sw: 1.8 }),
      img: () => svgIcon([['rect', { x: 3, y: 3, width: 18, height: 18, rx: 2 }], ['circle', { cx: 8.5, cy: 8.5, r: 1.5 }], ['polyline', { points: '21 15 16 10 5 21' }]], 26, { sw: 1.8 }),
      sliders: () => svgIcon([['line', { x1: 4, y1: 21, x2: 4, y2: 14 }], ['line', { x1: 4, y1: 10, x2: 4, y2: 3 }], ['line', { x1: 12, y1: 21, x2: 12, y2: 12 }], ['line', { x1: 12, y1: 8, x2: 12, y2: 3 }], ['line', { x1: 20, y1: 21, x2: 20, y2: 16 }], ['line', { x1: 20, y1: 12, x2: 20, y2: 3 }], ['line', { x1: 1, y1: 14, x2: 7, y2: 14 }], ['line', { x1: 9, y1: 8, x2: 15, y2: 8 }], ['line', { x1: 17, y1: 16, x2: 23, y2: 16 }]], 17),
      folder: () => svgIcon([['path', { d: 'M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z' }]], 17, { sw: 2 }),
      focus: () => svgIcon([['polyline', { points: '15 3 21 3 21 9' }], ['polyline', { points: '9 21 3 21 3 15' }], ['line', { x1: 21, y1: 3, x2: 14, y2: 10 }], ['line', { x1: 3, y1: 21, x2: 10, y2: 14 }]], 16, { sw: 2.2 }),
      back: () => svgIcon([['path', { d: 'M19 12H5M12 19l-7-7 7-7' }]], 15, { sw: 2.3 }),
      fwd: () => svgIcon([['path', { d: 'M5 12h14M12 5l7 7-7 7' }]], 15, { sw: 2.3 }),
      reload: () => svgIcon([['path', { d: 'M23 4v6h-6' }], ['path', { d: 'M20.49 15a9 9 0 1 1-2.12-9.36L23 10' }]], 14, { sw: 2.3 })
    };

    function el(tag, attrs, children) {
      const node = document.createElement(tag);
      if (attrs) {
        Object.keys(attrs).forEach(k => {
          const v = attrs[k];
          if (k === 'className') node.className = v;
          else if (k === 'text') node.textContent = v;
          else if (k === 'style') node.style.cssText = v;
          else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2).toLowerCase(), v);
          else node.setAttribute(k, String(v));
        });
      }
      if (Array.isArray(children)) {
        children.forEach(c => { if (c) node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
      }
      return node;
    }

    let state = {
      config: {
        theme: 'crimson',
        quality: 'best',
        cookie_browser: 'none',
        sfx: true,
        glow: 'high',
        focus_mode: false,
        overlay_btn: true,
        overlay_pos: 'inside',
        performance_mode: 'full',
        custom_logo_path: '',
        custom_background_path: '',
        custom_themes: [],
        background_overlay_opacity: 42,
        background_apply_nav: false,
        background_fit_mode: 'fill',
        custom_background_video_path: '',
        background_video_loop: true,
        background_video_muted: true
      },
      tabs: [],
      active_tab_id: 'home',
      queue: [],
      history: [],
      ffmpeg_ready: false
    };
    let stateSynced = false;
    const terminalToastQueue = [];
    let terminalToastTimer = null;
    let openDrawer = null;
    let audioCtx = null;
    const homeSync = window.__VEL_HOME_SYNC;
    const SFX_PATTERNS = {
      click: [{ wave: 'sine', from: 760, to: 420, duration: 0.035, volume: 0.022 }],
      success: [{ wave: 'triangle', from: 580, to: 860, duration: 0.18, volume: 0.035 }],
      error: [{ wave: 'sawtooth', from: 220, to: 160, duration: 0.18, volume: 0.025 }],
      drawer_open: [
        { wave: 'triangle', from: 420, to: 660, duration: 0.09, volume: 0.018 },
        { wave: 'sine', from: 660, to: 880, delay: 0.055, duration: 0.1, volume: 0.014 }
      ],
      drawer_close: [
        { wave: 'triangle', from: 680, to: 460, duration: 0.1, volume: 0.016 },
        { wave: 'sine', from: 460, to: 330, delay: 0.045, duration: 0.1, volume: 0.012 }
      ],
      tab: [
        { wave: 'sine', from: 520, to: 740, duration: 0.07, volume: 0.018 },
        { wave: 'triangle', from: 740, to: 620, delay: 0.045, duration: 0.07, volume: 0.012 }
      ],
      theme: [
        { wave: 'triangle', from: 440, to: 660, duration: 0.08, volume: 0.02 },
        { wave: 'sine', from: 660, to: 990, delay: 0.055, duration: 0.12, volume: 0.015 }
      ]
    };

    function authenticatedApi() {
      return new Proxy(window.pywebview.api, {
        get(api, name) {
          const method = api[name];
          if (typeof method !== 'function') return method;
          return (...args) => method.call(api, API_TOKEN, ...args);
        }
      });
    }

    window.__VEL_HOME_API = function (fn) {
      if (!isHome() || typeof fn !== 'function' || !window.pywebview || !window.pywebview.api) return;
      return fn(authenticatedApi());
    };

    function showToast(info) {
      window.__VEL_TOAST(info, API_TOKEN);
    }

    function playSfx(type) {
      if (!state.config || !state.config.sfx) return;
      try {
        audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        if (audioCtx.state === 'suspended') audioCtx.resume();
        const t = audioCtx.currentTime;
        (SFX_PATTERNS[type] || SFX_PATTERNS.click).forEach(note => {
          const start = t + (note.delay || 0);
          const osc = audioCtx.createOscillator();
          const gain = audioCtx.createGain();
          osc.type = note.wave;
          osc.frequency.setValueAtTime(note.from, start);
          osc.frequency.exponentialRampToValueAtTime(note.to, start + note.duration);
          gain.gain.setValueAtTime(note.volume, start);
          gain.gain.exponentialRampToValueAtTime(0.0001, start + note.duration);
          osc.connect(gain);
          gain.connect(audioCtx.destination);
          osc.start(start);
          osc.stop(start + note.duration + 0.005);
        });
      } catch (_) {}
    }

    const offsetStyle = document.createElement('style');
    offsetStyle.id = 'vel-page-offset';
    function applyPageOffset(focusMode, theme) {
      const colors = theme || themeForConfig(state.config || {});
      offsetStyle.textContent =
        'html { box-sizing: border-box !important; scrollbar-color:' + colors.accent + ' transparent !important; scrollbar-width:thin !important; } ' +
        'html::-webkit-scrollbar,body::-webkit-scrollbar { width:7px !important; height:7px !important; } ' +
        'html::-webkit-scrollbar-track,body::-webkit-scrollbar-track,html::-webkit-scrollbar-corner,body::-webkit-scrollbar-corner { background:transparent !important; } ' +
        'html::-webkit-scrollbar-thumb,body::-webkit-scrollbar-thumb { background:linear-gradient(180deg,' + colors.accent2 + ',' + colors.accent + ') !important; border:2px solid transparent !important; border-radius:999px !important; background-clip:padding-box !important; min-height:30px !important; } ' +
        'html::-webkit-scrollbar-thumb:hover,body::-webkit-scrollbar-thumb:hover { background:' + colors.accent2 + ' !important; } ' +
        'body { margin-left: 54px !important; margin-top: ' + (focusMode ? '0px' : '74px') + ' !important; ' +
        'width: calc(100% - 54px) !important; max-width: calc(100% - 54px) !important; ' +
        'min-height: calc(100vh - ' + (focusMode ? '0px' : '74px') + ') !important; overflow-x: clip !important; }';
    }
    applyPageOffset(false, themeForConfig(state.config));
    (document.head || document.documentElement).appendChild(offsetStyle);

    const host = document.createElement('div');
    host.id = 'vel-chrome-host';
    host.style.cssText = 'all: initial; position: fixed; top: 0; left: 0; width: 0; height: 0; z-index: 2147483647; pointer-events: none;';
    const shadow = host.attachShadow({ mode: 'closed' });
    (document.documentElement || document.body).appendChild(host);

    const style = document.createElement('style');
    style.textContent = [
      ':host { --accent:#fa1e4e; --accent2:#ff6086; --glow:rgba(250,30,78,0.34); --soft:rgba(250,30,78,0.16); --border:rgba(250,30,78,0.48); --bg-bar:rgba(14,16,22,0.92); --bg-panel:rgba(17,19,24,0.96); --surface:#161922; --surface-2:#1C202B; --line:rgba(255,255,255,0.06); --line-strong:rgba(255,255,255,0.12); --text:#F1F5F9; --text-2:#94A3B8; --muted:#64748B; --ease-out:cubic-bezier(0.22,1,0.36,1); --ease-in:cubic-bezier(0.16,1,0.3,1); --ease-exit:cubic-bezier(0.4,0,1,1); font-family:"Bahnschrift","Segoe UI",system-ui,sans-serif; }',
      '* { box-sizing:border-box; margin:0; padding:0; -webkit-user-select:none; user-select:none; }',
      'input:not([type]),input[type="text"],input[type="search"],input[type="url"],input[type="email"],input[type="password"],input[type="tel"],input[type="number"],textarea,[contenteditable="true"] { -webkit-user-select:text; user-select:text; }',
      '.sidebar,.topbar,.drawer,.toast,.media-pill,.picker-modal { pointer-events:auto; }',
      '.sidebar { position:fixed; top:0; left:0; width:54px; height:100vh; background:var(--bg-bar); backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px); border-right:1px solid var(--line); box-shadow:2px 0 18px rgba(0,0,0,0.35); display:flex; flex-direction:column; align-items:center; padding:10px 0; gap:6px; z-index:10; contain:layout style paint; }',
      '.logo-btn { width:36px; height:36px; border:1px solid var(--accent); background:linear-gradient(135deg,var(--accent),#140b12); color:#fff; cursor:pointer; display:flex; align-items:center; justify-content:center; clip-path:polygon(8px 0,100% 0,100% calc(100% - 8px),calc(100% - 8px) 100%,0 100%,0 8px); box-shadow:0 0 14px var(--glow); margin-bottom:4px; transition:transform .14s var(--ease-out),box-shadow .16s var(--ease-out); }',
      '.logo-btn:hover { box-shadow:0 0 20px var(--glow); }',
      '.logo-btn:active { transform:scale(0.95); }',
      '.side-btn { position:relative; width:38px; height:36px; border:1px solid transparent; background:transparent; color:var(--text-2); cursor:pointer; border-radius:6px; display:flex; align-items:center; justify-content:center; transition:all .14s var(--ease-out); }',
      '.side-btn:hover { color:var(--text); background:var(--surface-2); border-color:var(--line-strong); }',
      '.side-btn:active { transform:scale(0.94); }',
      '.side-btn.active { color:var(--accent); background:rgba(255,255,255,0.06); border-color:var(--border); box-shadow:0 0 12px var(--soft); }',
      '.side-btn.active::before { content:""; position:absolute; left:-8px; top:6px; bottom:6px; width:3px; background:var(--accent); box-shadow:0 0 8px var(--accent); border-radius:0 2px 2px 0; }',
      '.side-sep { width:26px; height:1px; background:var(--line); margin:3px 0; }',
      '.spacer { flex:1; }',
      '.badge { position:absolute; top:2px; right:2px; min-width:15px; height:15px; padding:0 4px; border-radius:8px; background:var(--accent); color:#09090d; font-family:Consolas,monospace; font-size:9px; font-weight:800; font-variant-numeric:tabular-nums; display:none; align-items:center; justify-content:center; }',
      '.badge.show { display:flex; }',
      '.topbar { position:fixed; top:0; left:54px; right:0; height:74px; background:var(--bg-bar); backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px); border-bottom:1px solid var(--line); display:flex; flex-direction:column; gap:0; padding:0; z-index:9; transition:transform .18s var(--ease-out); }',
      '.topbar-row-tabs { width:100%; height:36px; display:flex; align-items:center; gap:6px; padding:4px 8px 2px 8px; flex-shrink:0; }',
      '.topbar-row-nav { width:100%; height:38px; display:flex; align-items:center; gap:8px; padding:2px 10px 6px 10px; border-top:1px solid rgba(255,255,255,0.04); flex-shrink:0; }',
      '.topbar.app-region-enabled .topbar-row-tabs { -webkit-app-region:drag; app-region:drag; }',
      '.topbar.app-region-enabled .topbar-row-nav { -webkit-app-region:no-drag; app-region:no-drag; }',
      '.topbar.app-region-enabled .nav-group,.topbar.app-region-enabled .tabs,.topbar.app-region-enabled .tab,.topbar.app-region-enabled .tab *, .topbar.app-region-enabled .tab-add,.topbar.app-region-enabled button,.topbar.app-region-enabled button *, .topbar.app-region-enabled input,.topbar.app-region-enabled .omnibar,.topbar.app-region-enabled .omnibar *, .topbar.app-region-enabled .pick-cta,.topbar.app-region-enabled .dl-cta,.topbar.app-region-enabled .window-controls { -webkit-app-region:no-drag; app-region:no-drag; }',
      ':host(.nav-bg-enabled) .sidebar,:host(.nav-bg-enabled) .topbar { background-image:linear-gradient(rgba(9,10,16,var(--nav-bg-overlay-opacity,.42)),rgba(9,10,16,var(--nav-bg-overlay-opacity,.42))),var(--custom-bg-image); background-color:var(--bg-bar); background-size:var(--nav-bg-size,cover); background-repeat:var(--nav-bg-repeat,no-repeat); background-position:center; transition:background-size .22s ease,background-position .22s ease,transform .18s ease; }',
      ':host(.nav-video-enabled) .sidebar,:host(.nav-video-enabled) .topbar { background-image:none; background-color:rgba(9,10,16,var(--nav-bg-overlay-opacity,.42)); }',
      '.nav-background-video { position:fixed; inset:0; z-index:0; width:100vw; height:100vh; pointer-events:none; clip-path:polygon(0 0,100% 0,100% 74px,54px 74px,54px 100%,0 100%); transition:opacity .16s ease,width .22s ease,height .22s ease; }',
      '.nav-background-video.mode-change { opacity:.72; }',
      '.nav-background-video.mode-fill,.nav-background-video.mode-tile,.nav-background-video.mode-span { object-fit:cover; }',
      '.nav-background-video.mode-fit { object-fit:contain; }',
      '.nav-background-video.mode-stretch { object-fit:fill; }',
      '.nav-background-video.mode-center { inset:auto; top:50%; left:50%; width:auto; height:auto; max-width:none; max-height:none; transform:translate(-50%,-50%); }',
      ':host(.focus-nav) .nav-background-video { clip-path:polygon(0 0,54px 0,54px 100%,0 100%); }',
      '.topbar::after { content:""; position:absolute; left:0; right:0; bottom:-1px; height:1px; background:linear-gradient(90deg,var(--accent),var(--soft) 45%,transparent); }',
      '.topbar.hidden { transform:translateY(-105%); }',
      '.nav-group { display:flex; align-items:center; gap:3px; flex-shrink:0; }',
      '.ico-btn { width:28px; height:28px; border:1px solid transparent; background:transparent; color:var(--text-2); cursor:pointer; border-radius:6px; display:flex; align-items:center; justify-content:center; transition:all .14s var(--ease-out); }',
      '.ico-btn:hover:not(:disabled) { background:var(--surface-2); color:var(--text); border-color:var(--line-strong); }',
      '.ico-btn:active:not(:disabled) { transform:scale(0.94); }',
      '.ico-btn:disabled { opacity:0.32; cursor:default; }',
      '.window-mark { width:24px; height:24px; display:flex; align-items:center; justify-content:center; flex-shrink:0; border:1px solid var(--accent); background:linear-gradient(135deg,var(--accent),#140b12); color:#fff; font-size:12px; font-weight:900; box-shadow:0 0 8px var(--soft); }',
      '.window-drag-spacer { flex:1; min-width:12px; height:100%; }',
      '.window-controls { display:flex; align-items:center; gap:4px; flex-shrink:0; }',
      '.window-control { width:28px; height:28px; display:flex; align-items:center; justify-content:center; flex-shrink:0; border:1px solid transparent; border-radius:4px; background:transparent; color:#a4a9c0; font:14px/1 \"Segoe UI\",sans-serif; cursor:pointer; }',
      '.window-control:hover { background:var(--surface); color:#fff; border-color:var(--border); }',
      '.window-control.close:hover { background:#e11d48; color:#fff; border-color:#e11d48; }',
      '.window-frame-border { position:fixed; inset:0; z-index:2147483647; border:1px solid var(--accent); box-shadow:inset 0 0 8px var(--soft); pointer-events:none; }',
      '.tabs { display:flex; align-items:center; gap:4px; flex:1 1 auto; min-width:0; overflow-x:auto; scrollbar-width:none; }',
      '.tabs::-webkit-scrollbar { display:none; }',
      '@keyframes velTabIn { from { opacity:0; transform:translateY(-4px) scale(0.96); } to { opacity:1; transform:translateY(0) scale(1); } }',
      '.tab { display:flex; align-items:center; gap:6px; height:30px; padding:0 10px; flex:1 1 auto; min-width:90px; max-width:200px; background:rgba(255,255,255,0.035); border:1px solid var(--line); color:var(--muted); font-size:11px; font-weight:700; cursor:pointer; clip-path:polygon(6px 0,100% 0,100% calc(100% - 6px),calc(100% - 6px) 100%,0 100%,0 6px); transition:opacity 140ms var(--ease-exit),transform 140ms var(--ease-exit),background-color 140ms var(--ease-in),border-color 140ms var(--ease-in),color 140ms var(--ease-in); animation:velTabIn 180ms var(--ease-in); contain:layout style paint; }',
      '.tab.closing { opacity:0; transform:scale(0.92); pointer-events:none; }',
      '.tab:hover { color:#fff; border-color:rgba(255,255,255,0.25); }',
      '.tab.active { background:var(--surface); color:#fff; border-color:var(--accent); box-shadow:inset 0 -2px 0 var(--accent),0 0 10px var(--soft); }',
      '.tab-title { flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }',
      '.tab-x { flex-shrink:0; font-size:14px; color:#8b90a7; line-height:1; padding:0 2px; }',
      '.tab-x:hover { color:var(--accent); }',
      '.tab-add { width:26px; height:26px; border:1px dashed rgba(255,255,255,0.25); background:transparent; color:var(--muted); cursor:pointer; border-radius:5px; font-size:16px; display:flex; align-items:center; justify-content:center; flex-shrink:0; }',
      '.tab-add:hover { border-color:var(--accent); color:var(--accent); }',
      '.omnibar { flex:1; min-width:110px; height:30px; display:flex; align-items:center; gap:8px; background:#12141C; border:1px solid var(--line); border-radius:6px; padding:0 10px; transition:border-color .16s var(--ease-out),box-shadow .16s var(--ease-out),background .16s var(--ease-out); }',
      '.omnibar:focus-within { background:#151822; border-color:var(--border); box-shadow:0 0 0 2px var(--soft); }',
      '.omni-dot { width:6px; height:6px; border-radius:50%; background:var(--accent); flex-shrink:0; box-shadow:0 0 6px var(--glow); }',
      '.omni-input { flex:1; min-width:0; background:transparent; border:none; outline:none; color:var(--text); font-family:Consolas,monospace; font-size:11.5px; }',
      '.pick-cta { height:30px; padding:0 11px; border:1px solid var(--border); background:var(--surface); color:var(--text); font-family:"Bahnschrift",sans-serif; font-size:11px; font-weight:800; letter-spacing:1px; cursor:pointer; flex-shrink:0; display:inline-flex; align-items:center; gap:6px; clip-path:polygon(6px 0,100% 0,100% calc(100% - 6px),calc(100% - 6px) 100%,0 100%,0 6px); transition:all .14s var(--ease-out); }',
      '.pick-cta:hover { background:var(--surface-2); border-color:var(--accent); color:#fff; box-shadow:0 0 10px var(--soft); }',
      '.pick-cta:active { transform:scale(0.97); }',
      '.pick-count { font-family:Consolas,monospace; font-size:10px; font-variant-numeric:tabular-nums; color:var(--accent2); }',
      '.dl-cta { height:30px; padding:0 13px; border:1px solid var(--accent); background:var(--accent); color:#09090d; font-family:"Bahnschrift",sans-serif; font-size:11px; font-weight:800; letter-spacing:1.2px; cursor:pointer; flex-shrink:0; display:inline-flex; align-items:center; gap:6px; clip-path:polygon(7px 0,100% 0,100% calc(100% - 7px),calc(100% - 7px) 100%,0 100%,0 7px); box-shadow:0 0 12px var(--glow); transition:all .14s var(--ease-out); }',
      '.dl-cta:hover { filter:brightness(1.08); box-shadow:0 0 18px var(--glow); }',
      '.dl-cta:active { transform:scale(0.97); }',
      '.drawer { position:fixed; top:74px; right:0; bottom:0; width:336px; background:var(--bg-panel); backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px); border-left:1px solid var(--line); box-shadow:-12px 0 36px rgba(0,0,0,0.68); transform:translateX(106%); transition:transform .2s var(--ease-out); display:flex; flex-direction:column; z-index:12; color:var(--text); }',
      '.drawer.open { transform:translateX(0); }',
      '.drawer.top-full { top:0; }',
      '.dr-head { padding:14px 16px; border-bottom:1px solid var(--line); display:flex; align-items:center; justify-content:space-between; }',
      '.dr-title { font-size:12px; font-weight:800; letter-spacing:2px; color:var(--accent); }',
      '.dr-close { background:transparent; border:1px solid var(--line); color:var(--muted); width:26px; height:26px; cursor:pointer; border-radius:4px; font-size:15px; }',
      '.dr-close:hover { border-color:var(--accent); color:#fff; }',
      '.dr-body { flex:1; overflow-y:auto; padding:14px 16px; display:flex; flex-direction:column; gap:14px; scrollbar-width:thin; scrollbar-color:rgba(255,255,255,0.12) transparent; }',
      '.dr-body::-webkit-scrollbar { width:6px; }',
      '.dr-body::-webkit-scrollbar-track { background:transparent; }',
      '.dr-body::-webkit-scrollbar-thumb { background:rgba(255,255,255,0.12); border-radius:999px; }',
      '.dr-body::-webkit-scrollbar-thumb:hover { background:var(--accent); }',
      '.paste-row { display:flex; gap:6px; }',
      '.paste-input { flex:1; background:#141624; border:1px solid var(--line); color:#fff; padding:8px 10px; font-size:12px; border-radius:4px; outline:none; font-family:Consolas,monospace; }',
      '.paste-input:focus { border-color:var(--accent); }',
      '.btn-mini { padding:7px 12px; background:var(--accent); color:#09090d; border:none; font-weight:800; font-size:11px; letter-spacing:1px; cursor:pointer; clip-path:polygon(5px 0,100% 0,100% calc(100% - 5px),calc(100% - 5px) 100%,0 100%,0 5px); }',
      '.btn-ghost { padding:5px 9px; background:#161826; color:var(--muted); border:1px solid var(--line); font-size:10px; font-weight:700; letter-spacing:1px; cursor:pointer; border-radius:3px; }',
      '.btn-ghost:hover { border-color:var(--accent); color:#fff; }',
      '.sec-lbl { font-size:10px; font-weight:700; letter-spacing:1.8px; color:var(--muted); text-transform:uppercase; display:flex; justify-content:space-between; align-items:center; }',
      '.chips { display:flex; gap:6px; }',
      '.chip { flex:1; padding:7px 4px; text-align:center; background:#141624; border:1px solid var(--line); color:var(--muted); font-family:Consolas,monospace; font-size:10.5px; font-weight:700; cursor:pointer; border-radius:3px; }',
      '.chip.active { color:#09090d; background:var(--accent); border-color:var(--accent); box-shadow:0 0 10px var(--glow); }',
      '.job-card { background:#131522; border:1px solid var(--line); border-left:3px solid var(--accent); padding:9px 10px; display:flex; flex-direction:column; gap:5px; }',
      '.job-card.done { border-left-color:#00f59b; }',
      '.job-card.error { border-left-color:#ff4d6d; }',
      '.job-top { display:flex; justify-content:space-between; gap:8px; font-size:11.5px; }',
      '.job-name { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:#eceef6; }',
      '.job-pct { font-family:Consolas,monospace; font-size:10.5px; color:var(--accent2); flex-shrink:0; }',
      '.job-card.error .job-pct { color:#ff4d6d; }',
      '.bar-bg { height:4px; background:rgba(255,255,255,0.08); border-radius:2px; overflow:hidden; }',
      '.bar-fill { height:100%; background:linear-gradient(90deg,var(--accent),var(--accent2)); transition:width .18s ease; }',
      '.job-card.done .bar-fill { background:#00f59b; }',
      '.job-card.error .bar-fill { background:#ff4d6d; }',
      '.job-stage { font-family:Consolas,monospace; font-size:10px; color:var(--muted); word-break:break-word; }',
      '.hist-item { background:#131522; border:1px solid var(--line); padding:8px 10px; cursor:pointer; }',
      '.hist-item:hover { border-color:var(--accent); }',
      '.hist-name { font-size:11.5px; color:#eaecf4; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }',
      '.hist-meta { font-family:Consolas,monospace; font-size:9.5px; color:var(--muted); margin-top:2px; }',
      '.empty { font-family:Consolas,monospace; font-size:11px; color:#676c84; text-align:center; padding:10px 0; }',
      '.theme-grid { display:grid; grid-template-columns:1fr 1fr; gap:8px; }',
      '.theme-card { padding:10px; background:#141624; border:1px solid var(--line); cursor:pointer; display:flex; align-items:center; gap:8px; clip-path:polygon(6px 0,100% 0,100% calc(100% - 6px),calc(100% - 6px) 100%,0 100%,0 6px); }',
      '.theme-card.active { border-color:var(--tc); box-shadow:0 0 12px var(--tg); }',
      '.theme-swatch { width:16px; height:16px; border-radius:3px; background:var(--tc); box-shadow:0 0 8px var(--tc); flex-shrink:0; }',
      '.theme-lbl { font-size:11px; font-weight:700; letter-spacing:0.6px; }',
      '.theme-delete { margin-left:auto; width:20px; height:20px; background:#1b1e2f; color:var(--muted); border:1px solid var(--line); border-radius:3px; cursor:pointer; flex-shrink:0; }',
      '.theme-delete:hover { color:#fff; border-color:#ff4d6d; }',
      '.custom-theme-form,.file-setting { display:flex; flex-direction:column; gap:8px; }',
      '.color-input-row,.file-action-row { display:flex; align-items:center; gap:7px; }',
      '.color-input-row .paste-input { min-width:0; }',
      '.color-input { width:38px; height:30px; padding:2px; background:#141624; border:1px solid var(--line); cursor:pointer; }',
      '.file-action-row { flex-wrap:wrap; }',
      '.setting-status { font-family:Consolas,monospace; color:var(--muted); font-size:10px; }',
      '.range-setting { display:flex; align-items:center; gap:8px; }',
      '.range-setting input[type=range] { width:126px; accent-color:var(--accent); }',
      '.logo-btn .custom-logo { width:100%; height:100%; object-fit:contain; padding:4px; background:rgba(9,10,16,0.7); }',
      ':host(.nav-bg-enabled) .sidebar,:host(.nav-bg-enabled) .topbar { background-image:linear-gradient(rgba(9,10,16,var(--nav-bg-overlay-opacity)),rgba(9,10,16,var(--nav-bg-overlay-opacity))),var(--custom-bg-image); background-size:cover; background-position:center; }',
      '.setting-row { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 10px; background:#141624; border:1px solid var(--line); border-radius:4px; font-size:12px; }',
      'select { background:#0d0e17; color:#fff; border:1px solid var(--line); padding:4px 6px; border-radius:3px; font-family:Consolas,monospace; font-size:11px; max-width:190px; }',
      '.toggle { width:36px; height:20px; background:#26293d; border-radius:10px; position:relative; cursor:pointer; flex-shrink:0; }',
      '.toggle::after { content:""; position:absolute; top:3px; left:3px; width:14px; height:14px; border-radius:50%; background:#fff; transition:left .15s; }',
      '.toggle.on { background:var(--accent); }',
      '.toggle.on::after { left:19px; }',
      '.kbd-grid { display:grid; grid-template-columns:1fr auto; gap:5px 10px; font-size:11px; color:var(--muted); }',
      '.kbd { font-family:Consolas,monospace; font-size:10px; color:#e4e6f0; background:#1a1d2e; border:1px solid var(--line); padding:1px 5px; border-radius:3px; }',
      '.toast { position:fixed; top:56px; right:16px; z-index:30; background:rgba(11,12,20,0.97); color:#f4f5fa; border:1px solid var(--line); border-left:3px solid var(--accent); padding:10px 14px; font-size:11.5px; font-weight:700; clip-path:polygon(0 0,calc(100% - 8px) 0,100% 8px,100% 100%,0 100%); box-shadow:0 10px 26px rgba(0,0,0,0.68); opacity:0; transform:translateX(22px); pointer-events:none; transition:all .2s ease; max-width:320px; }',
      '.toast.show { opacity:1; transform:translateX(0); }',
      '.toast.success { border-left-color:#00f59b; }',
      '.toast.error { border-left-color:#ff4d6d; }',
      '.toast.warn { border-left-color:#ffbe0b; }',
      /* Floating Cốc Cốc Media Pill */
      '.media-pill { position:fixed; z-index:15; display:none; align-items:center; gap:4px; background:rgba(9,10,16,0.93); border:1px solid var(--border); box-shadow:0 8px 24px rgba(0,0,0,0.72),0 0 16px var(--soft); padding:4px 5px; backdrop-filter:blur(8px); clip-path:polygon(6px 0,100% 0,100% calc(100% - 6px),calc(100% - 6px) 100%,0 100%,0 6px); }',
      '.media-pill.show { display:flex; }',
      '.mp-btn { height:25px; padding:0 9px; border:1px solid transparent; background:var(--accent); color:#09090d; font-family:"Bahnschrift",sans-serif; font-size:11px; font-weight:800; letter-spacing:0.6px; cursor:pointer; display:inline-flex; align-items:center; gap:4px; white-space:nowrap; clip-path:polygon(4px 0,100% 0,100% calc(100% - 4px),calc(100% - 4px) 100%,0 100%,0 4px); }',
      '.mp-btn:hover { filter:brightness(1.12); }',
      '.mp-btn.sec { background:#181a28; color:#f3f4f8; border-color:var(--line); }',
      '.mp-btn.sec:hover { border-color:var(--accent); color:#fff; }',
      '.mp-tag { font-family:Consolas,monospace; font-size:9.5px; color:var(--accent2); padding:0 4px 0 2px; font-weight:700; }',
      /* Multi-File Picker Modal */
      '.picker-backdrop { position:fixed; inset:0; z-index:25; background:rgba(4,5,10,0.78); backdrop-filter:blur(4px); display:none; align-items:center; justify-content:center; padding:24px; pointer-events:none; }',
      '.picker-backdrop.open { display:flex; pointer-events:auto; }',
      '.picker-modal { width:min(820px,92vw); max-height:84vh; background:var(--bg-panel); border:1px solid var(--border); box-shadow:0 24px 60px rgba(0,0,0,0.82),0 0 28px var(--soft); display:flex; flex-direction:column; color:var(--text); clip-path:polygon(0 0,calc(100% - 14px) 0,100% 14px,100% 100%,14px 100%,0 calc(100% - 14px)); }',
      '.pk-head { padding:14px 18px; border-bottom:1px solid var(--line); display:flex; align-items:center; justify-content:space-between; gap:10px; }',
      '.pk-title-wrap { display:flex; align-items:center; gap:10px; min-width:0; }',
      '.pk-title { font-size:13px; font-weight:800; letter-spacing:2px; color:var(--accent); white-space:nowrap; }',
      '.pk-src { font-family:Consolas,monospace; font-size:10.5px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }',
      '.pk-tools { padding:10px 18px; border-bottom:1px solid var(--line); display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px; background:rgba(255,255,255,0.015); }',
      '.pk-filters { display:flex; gap:5px; }',
      '.pk-chip { padding:5px 10px; background:#141624; border:1px solid var(--line); color:var(--muted); font-family:Consolas,monospace; font-size:10.5px; font-weight:700; cursor:pointer; border-radius:3px; }',
      '.pk-chip.active { background:var(--accent); border-color:var(--accent); color:#09090d; }',
      '.pk-actions { display:flex; gap:6px; align-items:center; flex-wrap:wrap; }',
      '.pk-body { flex:1; overflow-y:auto; padding:14px 18px; min-height:200px; }',
      '.pk-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(148px,1fr)); gap:11px; }',
      '.pk-card { position:relative; background:#131522; border:1.5px solid var(--line); border-radius:5px; overflow:hidden; cursor:pointer; display:flex; flex-direction:column; transition:border-color .12s ease,transform .12s ease; }',
      '.pk-card:hover { border-color:var(--border); transform:translateY(-1px); }',
      '.pk-card.selected { border-color:var(--accent); box-shadow:0 0 12px var(--soft); }',
      '.pk-thumb-box { position:relative; width:100%; height:136px; background:#0b0c14; display:flex; align-items:center; justify-content:center; color:#5a607a; overflow:hidden; }',
      '.pk-thumb { width:100%; height:100%; object-fit:cover; display:block; }',
      '.pk-chk { position:absolute; top:7px; left:7px; width:20px; height:20px; border-radius:4px; background:rgba(9,10,16,0.86); border:1.5px solid rgba(255,255,255,0.45); color:#09090d; font-size:13px; font-weight:900; display:flex; align-items:center; justify-content:center; }',
      '.pk-card.selected .pk-chk { background:var(--accent); border-color:var(--accent); }',
      '.pk-badge { position:absolute; top:7px; right:7px; padding:2px 6px; border-radius:3px; background:rgba(9,10,16,0.88); color:#fff; font-family:Consolas,monospace; font-size:9px; font-weight:800; letter-spacing:0.6px; }',
      '.pk-badge.video { background:var(--accent); color:#09090d; }',
      '.pk-meta { padding:7px 8px; display:flex; align-items:center; justify-content:space-between; gap:4px; }',
      '.pk-meta-txt { font-family:Consolas,monospace; font-size:10px; color:#c8cce0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }',
      '.pk-one { border:1px solid var(--line); background:#1b1e2f; color:#fff; width:22px; height:22px; border-radius:3px; cursor:pointer; display:flex; align-items:center; justify-content:center; flex-shrink:0; }',
      '.pk-one:hover { background:var(--accent); border-color:var(--accent); color:#09090d; }',
      '.pk-foot { padding:12px 18px; border-top:1px solid var(--line); display:flex; align-items:center; justify-content:space-between; gap:10px; background:rgba(9,10,16,0.6); }',
      '.pk-status { font-family:Consolas,monospace; font-size:11px; color:var(--muted); }',
      '.pk-dl-btn { padding:9px 18px; border:1px solid var(--accent); background:var(--accent); color:#09090d; font-family:"Bahnschrift",sans-serif; font-size:12px; font-weight:800; letter-spacing:1.2px; cursor:pointer; clip-path:polygon(7px 0,100% 0,100% calc(100% - 7px),calc(100% - 7px) 100%,0 100%,0 7px); box-shadow:0 0 14px var(--glow); }',
      '.pk-dl-btn:disabled { opacity:0.35; cursor:not-allowed; box-shadow:none; }',
      '@keyframes vel-edge-travel { to { transform:translateY(250%); } }',
      '@keyframes vel-energy-sweep { 0% { opacity:0; transform:translateX(-160%) skewX(-22deg); } 20% { opacity:.9; } 100% { opacity:0; transform:translateX(360%) skewX(-22deg); } }',
      '.sidebar::after { content:""; position:absolute; z-index:2; top:0; right:0; width:2px; height:40%; pointer-events:none; background:linear-gradient(180deg,transparent,var(--accent2),#fff,var(--accent),transparent); transform:translateY(-100%); animation:vel-edge-travel 3.8s linear infinite; }',
      '.sidebar,.topbar,.drawer,.side-btn,.ico-btn,.logo-btn,.pick-cta,.dl-cta,.btn-mini,.btn-ghost,.theme-card,.chip,.job-card,.hist-item,.media-pill { transition:color 160ms var(--ease-in),background-color 160ms var(--ease-in),border-color 160ms var(--ease-in),transform 150ms var(--ease-in),opacity 150ms var(--ease-in); }',
      '.job-card,.hist-item { contain:layout style paint; }',
      '.dl-cta,.btn-mini,.pk-dl-btn { position:relative; overflow:hidden; isolation:isolate; }',
      '.dl-cta::after,.btn-mini::after,.pk-dl-btn::after { content:""; position:absolute; top:-30%; bottom:-30%; left:-45%; width:32%; pointer-events:none; opacity:0; background:linear-gradient(90deg,transparent,rgba(255,255,255,.82),transparent); transform:skewX(-22deg); }',
      '.dl-cta:hover::after,.btn-mini:hover::after,.pk-dl-btn:hover::after { animation:vel-energy-sweep .72s ease-in-out infinite; }',
      ':host(.balanced-mode) .sidebar::after { animation-duration:6s; }',
      ':host(.balanced-mode) .dl-cta:hover::after,:host(.balanced-mode) .btn-mini:hover::after,:host(.balanced-mode) .pk-dl-btn:hover::after { animation-duration:1.1s; }',
      ':host(.eco-mode) .sidebar::after { display:none; }',
      ':host(.eco-mode) *,:host(.eco-mode) *::before,:host(.eco-mode) *::after { animation:none !important; transition:none !important; }',
      ':host(.eco-mode) .sidebar,:host(.eco-mode) .topbar,:host(.eco-mode) .drawer { backdrop-filter:none !important; -webkit-backdrop-filter:none !important; }',
      '@media (prefers-reduced-motion:reduce) { .sidebar::after { display:none; } *,*::before,*::after { animation:none !important; transition:none !important; } .sidebar,.topbar,.drawer { backdrop-filter:none !important; -webkit-backdrop-filter:none !important; } }'
    ].join('\n');
    shadow.appendChild(style);
    const navVideoBackground = document.createElement('video');
    navVideoBackground.className = 'nav-background-video';
    navVideoBackground.autoplay = true;
    navVideoBackground.playsInline = true;
    navVideoBackground.setAttribute('aria-hidden', 'true');
    navVideoBackground.muted = true;
    shadow.appendChild(navVideoBackground);

    // ---- Sidebar ----
    const btnLogo = el('button', { className: 'logo-btn', title: 'VEL Deck (Trang chủ)', onclick: () => go('vel://home') }, [ICONS.logo()]);
    const requestedAssetPaths = { logo: null, background: null };
    const customAssetData = { logo: '', background: '', video: '' };
    let lastNavBackgroundFitMode = null;

    function applyCustomAssets(cfg) {
      const config = cfg || state.config || {};
      const fitMode = safeBackgroundFitMode(config.background_fit_mode);
      const fitModeChanged = lastNavBackgroundFitMode !== null && lastNavBackgroundFitMode !== fitMode;
      const currentLogo = btnLogo.querySelector('.custom-logo');
      if (customAssetData.logo) {
        if (!currentLogo || currentLogo.getAttribute('src') !== customAssetData.logo) {
          const image = el('img', {
            className: 'custom-logo',
            src: customAssetData.logo,
            alt: 'VEL',
            onerror: () => {
              customAssetData.logo = '';
              applyCustomAssets(state.config);
            }
          });
          btnLogo.replaceChildren(image);
        }
      } else if (currentLogo) {
        btnLogo.replaceChildren(ICONS.logo());
      }

      const navBackgroundEnabled = !!config.background_apply_nav
        && (!!customAssetData.background || !!customAssetData.video);
      const navVideoEnabled = navBackgroundEnabled && !!customAssetData.video;
      host.classList.toggle('nav-bg-enabled', navBackgroundEnabled);
      host.classList.toggle('nav-video-enabled', navVideoEnabled);
      host.classList.toggle('focus-nav', !!config.focus_mode);
      navVideoBackground.classList.remove('mode-fill', 'mode-fit', 'mode-stretch', 'mode-tile', 'mode-center', 'mode-span');
      navVideoBackground.classList.add('mode-' + fitMode);
      if (navVideoEnabled) {
        host.style.removeProperty('--custom-bg-image');
        const opacity = Number.isInteger(config.background_overlay_opacity)
          ? Math.max(0, Math.min(100, config.background_overlay_opacity))
          : 42;
        host.style.setProperty('--nav-bg-overlay-opacity', String(opacity / 100));
        navVideoBackground.loop = config.background_video_loop !== false;
        navVideoBackground.muted = config.background_video_muted !== false;
        if (navVideoBackground.src !== customAssetData.video) {
          navVideoBackground.src = customAssetData.video;
        }
        if (fitModeChanged) {
          navVideoBackground.classList.add('mode-change');
          requestAnimationFrame(() => requestAnimationFrame(() => navVideoBackground.classList.remove('mode-change')));
        }
        const playResult = navVideoBackground.play();
        if (playResult && typeof playResult.catch === 'function') {
          playResult.catch(error => console.warn('[VEL CHROME] Không phát được video nền thanh điều hướng:', error));
        }
      } else if (navVideoBackground.hasAttribute('src')) {
        navVideoBackground.pause();
        navVideoBackground.removeAttribute('src');
        navVideoBackground.load();
      }
      if (navBackgroundEnabled && !navVideoEnabled) {
        host.style.setProperty('--custom-bg-image', 'url("' + customAssetData.background + '")');
        const opacity = Number.isInteger(config.background_overlay_opacity)
          ? Math.max(0, Math.min(100, config.background_overlay_opacity))
          : 42;
        host.style.setProperty('--nav-bg-overlay-opacity', String(opacity / 100));
        host.style.setProperty('--nav-bg-size', fitMode === 'fit' ? 'contain'
          : fitMode === 'stretch' ? '100% 100%'
          : (fitMode === 'tile' || fitMode === 'center') ? 'auto'
          : 'cover');
        host.style.setProperty('--nav-bg-repeat', fitMode === 'tile' ? 'repeat' : 'no-repeat');
      } else {
        if (!navVideoEnabled) host.style.removeProperty('--custom-bg-image');
        if (!navBackgroundEnabled) {
          host.style.removeProperty('--nav-bg-size');
          host.style.removeProperty('--nav-bg-repeat');
          host.style.removeProperty('--nav-bg-overlay-opacity');
        }
      }
      customLogoStatus.textContent = config.custom_logo_path
        ? 'Đang dùng logo tùy chỉnh'
        : 'Đang dùng logo chữ V mặc định';
      customBackgroundStatus.textContent = config.custom_background_video_path
        ? 'Đang dùng video nền MP4/WebM trên VEL DECK'
        : config.custom_background_path
          ? 'Đang dùng ảnh nền tùy chỉnh trên VEL DECK'
          : 'Đang dùng nền mặc định';
      lastNavBackgroundFitMode = fitMode;
    }

    function syncCustomAssets(cfg) {
      const config = cfg || state.config || {};
      const logoPath = config.custom_logo_path || '';
      const backgroundType = config.custom_background_video_path ? 'video' : 'image';
      const backgroundPath = config.background_apply_nav
        ? (backgroundType === 'video' ? config.custom_background_video_path : config.custom_background_path) || ''
        : '';
      const backgroundKey = backgroundPath ? backgroundType + ':' + backgroundPath : '';
      if (requestedAssetPaths.logo !== logoPath) {
        requestedAssetPaths.logo = logoPath;
        customAssetData.logo = '';
        if (logoPath) {
          withApi(api => api.get_custom_asset('logo').then(data => {
            if ((state.config || {}).custom_logo_path !== logoPath) return;
            customAssetData.logo = typeof data === 'string' ? data : '';
            applyCustomAssets(state.config);
          }));
        }
      }
      if (requestedAssetPaths.background !== backgroundKey) {
        requestedAssetPaths.background = backgroundKey;
        customAssetData.background = '';
        customAssetData.video = '';
        navVideoBackground.pause();
        navVideoBackground.removeAttribute('src');
        navVideoBackground.load();
        if (backgroundPath && backgroundType === 'video') {
          withApi(api => api.get_background_video_url().then(url => {
            if ((state.config || {}).custom_background_video_path !== backgroundPath) return;
            customAssetData.video = typeof url === 'string' ? url : '';
            applyCustomAssets(state.config);
          }));
        } else if (backgroundPath) {
          withApi(api => api.get_custom_asset('background').then(data => {
            if ((state.config || {}).custom_background_path !== backgroundPath) return;
            customAssetData.background = typeof data === 'string' ? data : '';
            applyCustomAssets(state.config);
          }));
        }
      }
      applyCustomAssets(config);
    }

    const btnHome = el('button', { className: 'side-btn', title: 'Trang chủ VEL Deck', onclick: () => go('vel://home') }, [ICONS.home()]);
    const btnTikTok = el('button', { className: 'side-btn', title: 'TikTok', onclick: () => { playSfx('click'); withApi(api => api.open_or_focus_site('https://www.tiktok.com')); } }, [ICONS.tiktok()]);
    const btnInsta = el('button', { className: 'side-btn', title: 'Instagram', onclick: () => { playSfx('click'); withApi(api => api.open_or_focus_site('https://www.instagram.com')); } }, [ICONS.insta()]);
    const btnX = el('button', { className: 'side-btn', title: 'X / Twitter', onclick: () => { playSfx('click'); withApi(api => api.open_or_focus_site('https://x.com')); } }, [ICONS.x()]);
    const btnYt = el('button', { className: 'side-btn', title: 'YouTube', onclick: () => { playSfx('click'); withApi(api => api.open_or_focus_site('https://www.youtube.com')); } }, [ICONS.yt()]);
    const btnFocus = el('button', { className: 'side-btn', title: 'Focus Mode (F11)', onclick: () => patchConfig({ focus_mode: !state.config.focus_mode }) }, [ICONS.focus()]);
    const dlBadge = el('span', { className: 'badge', text: '0' });
    const btnDlSide = el('button', { className: 'side-btn', title: 'Quản lý Downloads (Ctrl+J)', onclick: () => toggleDrawer('downloads') }, [ICONS.dl(), dlBadge]);
    const btnSettings = el('button', { className: 'side-btn', title: 'GX CONTROL — Đổi màu Theme & Cài đặt', onclick: () => toggleDrawer('settings') }, [ICONS.sliders()]);
    const btnFolder = el('button', { className: 'side-btn', title: 'Mở thư mục downloads', onclick: () => { playSfx('click'); withApi(api => api.open_folder()); } }, [ICONS.folder()]);

    const sidebar = el('aside', { className: 'sidebar' }, [
      btnLogo, btnHome, btnTikTok, btnInsta, btnX, btnYt,
      el('div', { className: 'side-sep' }),
      btnFocus,
      el('div', { className: 'spacer' }),
      btnDlSide, btnSettings, btnFolder
    ]);

    // ---- Topbar ----
    let syncWindowDragOverlay = null;
    const tabStrip = el('div', { className: 'tabs' });
    const omniInput = el('input', {
      className: 'omni-input',
      type: 'text',
      placeholder: 'Nhập URL hoặc tìm kiếm...',
      onfocus: () => omniInput.select(),
      onkeydown: e => {
        if (e.key === 'Enter') {
          playSfx('click');
          withApi(api => api.navigate(omniInput.value));
          omniInput.blur();
        }
      }
    });
    const pickCountEl = el('span', { className: 'pick-count', text: '' });
    const btnPickTop = el('button', {
      className: 'pick-cta',
      title: 'Chọn tải nhiều ảnh/video (Ctrl+Shift+M)',
      onclick: () => {
        playSfx('click');
        if (isHome()) {
          showToast({ message: 'Hãy mở trang có video/ảnh để chọn file', kind: 'warn' });
          return;
        }
        const postUrl = isSupportedPostUrl(location.href) ? location.href : '';
        grabMedia(API_TOKEN, { scopeEl: document, postUrl: postUrl, autoScan: !!postUrl });
      }
    }, [ICONS.grid(), el('span', { text: 'CHỌN' }), pickCountEl]);

    const windowDragSpacer = WINDOW_FRAMELESS ? el('div', { className: 'window-drag-spacer' }) : null;
    const windowControls = WINDOW_FRAMELESS ? el('div', { className: 'window-controls' }, [
      el('button', {
        className: 'window-control',
        type: 'button',
        title: 'Thu nhỏ',
        text: '—',
        onclick: event => {
          if (event.isTrusted) withApi(api => api.minimize_window());
        }
      }),
      el('button', {
        className: 'window-control',
        type: 'button',
        title: 'Phóng to / khôi phục',
        text: '□',
        onclick: event => {
          if (event.isTrusted) withApi(api => api.toggle_window_state());
        }
      }),
      el('button', {
        className: 'window-control close',
        type: 'button',
        title: 'Đóng VEL',
        text: '×',
        onclick: event => {
          if (event.isTrusted) withApi(api => api.close_window());
        }
      })
    ]) : null;
    const btnBack = el('button', {
      className: 'ico-btn',
      title: 'Quay lại',
      onclick: () => {
        playSfx('click');
        withApi(api => api.go_back(state.active_tab_id));
      }
    }, [ICONS.back()]);
    const btnFwd = el('button', {
      className: 'ico-btn',
      title: 'Tiến tới',
      onclick: () => {
        playSfx('click');
        withApi(api => api.go_forward(state.active_tab_id));
      }
    }, [ICONS.fwd()]);
    const tabsRowChildren = [
      tabStrip,
      el('button', { className: 'tab-add', title: 'Tab mới (Ctrl+T)', text: '+', onclick: () => { playSfx('click'); withApi(api => api.new_tab('vel://home')); } }),
    ];
    if (WINDOW_FRAMELESS) {
      tabsRowChildren.unshift(el('span', { className: 'window-mark', title: 'VEL', text: 'V' }));
      tabsRowChildren.push(windowDragSpacer, windowControls);
    }
    const topbarRowTabs = el('div', { className: 'topbar-row-tabs' }, tabsRowChildren);
    const topbarRowNav = el('div', { className: 'topbar-row-nav' }, [
      el('div', { className: 'nav-group' }, [
        btnBack,
        btnFwd,
        el('button', { className: 'ico-btn', title: 'Tải lại', onclick: () => { playSfx('click'); window.location.reload(); } }, [ICONS.reload()])
      ]),
      el('div', { className: 'omnibar' }, [el('span', { className: 'omni-dot' }), omniInput]),
      btnPickTop,
      el('button', {
        className: 'dl-cta',
        title: 'Tải video/ảnh trang này (Ctrl+D)',
        onclick: () => {
          playSfx('click');
          if (isHome()) {
            showToast({ message: 'Hãy mở trang có video/ảnh trước khi bấm TẢI', kind: 'warn' });
            return;
          }
          withApi(api => api.download_url(location.href));
        }
      }, [ICONS.dl(), el('span', { text: 'TẢI' })])
    ]);
    const topbar = el('header', { className: 'topbar' }, [topbarRowTabs, topbarRowNav]);
    if (WINDOW_FRAMELESS && APP_REGION_ENABLED) {
      topbar.classList.add('app-region-enabled');
    }

    // ---- Download Drawer ----
    const pasteInput = el('input', {
      className: 'paste-input',
      type: 'text',
      placeholder: 'Dán link TikTok, IG, X...',
      onkeydown: e => { if (e.key === 'Enter') triggerPasteDl(); }
    });
    function triggerPasteDl() {
      const v = pasteInput.value.trim();
      if (!v) return;
      playSfx('click');
      withApi(api => api.download_url(v));
      pasteInput.value = '';
    }
    const qualityChips = ['best', '1080p', 'mp3'].map(q => {
      const c = el('div', { className: 'chip', text: q.toUpperCase(), onclick: () => patchConfig({ quality: q }) });
      c.dataset.q = q;
      return c;
    });
    const queueList = el('div', { style: 'display:flex;flex-direction:column;gap:8px;' });
    const histList = el('div', { style: 'display:flex;flex-direction:column;gap:6px;' });
    const drawerDownloads = el('section', { className: 'drawer' }, [
      el('div', { className: 'dr-head' }, [
        el('span', { className: 'dr-title', text: 'DOWNLOAD CORE' }),
        el('button', { className: 'dr-close', text: '×', onclick: () => toggleDrawer(null) })
      ]),
      el('div', { className: 'dr-body' }, [
        el('div', { className: 'paste-row' }, [pasteInput, el('button', { className: 'btn-mini', text: 'PULL', onclick: triggerPasteDl })]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'CHẤT LƯỢNG MẶC ĐỊNH' })]),
        el('div', { className: 'chips' }, qualityChips),
        el('div', { className: 'sec-lbl' }, [
          el('span', { text: 'HÀNG ĐỢI' }),
          el('button', { className: 'btn-ghost', text: 'MỞ THƯ MỤC', onclick: () => { playSfx('click'); withApi(api => api.open_folder()); } })
        ]),
        queueList,
        el('div', { className: 'sec-lbl' }, [
          el('span', { text: 'LỊCH SỬ' }),
          el('button', { className: 'btn-ghost', text: 'XÓA', onclick: () => { playSfx('click'); withApi(api => api.clear_history()); } })
        ]),
        histList
      ])
    ]);

    // ---- GX CONTROL Settings Drawer ----
    let themeCards = [];
    let renderedCustomThemes = '';
    const themeGrid = el('div', { className: 'theme-grid' });

    function renderThemeCards(cfg) {
      const customThemes = (cfg && Array.isArray(cfg.custom_themes) ? cfg.custom_themes : [])
        .filter(item => item && typeof item.name === 'string'
          && /^#[0-9a-f]{6}$/i.test(item.a || '')
          && /^#[0-9a-f]{6}$/i.test(item.b || ''));
      const signature = JSON.stringify(customThemes);
      if (signature === renderedCustomThemes && themeCards.length) return;
      renderedCustomThemes = signature;
      themeCards = [];
      themeGrid.replaceChildren();
      Object.keys(THEMES).forEach(key => {
        const theme = THEMES[key];
        const card = el('div', {
          className: 'theme-card',
          style: '--tc:' + theme.accent + ';--tg:' + theme.glow + ';',
          onclick: () => patchConfig({ theme: key })
        }, [el('div', { className: 'theme-swatch' }), el('div', { className: 'theme-lbl', text: theme.name })]);
        card.dataset.t = key;
        themeCards.push(card);
        themeGrid.appendChild(card);
      });
      customThemes.forEach(theme => {
        const accent = safeHexColor(theme.a, THEMES.crimson.accent);
        const card = el('div', {
          className: 'theme-card',
          style: '--tc:' + accent + ';--tg:' + rgbaFromHex(accent, 0.48) + ';',
          onclick: () => patchConfig({ theme: 'custom:' + theme.name })
        }, [
          el('div', { className: 'theme-swatch' }),
          el('div', { className: 'theme-lbl', text: theme.name }),
          el('button', {
            className: 'theme-delete',
            title: 'Xóa theme tùy chỉnh',
            text: '×',
            onclick: event => {
              event.stopPropagation();
              withApi(api => api.delete_custom_theme(theme.name));
            }
          })
        ]);
        card.dataset.t = 'custom:' + theme.name;
        themeCards.push(card);
        themeGrid.appendChild(card);
      });
    }

    const customThemeNameInput = el('input', {
      className: 'paste-input',
      type: 'text',
      maxlength: '32',
      placeholder: 'Tên theme (tối đa 32 ký tự)'
    });
    const customThemeColorA = el('input', { className: 'color-input', type: 'color', value: '#fa1e4e', title: 'Màu accent chính' });
    const customThemeColorB = el('input', { className: 'color-input', type: 'color', value: '#ff6086', title: 'Màu accent phụ' });
    const customThemeStatus = el('span', { className: 'setting-status', text: '0/10 theme tùy chỉnh' });
    const btnSaveCustomTheme = el('button', {
      className: 'btn-mini',
      text: 'LƯU THEME NÀY',
      onclick: () => {
        const name = customThemeNameInput.value.trim();
        withApi(api => api.save_custom_theme(name, {
          a: customThemeColorA.value,
          b: customThemeColorB.value
        }));
      }
    });

    const customLogoStatus = el('span', { className: 'setting-status' });
    const btnChooseLogo = el('button', {
      className: 'btn-ghost',
      text: 'CHỌN ẢNH LOGO MỚI',
      onclick: () => withApi(api => api.set_custom_logo())
    });
    const btnResetLogo = el('button', {
      className: 'btn-ghost',
      text: 'KHÔI PHỤC MẶC ĐỊNH',
      onclick: () => withApi(api => api.reset_logo())
    });

    const customBackgroundStatus = el('span', { className: 'setting-status' });
    const backgroundVideoInfo = el('span', {
      className: 'setting-status',
      text: 'MP4/WebM · tối đa 512 MB · tự phát; lặp và tắt tiếng mặc định bật'
    });
    const btnChooseBackground = el('button', {
      className: 'btn-ghost',
      text: 'CHỌN ẢNH NỀN MỚI',
      onclick: () => withApi(api => api.set_background_image())
    });
    const btnResetBackground = el('button', {
      className: 'btn-ghost',
      text: 'KHÔI PHỤC MẶC ĐỊNH',
      onclick: () => withApi(api => api.reset_background())
    });
    const btnChooseBackgroundVideo = el('button', {
      className: 'btn-ghost',
      text: 'CHỌN VIDEO NỀN',
      onclick: () => withApi(api => api.set_background_video())
    });
    const backgroundFitSelect = el('select', {
      onchange: () => {
        const mode = safeBackgroundFitMode(backgroundFitSelect.value);
        if (mode !== backgroundFitSelect.value) {
          backgroundFitSelect.value = safeBackgroundFitMode(state.config.background_fit_mode);
          showToast({ message: 'Chế độ hiển thị nền không hợp lệ', kind: 'warn' });
          return;
        }
        state.config = Object.assign({}, state.config, { background_fit_mode: mode });
        applyTheme(state.config);
        applyCustomAssets(state.config);
        if (typeof homeSync === 'function') homeSync(state);
        withApi(api => api.set_background_fit_mode(mode));
        if (mode === 'tile' && state.config.custom_background_video_path) {
          showToast({ message: 'Tile chỉ áp dụng cho ảnh; video dùng Fill', kind: 'info' });
        }
      }
    }, [
      ['fill', 'Fill (Lấp đầy)'],
      ['fit', 'Fit (Vừa khít)'],
      ['stretch', 'Stretch (Kéo giãn)'],
      ['tile', 'Tile (Xếp lát)'],
      ['center', 'Center (Căn giữa)'],
      ['span', 'Span (Trải dài)']
    ].map(pair => el('option', { value: pair[0], text: pair[1] })));
    const backgroundOverlaySlider = el('input', { type: 'range', min: '0', max: '100', step: '1' });
    const backgroundOverlayValue = el('span', { className: 'setting-status' });
    backgroundOverlaySlider.addEventListener('input', () => {
      backgroundOverlayValue.textContent = backgroundOverlaySlider.value + '%';
    });
    backgroundOverlaySlider.addEventListener('change', () => {
      patchConfig({ background_overlay_opacity: Number(backgroundOverlaySlider.value) });
    });
    const togBackgroundNav = el('div', {
      className: 'toggle',
      onclick: () => patchConfig({ background_apply_nav: !state.config.background_apply_nav })
    });
    const togBackgroundVideoLoop = el('div', {
      className: 'toggle',
      onclick: () => patchConfig({ background_video_loop: !state.config.background_video_loop })
    });
    const togBackgroundVideoMuted = el('div', {
      className: 'toggle',
      onclick: () => patchConfig({ background_video_muted: !state.config.background_video_muted })
    });

    const selCookie = el('select', { onchange: () => patchConfig({ cookie_browser: selCookie.value }) }, [
      ['none', 'Tắt'],
      ['cookies_txt', 'File cookies.txt (Khuyên dùng)'],
      ['opera_gx', 'Opera GX'],
      ['edge', 'Edge'],
      ['chrome', 'Chrome'],
      ['firefox', 'Firefox'],
      ['brave', 'Brave']
    ].map(pair => el('option', { value: pair[0], text: pair[1] })));

    const togOverlay = el('div', {
      className: 'toggle',
      onclick: () => patchConfig({ overlay_btn: state.config.overlay_btn === false })
    });

    const selOverlayPos = el('select', {
      onchange: () => patchConfig({ overlay_pos: selOverlayPos.value })
    }, [
      ['inside', 'Trong góc trên'],
      ['top', 'Phía trên'],
      ['bottom', 'Phía dưới']
    ].map(pair => el('option', { value: pair[0], text: pair[1] })));

    const togSfx = el('div', {
      className: 'toggle',
      onclick: () => patchConfig({ sfx: !state.config.sfx })
    });

    const selGlow = el('select', {
      onchange: () => patchConfig({ glow: selGlow.value })
    }, [el('option', { value: 'high', text: 'Mạnh' }), el('option', { value: 'low', text: 'Dịu mắt' })]);

    const selPerformanceMode = el('select', {
      onchange: () => patchConfig({ performance_mode: selPerformanceMode.value })
    }, [
      el('option', { value: 'full', text: 'Đầy đủ hiệu ứng' }),
      el('option', { value: 'balanced', text: 'Cân bằng' }),
      el('option', { value: 'eco', text: 'Tiết kiệm' })
    ]);

    const kbdRows = [];
    [
      ['Thanh địa chỉ', 'Ctrl + L'],
      ['Tab mới', 'Ctrl + T'],
      ['Downloads Drawer', 'Ctrl + J'],
      ['Chọn tải nhiều file', 'Ctrl + Shift + M'],
      ['Tải media trang này', 'Ctrl + D'],
      ['Ẩn/hiện thanh trên', 'F11'],
      ['Đóng bảng', 'Esc']
    ].forEach(pair => {
      kbdRows.push(el('span', { text: pair[0] }));
      kbdRows.push(el('span', { className: 'kbd', text: pair[1] }));
    });

    const drawerSettings = el('section', { className: 'drawer' }, [
      el('div', { className: 'dr-head' }, [
        el('span', { className: 'dr-title', text: 'GX CONTROL' }),
        el('button', { className: 'dr-close', text: '×', onclick: () => toggleDrawer(null) })
      ]),
      el('div', { className: 'dr-body' }, [
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'NEON THEME' })]),
        themeGrid,
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'THEME TÙY CHỈNH' })]),
        el('div', { className: 'custom-theme-form' }, [
          customThemeNameInput,
          el('div', { className: 'color-input-row' }, [
            el('span', { className: 'setting-status', text: 'Accent chính' }),
            customThemeColorA,
            el('span', { className: 'setting-status', text: 'Accent phụ' }),
            customThemeColorB
          ]),
          btnSaveCustomTheme,
          customThemeStatus
        ]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'LOGO TÙY CHỈNH' })]),
        el('div', { className: 'file-setting' }, [
          customLogoStatus,
          el('div', { className: 'file-action-row' }, [btnChooseLogo, btnResetLogo])
        ]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'ẢNH NỀN' })]),
        el('div', { className: 'file-setting' }, [
          customBackgroundStatus,
          backgroundVideoInfo,
          el('div', { className: 'file-action-row' }, [btnChooseBackground, btnChooseBackgroundVideo, btnResetBackground]),
          el('div', { className: 'setting-row' }, [el('span', { text: 'Cách hiển thị nền' }), backgroundFitSelect]),
          el('span', { className: 'setting-status', text: 'Tile chỉ áp dụng cho ảnh; video tự dùng Fill. Span được tối giản cho một cửa sổ.' }),
          el('div', { className: 'setting-row' }, [
            el('span', { text: 'Độ tối overlay' }),
            el('div', { className: 'range-setting' }, [backgroundOverlaySlider, backgroundOverlayValue])
          ]),
          el('div', { className: 'setting-row' }, [el('span', { text: 'Áp dụng cho thanh điều hướng' }), togBackgroundNav]),
          el('div', { className: 'setting-row' }, [el('span', { text: 'Lặp lại video nền' }), togBackgroundVideoLoop]),
          el('div', { className: 'setting-row' }, [el('span', { text: 'Tắt tiếng video nền' }), togBackgroundVideoMuted])
        ]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'CHẾ ĐỘ HIỆU NĂNG' })]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Mức hiệu ứng giao diện' }), selPerformanceMode]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'NÚT TẢI KIỂU CỐC CỐC' })]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Hiện nút nổi trên media' }), togOverlay]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Vị trí nút nổi' }), selOverlayPos]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'TẢI BÀI CẦN ĐĂNG NHẬP' })]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Cookie trình duyệt' }), selCookie]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'HIỆU ỨNG & ÂM THANH' })]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Âm thanh click gaming' }), togSfx]),
        el('div', { className: 'setting-row' }, [el('span', { text: 'Độ sáng viền Neon' }), selGlow]),
        el('div', { className: 'sec-lbl' }, [el('span', { text: 'PHÍM TẮT' })]),
        el('div', { className: 'kbd-grid' }, kbdRows)
      ])
    ]);

    // ---- Floating Cốc Cốc Pill ----
    const pillTag = el('span', { className: 'mp-tag', text: 'IMG' });
    const pillBtnDl = el('button', { className: 'mp-btn', title: 'Tải ngay file này', onclick: handlePillDownload }, [ICONS.dl(), el('span', { text: 'Tải' })]);
    const pillBtnPickLabel = el('span', { text: 'Chọn' });
    const pillBtnPick = el('button', { className: 'mp-btn sec', title: 'Mở bảng chọn nhiều file', onclick: handlePillPick }, [ICONS.grid(), pillBtnPickLabel]);
    const mediaPill = el('div', { className: 'media-pill' }, [pillTag, pillBtnDl, pillBtnPick]);

    // ---- Multi-File Picker Modal ----
    const pkSrcLabel = el('span', { className: 'pk-src', text: 'Trang hiện tại' });
    const pkStatus = el('span', { className: 'pk-status', text: 'Đã chọn: 0 file' });
    const pkGrid = el('div', { className: 'pk-grid' });
    const pkEmpty = el('div', { className: 'empty', text: 'Không tìm thấy ảnh/video phù hợp.' });
    const pkBody = el('div', { className: 'pk-body' }, [pkGrid]);
    const pkDlBtn = el('button', { className: 'pk-dl-btn', text: 'TẢI ĐÃ CHỌN (0)', onclick: downloadSelectedFromPicker });
    const pkScanBtn = el('button', { className: 'btn-ghost', text: 'QUÉT FULL ALBUM', onclick: () => { if (pickerState.postUrl) runDeepScan(pickerState.postUrl); } });
    const pkSwitchDomBtn = el('button', { className: 'btn-ghost', text: 'XEM DOM TRANG', onclick: switchBackToDom });

    const pkFilterChips = [
      ['all', 'Tất cả'],
      ['video', 'Video'],
      ['image', 'Ảnh']
    ].map(pair => {
      const c = el('button', {
        className: 'pk-chip' + (pair[0] === 'all' ? ' active' : ''),
        text: pair[1],
        onclick: () => {
          playSfx('click');
          pickerState.filter = pair[0];
          renderPicker();
        }
      });
      c.dataset.f = pair[0];
      return c;
    });

    const pickerModal = el('div', { className: 'picker-modal' }, [
      el('div', { className: 'pk-head' }, [
        el('div', { className: 'pk-title-wrap' }, [
          el('span', { className: 'pk-title', text: 'MEDIA PICKER' }),
          pkSrcLabel
        ]),
        el('button', { className: 'dr-close', text: '×', onclick: closePicker })
      ]),
      el('div', { className: 'pk-tools' }, [
        el('div', { className: 'pk-filters' }, pkFilterChips),
        el('div', { className: 'pk-actions' }, [
          pkSwitchDomBtn,
          pkScanBtn,
          el('button', { className: 'btn-ghost', text: 'CHỌN TẤT CẢ', onclick: selectAllVisible }),
          el('button', { className: 'btn-ghost', text: 'BỎ CHỌN', onclick: clearSelection })
        ])
      ]),
      pkBody,
      el('div', { className: 'pk-foot' }, [pkStatus, pkDlBtn])
    ]);

    const pickerBackdrop = el('div', {
      className: 'picker-backdrop',
      onclick: e => { if (e.target === pickerBackdrop) closePicker(); }
    }, [pickerModal]);

    const toastEl = el('div', { className: 'toast' });
    const windowFrameBorder = WINDOW_FRAMELESS ? el('div', { className: 'window-frame-border', 'aria-hidden': 'true' }) : null;

    shadow.appendChild(sidebar);
    shadow.appendChild(topbar);
    shadow.appendChild(drawerDownloads);
    shadow.appendChild(drawerSettings);
    shadow.appendChild(mediaPill);
    shadow.appendChild(pickerBackdrop);
    shadow.appendChild(toastEl);
    if (windowFrameBorder) shadow.appendChild(windowFrameBorder);

    // app-region trong Shadow DOM cần kiểm thử native; đặt VEL_WEBVIEW_APP_REGION=0
    // nếu WebView2 không nhận CSS này để dùng overlay fallback bên dưới.
    if (WINDOW_FRAMELESS && windowDragSpacer && !APP_REGION_ENABLED) {
      const dragOverlay = document.createElement('div');
      dragOverlay.setAttribute('aria-hidden', 'true');
      dragOverlay.style.cssText = [
        'position:fixed!important',
        'z-index:2147483647!important',
        'display:block!important',
        'padding:0!important',
        'margin:0!important',
        'border:0!important',
        'background:transparent!important',
        'pointer-events:auto!important',
        'cursor:move!important',
        'user-select:none!important',
        '-webkit-user-select:none!important'
      ].join(';');

      syncWindowDragOverlay = () => {
        const rect = windowDragSpacer.getBoundingClientRect();
        const topGutter = Math.min(8, rect.height);
        const dragHeight = Math.max(0, rect.height - topGutter);
        dragOverlay.style.left = rect.left + 'px';
        dragOverlay.style.top = rect.top + topGutter + 'px';
        dragOverlay.style.width = rect.width + 'px';
        dragOverlay.style.height = dragHeight + 'px';
        dragOverlay.style.display = rect.width > 0 && dragHeight > 0 ? 'block' : 'none';
      };

      dragOverlay.addEventListener('click', event => {
        if (event.isTrusted && event.detail === 2) {
          event.preventDefault();
          withApi(api => api.toggle_window_state());
        }
      });
      let dragStartPoint = null;
      const startNativeDragAfterMove = event => {
        if (!dragStartPoint || !event.buttons) return;
        const dx = event.screenX - dragStartPoint.x;
        const dy = event.screenY - dragStartPoint.y;
        if (dx * dx + dy * dy < 16) return;
        dragStartPoint = null;
        withApi(api => api.begin_window_drag());
      };
      const clearPendingDrag = () => { dragStartPoint = null; };
      dragOverlay.addEventListener('mousedown', event => {
        if (!event.isTrusted || event.button !== 0) return;
        event.preventDefault();
        dragStartPoint = { x: event.screenX, y: event.screenY };
      });
      window.addEventListener('mousemove', startNativeDragAfterMove);
      window.addEventListener('mouseup', clearPendingDrag);
      window.addEventListener('blur', clearPendingDrag);
      document.body.appendChild(dragOverlay);
      window.addEventListener('resize', syncWindowDragOverlay, { passive: true });
      if (typeof ResizeObserver === 'function') {
        const dragOverlayObserver = new ResizeObserver(syncWindowDragOverlay);
        dragOverlayObserver.observe(windowDragSpacer);
      }
      syncWindowDragOverlay();
    }

    // ---- Media Detection Helpers ----
    function isSupportedPostUrl(u) {
      if (!u || typeof u !== 'string') return false;
      return POST_PATTERNS.some(rx => rx.test(u));
    }

    function extractCanonicalPost(rawUrl) {
      const url = new URL(rawUrl);
      const path = url.pathname.replace(/\/+$/, '') || '/';
      const isYouTubeWatch = /^(?:www\.|m\.)?youtube\.com$/i.test(url.hostname) && path === '/watch';
      let query = '';
      if (isYouTubeWatch) {
        const videoId = url.searchParams.get('v');
        if (videoId) query = '?v=' + encodeURIComponent(videoId);
      }
      return { url: url.origin + path + (path === '/' || isYouTubeWatch ? '' : '/') + query };
    }

    function bestImgUrl(img) {
      const srcset = img.getAttribute('srcset') || '';
      if (srcset) {
        let bestUrl = '';
        let bestW = 0;
        const matches = srcset.matchAll(/(\S+)\s+(\d+)w/g);
        for (const m of matches) {
          const w = parseInt(m[2], 10) || 0;
          if (m[1].indexOf('http') === 0 && w >= bestW) {
            bestW = w;
            bestUrl = m[1];
          }
        }
        if (bestUrl) return bestUrl;
      }
      return img.currentSrc || img.src || '';
    }

    function isGoodMedia(node) {
      if (!node || !node.getBoundingClientRect) return false;
      if (node === host || host.contains(node)) return false;
      const r = node.getBoundingClientRect();
      if (r.width < 150 || r.height < 110) return false;
      if (r.bottom < 0 || r.right < 0 || r.top > window.innerHeight + 80 || r.left > window.innerWidth + 80) return false;
      const cs = window.getComputedStyle(node);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity || '1') < 0.15) return false;
      if (node.tagName === 'IMG') {
        const src = bestImgUrl(node);
        if (!src || src.indexOf('data:image/svg') === 0) return false;
        if (/profile_images|\/emoji\/|static\/images|favicon/i.test(src)) return false;
        if (node.naturalWidth > 0 && node.naturalWidth < 180) return false;
        if (node.naturalHeight > 0 && node.naturalHeight < 120) return false;
      }
      return true;
    }

    function findPostContainer(node) {
      let cur = node;
      let steps = 0;
      while (cur && cur !== document.body && steps < 30) {
        if (
          cur.tagName === 'ARTICLE' ||
          cur.getAttribute('role') === 'dialog' ||
          cur.getAttribute('data-testid') === 'tweet'
        ) {
          return cur;
        }
        cur = cur.parentElement;
        steps++;
      }
      return document.body;
    }

    function findPostUrl(node) {
      if (isSupportedPostUrl(location.href)) return location.href;
      const box = findPostContainer(node);
      if (box && box !== document.body) {
        const links = box.querySelectorAll('a[href]');
        for (let i = 0; i < links.length; i++) {
          const href = links[i].href || '';
          if (isSupportedPostUrl(href)) return href;
        }
      }
      let cur = node && node.parentElement;
      let steps = 0;
      while (cur && cur !== document.body && steps < 25) {
        const links = cur.querySelectorAll('a[href]');
        for (let i = 0; i < links.length; i++) {
          const href = links[i].href || '';
          if (isSupportedPostUrl(href)) return href;
        }
        cur = cur.parentElement;
        steps++;
      }
      const p = location.pathname.replace(/^\/+|\/+$/g, '');
      return (p && p !== 'home' && p !== 'explore') ? location.href : '';
    }

    function directVideoUrl(node) {
      const candidates = [node.currentSrc, node.src, node.getAttribute('src')];
      node.querySelectorAll('source[src]').forEach(source => {
        candidates.push(source.src || source.getAttribute('src') || '');
      });
      return candidates.find(src => src && (src.indexOf('http://') === 0 || src.indexOf('https://') === 0)) || '';
    }

    const trackedMediaNodes = new Set();

    function collectDomMedia(scopeEl) {
      const root = scopeEl && scopeEl.querySelectorAll ? scopeEl : document;
      const nodes = root.querySelectorAll('video, img');
      const seen = new Set();
      const out = [];
      let counter = 0;
      for (let i = 0; i < nodes.length; i++) {
        const node = nodes[i];
        const r = node.getBoundingClientRect();
        if (r.width < 130 || r.height < 100) continue;
        const cs = window.getComputedStyle(node);
        if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity || '1') < 0.15) continue;

        if (node.tagName === 'VIDEO') {
          const postUrl = findPostUrl(node);
          const vSrc = directVideoUrl(node);
          const isDirect = !!vSrc;
          const key = isDirect ? vSrc : ('vid:' + (postUrl || location.href) + ':' + Math.round(r.top));
          if (seen.has(key)) continue;
          seen.add(key);
          counter++;
          out.push({
            id: 'dom_' + counter,
            index: counter,
            kind: 'video',
            url: isDirect ? vSrc : (postUrl || location.href),
            thumb: node.poster || '',
            width: node.videoWidth || Math.round(r.width),
            height: node.videoHeight || Math.round(r.height),
            ext: 'mp4',
            name: 'Video #' + counter,
            mode: isDirect ? 'direct' : 'ytdlp',
            postUrl: postUrl
          });
        } else if (node.tagName === 'IMG') {
          const src = bestImgUrl(node);
          const isHttp = src && src.indexOf('http') === 0;
          const isDataImage = /^data:image\/(?:jpeg|jpg|png|webp|gif|bmp|avif)(?:[;,])/i.test(src || '');
          if (!isHttp && !isDataImage) continue;
          if (/profile_images|\/emoji\/|static\/images|favicon/i.test(src)) continue;
          if (node.naturalWidth > 0 && node.naturalWidth < 180) continue;
          if (seen.has(src)) continue;
          seen.add(src);
          counter++;
          const postUrl = findPostUrl(node);
          out.push({
            id: 'dom_' + counter,
            index: counter,
            kind: 'image',
            url: src,
            thumb: src,
            width: node.naturalWidth || Math.round(r.width),
            height: node.naturalHeight || Math.round(r.height),
            ext: 'img',
            name: 'Ảnh #' + counter,
            mode: 'direct',
            postUrl: postUrl
          });
        }
      }
      return out;
    }

    // ---- Floating Overlay Controller ----
    let activeMediaEl = null;
    let activePostUrl = '';
    let activeContainerEl = null;
    let pillHovered = false;
    let hideTimer = null;
    let mediaScanQueued = false;
    let mediaScanTimer = null;
    let lastMediaScan = 0;
    let mediaDetectionEnabled = false;
    let lastMouse = { x: -1, y: -1 };

    function positionPill() {
      if (!activeMediaEl || !document.body.contains(activeMediaEl)) {
        hidePill();
        return;
      }
      if (state.config.overlay_btn === false || isHome() || pickerState.open) {
        hidePill();
        return;
      }
      const r = activeMediaEl.getBoundingClientRect();
      if (r.width < 100 || r.height < 80 || r.bottom < 48 || r.top > window.innerHeight - 10) {
        hidePill();
        return;
      }
      mediaPill.classList.add('show');
      const pw = mediaPill.offsetWidth || 152;
      const ph = mediaPill.offsetHeight || 35;
      const minTop = state.config.focus_mode ? 8 : 52;
      const pos = state.config.overlay_pos || 'inside';
      let top = r.top + 10;
      let left = r.right - pw - 10;
      if (pos === 'top') {
        top = r.top - ph - 6;
        if (top < minTop) top = r.top + 8;
        left = r.right - pw - 2;
      } else if (pos === 'bottom') {
        top = r.bottom + 6;
        if (top + ph > window.innerHeight - 8) top = r.bottom - ph - 8;
        left = r.right - pw - 2;
      }
      left = Math.max(62, Math.min(window.innerWidth - pw - 8, left));
      top = Math.max(minTop, Math.min(window.innerHeight - ph - 8, top));
      mediaPill.style.left = Math.round(left) + 'px';
      mediaPill.style.top = Math.round(top) + 'px';
    }

    function hidePill() {
      mediaPill.classList.remove('show');
      activeMediaEl = null;
    }

    function showPillFor(node) {
      clearTimeout(hideTimer);
      if (activeMediaEl !== node) {
        activeMediaEl = node;
        activeContainerEl = findPostContainer(node);
        activePostUrl = findPostUrl(node);
      }
      const isVid = node.tagName === 'VIDEO';
      pillTag.textContent = isVid ? 'VIDEO' : 'ẢNH';
      const boxCount = (activeContainerEl && activeContainerEl !== document.body)
        ? collectDomMedia(activeContainerEl).length
        : 0;
      if (boxCount >= 2) {
        pillBtnPick.style.display = 'inline-flex';
        pillBtnPickLabel.textContent = 'Chọn (' + boxCount + ')';
      } else if (isSupportedPostUrl(activePostUrl)) {
        pillBtnPick.style.display = 'inline-flex';
        pillBtnPickLabel.textContent = 'Chọn';
      } else {
        pillBtnPick.style.display = 'inline-flex';
        pillBtnPickLabel.textContent = 'Tất cả';
      }
      positionPill();
    }

    function pickMediaUnderCursor(x, y) {
      let bestVideo = null;
      let bestImg = null;
      const layers = document.elementsFromPoint(x, y);
      for (let i = 0; i < layers.length; i++) {
        let node = layers[i];
        while (node && node !== document.body) {
          if ((node.tagName === 'VIDEO' || node.tagName === 'IMG') && isGoodMedia(node)) {
            if (node.tagName === 'VIDEO') bestVideo = bestVideo || node;
            else bestImg = bestImg || node;
            break;
          }
          node = node.parentElement;
        }
      }
      return bestVideo || bestImg;
    }

    function processMediaMouseMove() {
      mediaScanQueued = false;
      mediaScanTimer = null;
      lastMediaScan = performance.now();
      if (!mediaDetectionEnabled || isHome() || pickerState.open) return;
      const hit = pickMediaUnderCursor(lastMouse.x, lastMouse.y);
      if (hit) {
        showPillFor(hit);
      } else if (!pillHovered) {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => { if (!pillHovered) hidePill(); }, 380);
      }
    }

    function handleMediaMouseMove(e) {
      if (e.composedPath && e.composedPath().indexOf(host) !== -1) return;
      lastMouse.x = e.clientX;
      lastMouse.y = e.clientY;
      if (mediaScanQueued) return;
      mediaScanQueued = true;
      const wait = Math.max(0, 65 - (performance.now() - lastMediaScan));
      mediaScanTimer = setTimeout(processMediaMouseMove, wait);
    }

    function setMediaDetection(enabled) {
      const shouldEnable = !!enabled && !isHome();
      if (shouldEnable === mediaDetectionEnabled) return;
      mediaDetectionEnabled = shouldEnable;
      if (shouldEnable) {
        document.addEventListener('mousemove', handleMediaMouseMove, { passive: true });
      } else {
        document.removeEventListener('mousemove', handleMediaMouseMove);
        clearTimeout(mediaScanTimer);
        mediaScanTimer = null;
        mediaScanQueued = false;
        hidePill();
      }
    }

    mediaPill.addEventListener('mouseenter', () => {
      pillHovered = true;
      clearTimeout(hideTimer);
    });
    mediaPill.addEventListener('mouseleave', () => {
      pillHovered = false;
      hideTimer = setTimeout(() => { if (!pillHovered) hidePill(); }, 400);
    });

    window.addEventListener('scroll', () => {
      if (activeMediaEl) positionPill();
    }, { passive: true });
    window.addEventListener('resize', () => {
      if (activeMediaEl) positionPill();
    }, { passive: true });

    function downloadBlobVideo(node, postUrl) {
      const fallback = message => {
        if (postUrl) {
          withApi(api => api.download_url(postUrl));
        } else {
          showToast({ message: message, kind: 'warn' });
        }
      };
      const src = node.currentSrc || node.src || '';
      fetch(src).then(response => {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.blob();
      }).then(blob => {
        if (blob.size > 36 * 1024 * 1024) {
          fallback('Video vượt giới hạn tải trực tiếp 36 MB và không tìm thấy link bài gốc.');
          return;
        }
        const type = /^video\/(?:mp4|webm|quicktime)$/i.test(blob.type) ? blob.type : 'video/mp4';
        const mediaBlob = blob.type === type ? blob : new Blob([blob], { type: type });
        const reader = new FileReader();
        reader.onload = () => {
          if (typeof reader.result !== 'string') {
            fallback('Không thể chuyển video để tải và không tìm thấy link bài gốc.');
            return;
          }
          withApi(api => api.download_direct_items([{
            type: 'direct',
            url: reader.result,
            kind: 'video',
            name: 'video',
            referer: location.href
          }], postUrl));
        };
        reader.onerror = () => fallback('Không thể đọc video blob và không tìm thấy link bài gốc.');
        reader.readAsDataURL(mediaBlob);
      }).catch(err => {
        reportError(err);
        const reason = String(err && err.message ? err.message : err).slice(0, 100);
        fallback('Không đọc được video trực tiếp (' + reason + ') và không tìm thấy link bài gốc.');
      });
    }

    function handlePillDownload(e) {
      e.stopPropagation();
      playSfx('click');
      if (!activeMediaEl) return;
      const node = activeMediaEl;
      const postUrl = findPostUrl(node) || activePostUrl;
      if (node.tagName === 'IMG') {
        const src = bestImgUrl(node);
        if (src && (src.indexOf('http') === 0 || /^data:image\/(?:jpeg|jpg|png|webp|gif|bmp|avif)(?:[;,])/i.test(src))) {
          withApi(api => api.download_direct_items([{ type: 'direct', url: src, kind: 'image', referer: location.href }], postUrl));
          return;
        }
      } else if (node.tagName === 'VIDEO') {
        const src = directVideoUrl(node);
        if (src) {
          withApi(api => api.download_direct_items([{ type: 'direct', url: src, kind: 'video', referer: location.href }], postUrl));
          return;
        }
        const blobSrc = node.currentSrc || node.src || '';
        if (blobSrc.indexOf('blob:') === 0) {
          downloadBlobVideo(node, postUrl);
          return;
        }
      }
      if (postUrl) {
        withApi(api => api.download_url(postUrl));
      } else {
        showToast({ message: 'Không tìm thấy link bài gốc — thử bấm nút Chọn', kind: 'warn' });
      }
    }

    function handlePillPick(e) {
      e.stopPropagation();
      playSfx('click');
      if (!activeMediaEl) return;
      const postUrl = findPostUrl(activeMediaEl) || activePostUrl;
      const scope = (activeContainerEl && activeContainerEl !== document.body) ? activeContainerEl : document;
      hidePill();
      grabMedia(API_TOKEN, { scopeEl: scope, postUrl: postUrl, autoScan: isSupportedPostUrl(postUrl) });
    }

    // ---- Media Picker Modal Logic ----
    const pickerState = {
      open: false,
      mode: 'dom', // dom | gallery-dl | yt-dlp
      postUrl: '',
      domItems: [],
      remoteItems: [],
      filter: 'all',
      selected: new Set(),
      scanning: false,
      scanToken: 0
    };

    function activeItems() {
      const base = pickerState.mode === 'dom' ? pickerState.domItems : pickerState.remoteItems;
      if (pickerState.filter === 'all') return base;
      return base.filter(it => it.kind === pickerState.filter);
    }

    function updatePickerFooter() {
      const count = pickerState.selected.size;
      pkStatus.textContent = pickerState.scanning
        ? 'Đang quét full album gốc... (đã chọn: ' + count + ')'
        : 'Đã chọn: ' + count + ' file';
      pkDlBtn.textContent = 'TẢI ĐÃ CHỌN (' + count + ')';
      pkDlBtn.disabled = count === 0;
    }

    function renderPicker() {
      pkFilterChips.forEach(c => c.classList.toggle('active', c.dataset.f === pickerState.filter));
      pkScanBtn.style.display = isSupportedPostUrl(pickerState.postUrl) ? 'inline-block' : 'none';
      pkSwitchDomBtn.style.display = (pickerState.mode !== 'dom' && pickerState.domItems.length > 0) ? 'inline-block' : 'none';

      if (pickerState.scanning) {
        pkSrcLabel.textContent = 'Đang quét full bài gốc...';
      } else if (pickerState.mode === 'gallery-dl') {
        pkSrcLabel.textContent = 'Full album (' + pickerState.remoteItems.length + ' file · gallery-dl)';
      } else if (pickerState.mode === 'yt-dlp') {
        pkSrcLabel.textContent = 'Video gốc (yt-dlp)';
      } else {
        pkSrcLabel.textContent = 'Media trên trang (' + pickerState.domItems.length + ' file)';
      }

      const list = activeItems();
      pkGrid.replaceChildren();
      if (!list.length) {
        pkBody.replaceChildren(pkEmpty);
        pkEmpty.textContent = pickerState.scanning ? 'Đang lấy danh sách file từ bài gốc...' : 'Không có ảnh/video phù hợp bộ lọc này.';
        updatePickerFooter();
        return;
      }
      if (!pkBody.contains(pkGrid)) pkBody.replaceChildren(pkGrid);

      list.forEach(item => {
        const key = item.id;
        const isSel = pickerState.selected.has(key);
        const thumbBox = el('div', { className: 'pk-thumb-box' });
        if (item.thumb) {
          const img = el('img', { className: 'pk-thumb', src: item.thumb, loading: 'lazy' });
          img.addEventListener('error', () => {
            thumbBox.replaceChildren(item.kind === 'video' ? ICONS.film() : ICONS.img());
            thumbBox.appendChild(chk);
            thumbBox.appendChild(badge);
          });
          thumbBox.appendChild(img);
        } else {
          thumbBox.appendChild(item.kind === 'video' ? ICONS.film() : ICONS.img());
        }
        const chk = el('div', { className: 'pk-chk', text: isSel ? '✓' : '' });
        const badge = el('div', { className: 'pk-badge' + (item.kind === 'video' ? ' video' : ''), text: item.kind === 'video' ? 'VIDEO' : 'ẢNH' });
        thumbBox.appendChild(chk);
        thumbBox.appendChild(badge);

        const dim = (item.width && item.height) ? (' · ' + item.width + '×' + item.height) : '';
        const metaTxt = el('span', { className: 'pk-meta-txt', text: '#' + item.index + dim });
        const btnOne = el('button', {
          className: 'pk-one',
          title: 'Tải riêng file này',
          onclick: ev => {
            ev.stopPropagation();
            playSfx('click');
            downloadPickerItems([item]);
            closePicker();
          }
        }, [ICONS.dl()]);

        const card = el('div', {
          className: 'pk-card' + (isSel ? ' selected' : ''),
          onclick: () => {
            playSfx('click');
            if (pickerState.selected.has(key)) {
              pickerState.selected.delete(key);
              card.classList.remove('selected');
              chk.textContent = '';
            } else {
              pickerState.selected.add(key);
              card.classList.add('selected');
              chk.textContent = '✓';
            }
            updatePickerFooter();
          }
        }, [thumbBox, el('div', { className: 'pk-meta' }, [metaTxt, btnOne])]);

        pkGrid.appendChild(card);
      });
      updatePickerFooter();
    }

    function openPicker(opts) {
      const o = opts || {};
      if (openDrawer) toggleDrawer(null);
      hidePill();
      pickerState.open = true;
      pickerState.scanToken++;
      pickerState.filter = 'all';
      pickerState.mode = 'dom';
      pickerState.postUrl = o.postUrl || '';
      pickerState.remoteItems = [];
      pickerState.domItems = collectDomMedia(o.scopeEl || document);
      pickerState.selected = new Set();
      if (pickerState.domItems.length > 0 && pickerState.domItems.length <= 12) {
        pickerState.domItems.forEach(it => pickerState.selected.add(it.id));
      }
      pickerState.scanning = false;
      pickerBackdrop.classList.add('open');
      renderPicker();
      if (o.autoScan && isSupportedPostUrl(pickerState.postUrl)) {
        runDeepScan(pickerState.postUrl);
      }
    }

    function grabMedia(token, opts) {
      if (token !== API_TOKEN || isHome()) return false;
      openPicker(opts);
      return true;
    }
    window.__VEL_GRAB_MEDIA = grabMedia;

    function closePicker() {
      pickerState.open = false;
      pickerState.scanning = false;
      pickerState.scanToken++;
      pickerBackdrop.classList.remove('open');
    }

    function switchBackToDom() {
      playSfx('click');
      pickerState.mode = 'dom';
      pickerState.selected = new Set();
      if (pickerState.domItems.length <= 12) {
        pickerState.domItems.forEach(it => pickerState.selected.add(it.id));
      }
      renderPicker();
    }

    function runDeepScan(postUrl) {
      const token = ++pickerState.scanToken;
      pickerState.scanning = true;
      renderPicker();
      withApi(api => {
        api.scan_post_media(postUrl).then(res => {
          if (!pickerState.open || token !== pickerState.scanToken) return;
          pickerState.scanning = false;
          if (res && res.ok && Array.isArray(res.items) && res.items.length) {
            pickerState.remoteItems = res.items.map(it => Object.assign({}, it, {
              id: 'rm_' + it.index,
              postUrl: res.post_url || postUrl
            }));
            pickerState.mode = res.source || 'gallery-dl';
            pickerState.selected = new Set();
            pickerState.remoteItems.forEach(it => pickerState.selected.add(it.id));
            renderPicker();
          } else {
            if (!pickerState.domItems.length && res && res.error) {
              showToast({ message: res.error, kind: 'warn' });
            }
            renderPicker();
          }
        }).catch(err => {
          if (!pickerState.open || token !== pickerState.scanToken) return;
          pickerState.scanning = false;
          reportError(err);
          renderPicker();
        });
      });
    }

    function selectAllVisible() {
      playSfx('click');
      activeItems().forEach(it => pickerState.selected.add(it.id));
      renderPicker();
    }

    function clearSelection() {
      playSfx('click');
      pickerState.selected.clear();
      renderPicker();
    }

    function downloadPickerItems(chosen) {
      if (!chosen || !chosen.length) return;
      if (pickerState.mode === 'gallery-dl') {
        const indices = chosen.map(it => it.index);
        withApi(api => api.download_post_range(pickerState.postUrl, indices));
      } else if (pickerState.mode === 'yt-dlp') {
        withApi(api => api.download_url(pickerState.postUrl));
      } else {
        const payload = chosen.map(it => ({
          type: it.mode === 'ytdlp' ? 'ytdlp' : 'direct',
          url: it.url,
          kind: it.kind,
          name: it.name,
          referer: location.href
        }));
        withApi(api => api.download_direct_items(payload, pickerState.postUrl));
      }
    }

    function downloadSelectedFromPicker() {
      const base = pickerState.mode === 'dom' ? pickerState.domItems : pickerState.remoteItems;
      const chosen = base.filter(it => pickerState.selected.has(it.id));
      if (!chosen.length) return;
      playSfx('click');
      downloadPickerItems(chosen);
      closePicker();
    }

    // ---- Bridge & State ----
    const pendingCalls = [];
    function withApi(fn) {
      if (window.pywebview && window.pywebview.api) {
        try {
          const res = fn(authenticatedApi());
          if (res && typeof res.then === 'function') {
            res.then(val => {
              if (val && typeof val === 'object' && val.config) syncState(val);
            }).catch(reportError);
          }
        } catch (e) {
          reportError(e);
        }
        return;
      }
      pendingCalls.push(fn);
    }
    function flushApi() {
      while (pendingCalls.length && window.pywebview && window.pywebview.api) {
        withApi(pendingCalls.shift());
      }
    }
    window.addEventListener('pywebviewready', flushApi);
    setInterval(flushApi, 200);

    function go(url) {
      playSfx('click');
      withApi(api => api.navigate(url));
    }

    function patchConfig(patch) {
      playSfx(patch.theme && patch.theme !== state.config.theme ? 'theme' : 'click');
      state.config = Object.assign({}, state.config, patch);
      applyTheme(state.config);
      applyCustomAssets(state.config);
      if (typeof homeSync === 'function') homeSync(state);
      withApi(api => api.update_config(patch));
    }

    function applyTheme(cfg) {
      const t = themeForConfig(cfg);
      const isLow = (cfg && cfg.glow) === 'low';
      host.style.setProperty('--accent', t.accent);
      host.style.setProperty('--accent2', t.accent2);
      host.style.setProperty('--glow', isLow ? t.soft : t.glow);
      host.style.setProperty('--soft', t.soft);
      host.style.setProperty('--border', t.border);

      const focus = !!(cfg && cfg.focus_mode);
      applyPageOffset(focus, t);
      topbar.classList.toggle('hidden', focus);
      btnFocus.classList.toggle('active', focus);
      drawerDownloads.classList.toggle('top-full', focus);
      drawerSettings.classList.toggle('top-full', focus);

      renderThemeCards(cfg);
      themeCards.forEach(c => c.classList.toggle('active', c.dataset.t === ((cfg && cfg.theme) || 'crimson')));
      qualityChips.forEach(c => c.classList.toggle('active', c.dataset.q === ((cfg && cfg.quality) || 'best')));
      selCookie.value = (cfg && cfg.cookie_browser) || 'none';
      selGlow.value = (cfg && cfg.glow) || 'high';
      const performanceMode = (cfg && cfg.performance_mode) || 'full';
      selPerformanceMode.value = performanceMode;
      host.classList.toggle('balanced-mode', performanceMode === 'balanced');
      host.classList.toggle('eco-mode', performanceMode === 'eco');
      selOverlayPos.value = (cfg && cfg.overlay_pos) || 'inside';
      togOverlay.classList.toggle('on', !cfg || cfg.overlay_btn !== false);
      togSfx.classList.toggle('on', !!(cfg && cfg.sfx));
      const customThemeCount = (cfg && Array.isArray(cfg.custom_themes) ? cfg.custom_themes : []).length;
      customThemeStatus.textContent = customThemeCount + '/10 theme tùy chỉnh';
      const overlayOpacity = Number.isInteger(cfg && cfg.background_overlay_opacity)
        ? Math.max(0, Math.min(100, cfg.background_overlay_opacity))
        : 42;
      backgroundOverlaySlider.value = String(overlayOpacity);
      backgroundOverlayValue.textContent = overlayOpacity + '%';
      togBackgroundNav.classList.toggle('on', !!(cfg && cfg.background_apply_nav));
      backgroundFitSelect.value = safeBackgroundFitMode(cfg && cfg.background_fit_mode);
      togBackgroundVideoLoop.classList.toggle('on', !cfg || cfg.background_video_loop !== false);
      togBackgroundVideoMuted.classList.toggle('on', !cfg || cfg.background_video_muted !== false);
      setMediaDetection(!cfg || cfg.overlay_btn !== false);
    }

    function isHome() {
      const h = location.href.toLowerCase();
      return h.startsWith('file://') && h.indexOf('/ui/home.html') !== -1;
    }

    function highlightSidebar() {
      const h = location.href.toLowerCase();
      btnHome.classList.toggle('active', isHome());
      btnTikTok.classList.toggle('active', h.indexOf('tiktok.com') !== -1);
      btnInsta.classList.toggle('active', h.indexOf('instagram.com') !== -1);
      btnX.classList.toggle('active', h.indexOf('://x.com') !== -1 || h.indexOf('twitter.com') !== -1);
      btnYt.classList.toggle('active', h.indexOf('youtube.com') !== -1);
    }

    function renderTabs() {
      tabStrip.replaceChildren();
      (state.tabs || []).forEach(tab => {
        const nodes = [el('span', { className: 'tab-title', text: tab.title || 'Tab' })];
        const isPinnedHomeTab = tab.id === 'home' && tab.pinned === true;
        if (!isPinnedHomeTab) {
          nodes.push(el('span', {
            className: 'tab-x',
            text: '×',
            onclick: e => {
              e.stopPropagation();
              playSfx('click');
              const tabNode = e.currentTarget && e.currentTarget.closest('.tab');
              if (tabNode && !tabNode.classList.contains('closing')) {
                tabNode.classList.add('closing');
                setTimeout(() => withApi(api => api.close_tab(tab.id)), 110);
              } else {
                withApi(api => api.close_tab(tab.id));
              }
            }
          }));
        }
        const tabEl = el('div', {
          className: 'tab' + (tab.id === state.active_tab_id ? ' active' : ''),
          title: tab.url || '',
          onclick: () => { playSfx('tab'); withApi(api => api.switch_tab(tab.id)); }
        }, nodes);
        tabStrip.appendChild(tabEl);
      });
      if (syncWindowDragOverlay) syncWindowDragOverlay();
    }

    function renderDownloads() {
      const q = state.queue || [];
      const activeCount = q.filter(j => j.status === 'downloading').length;
      dlBadge.textContent = String(activeCount);
      dlBadge.classList.toggle('show', activeCount > 0);

      queueList.replaceChildren();
      if (!q.length) {
        queueList.appendChild(el('div', { className: 'empty', text: 'Không có tác vụ đang chạy' }));
      } else {
        q.forEach(j => {
          const pct = j.status === 'done' ? 100 : (j.status === 'error' ? 100 : (j.progress || 0));
          const pctLabel = j.status === 'done' ? '100%' : (j.status === 'error' ? 'ERR' : (j.progress || 0) + '%');
          queueList.appendChild(el('div', { className: 'job-card ' + (j.status || '') }, [
            el('div', { className: 'job-top' }, [
              el('span', { className: 'job-name', text: j.label || '' }),
              el('span', { className: 'job-pct', text: pctLabel })
            ]),
            el('div', { className: 'bar-bg' }, [el('div', { className: 'bar-fill', style: 'width:' + pct + '%;' })]),
            el('div', { className: 'job-stage', text: (j.engine || '') + ' · ' + (j.stage || '') })
          ]));
        });
      }

      histList.replaceChildren();
      const h = state.history || [];
      if (!h.length) {
        histList.appendChild(el('div', { className: 'empty', text: 'Lịch sử tải trống' }));
      } else {
        h.forEach(item => {
          const metaText = (item.engine || '') + (item.size ? ' · ' + item.size : '') + ' · ' + (item.time || '');
          histList.appendChild(el('div', {
            className: 'hist-item',
            title: 'Bấm để mở file',
            onclick: () => { playSfx('click'); withApi(api => api.open_file(item.path)); }
          }, [
            el('div', { className: 'hist-name', text: item.name || '' }),
            el('div', { className: 'hist-meta', text: metaText })
          ]));
        });
      }
    }

    function updateNavButtons() {
      const activeTab = (state.tabs || []).find(t => t.id === state.active_tab_id);
      const hist = (activeTab && Array.isArray(activeTab.history)) ? activeTab.history : [];
      const idx = (activeTab && typeof activeTab.history_index === 'number') ? activeTab.history_index : 0;
      btnBack.disabled = idx <= 0;
      btnFwd.disabled = idx >= hist.length - 1;
    }

    function syncState(next) {
      if (!next) return;
      if (stateSynced) {
        const previousJobs = new Map((state.queue || []).map(job => [job.id, job]));
        (next.queue || []).forEach(job => {
          const previous = previousJobs.get(job.id);
          if (job.status === 'done' && (!previous || previous.status !== 'done')) {
            queueTerminalToast({ message: 'Tải xong: ' + (job.label || job.name || 'Media'), kind: 'success' });
          } else if (job.status === 'error' && (!previous || previous.status !== 'error')) {
            const error = job.stage || job.error || 'Không rõ nguyên nhân';
            const message = /^lỗi\s*:/i.test(error) ? error : 'Lỗi: ' + error;
            queueTerminalToast({ message: message, kind: 'error' });
          }
        });
      }
      state = next;
      stateSynced = true;
      applyTheme(state.config || {});
      syncCustomAssets(state.config || {});
      renderTabs();
      updateNavButtons();
      renderDownloads();
      highlightSidebar();
      if (shadow.activeElement !== omniInput) {
        omniInput.value = isHome() ? 'vel://home' : location.href;
      }
      if (typeof homeSync === 'function') homeSync(state);
    }

    function queueTerminalToast(info) {
      terminalToastQueue.push(info);
      if (terminalToastTimer !== null) return;
      const showNext = () => {
        const next = terminalToastQueue.shift();
        if (!next) {
          terminalToastTimer = null;
          return;
        }
        showToast(next);
        terminalToastTimer = setTimeout(showNext, 3900);
      };
      showNext();
    }

    window.__VEL_SYNC = function (next, token) {
      if (token !== API_TOKEN) return false;
      syncState(next);
      return true;
    };
    window.__VEL_HOME_SYNC = function (next, token) {
      if (token !== API_TOKEN) return false;
      if (typeof homeSync === 'function') homeSync(next);
      return true;
    };

    let toastTimer = null;
    window.__VEL_TOAST = function (info, token) {
      if (token !== API_TOKEN) return false;
      const msg = (info && info.message) || '';
      const kind = (info && info.kind) || 'info';
      toastEl.textContent = msg;
      toastEl.className = 'toast show ' + kind;
      if (kind === 'success') playSfx('success');
      if (kind === 'error') playSfx('error');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => toastEl.classList.remove('show'), 3800);
      return true;
    };

    function toggleDrawer(name) {
      openDrawer = openDrawer === name ? null : name;
      playSfx(openDrawer ? 'drawer_open' : 'drawer_close');
      drawerDownloads.classList.toggle('open', openDrawer === 'downloads');
      drawerSettings.classList.toggle('open', openDrawer === 'settings');
      btnDlSide.classList.toggle('active', openDrawer === 'downloads');
      btnSettings.classList.toggle('active', openDrawer === 'settings');
    }

    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') {
        if (pickerState.open) closePicker();
        else if (openDrawer) toggleDrawer(null);
      } else if (e.key === 'F11') {
        e.preventDefault();
        patchConfig({ focus_mode: !state.config.focus_mode });
      } else if (e.ctrlKey && e.key.toLowerCase() === 'l') {
        e.preventDefault();
        if (state.config.focus_mode) patchConfig({ focus_mode: false });
        omniInput.focus();
        omniInput.select();
      } else if (e.ctrlKey && e.key.toLowerCase() === 't') {
        e.preventDefault();
        withApi(api => api.new_tab('vel://home'));
      } else if (e.ctrlKey && e.key.toLowerCase() === 'j') {
        e.preventDefault();
        toggleDrawer('downloads');
      } else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'm') {
        e.preventDefault();
        if (!isHome()) {
          const postUrl = isSupportedPostUrl(location.href) ? extractCanonicalPost(location.href).url : '';
          grabMedia(API_TOKEN, { scopeEl: document.body, postUrl: postUrl });
        }
      } else if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === 'd') {
        e.preventDefault();
        if (isHome()) return;
        withApi(api => api.download_url(location.href));
      }
    });

    document.addEventListener('mousedown', e => {
      if (!openDrawer) return;
      if (e.composedPath && e.composedPath().indexOf(host) !== -1) return;
      toggleDrawer(null);
    });

    document.querySelectorAll('video, img').forEach(node => trackedMediaNodes.add(node));

    function trackMediaSubtree(node, added) {
      if (node.nodeType !== 1) return false;
      let changed = false;
      const update = media => {
        if (added) {
          if (!trackedMediaNodes.has(media)) {
            trackedMediaNodes.add(media);
            changed = true;
          }
        } else if (trackedMediaNodes.delete(media)) {
          changed = true;
        }
      };
      if (node.matches('video, img')) update(node);
      node.querySelectorAll('video, img').forEach(update);
      return changed;
    }

    function updateMediaCount() {
      const text = !isHome() && trackedMediaNodes.size ? '·' + trackedMediaNodes.size : '';
      if (pickCountEl.textContent !== text) pickCountEl.textContent = text;
    }

    const mediaObserver = new MutationObserver(records => {
      let changed = false;
      records.forEach(record => {
        record.addedNodes.forEach(node => { changed = trackMediaSubtree(node, true) || changed; });
        record.removedNodes.forEach(node => { changed = trackMediaSubtree(node, false) || changed; });
      });
      if (changed) updateMediaCount();
    });
    mediaObserver.observe(document.body || document.documentElement, { childList: true, subtree: true });
    updateMediaCount();

    let lastUrl = '';
    setInterval(() => {
      const cur = location.href;
      if (cur !== lastUrl) {
        lastUrl = cur;
        hidePill();
        highlightSidebar();
        if (shadow.activeElement !== omniInput) {
          omniInput.value = isHome() ? 'vel://home' : cur;
        }
        withApi(api => api.sync_tab_url(cur, document.title));
        updateMediaCount();
      }
    }, 1000);

    applyTheme(state.config);
    highlightSidebar();
    withApi(api => api.get_state().then(syncState));
    window.__VEL_OPEN_DRAWER = function (kind) { toggleDrawer(kind); };
  } catch (err) {
    reportError(err);
  }
})();