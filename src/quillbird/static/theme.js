// QuillBird theme: accent color and light/dark mode. Loaded in <head> so the page
// paints in the right colors straight away. Preferences live in localStorage
// (they are cosmetic and never contain patient data).
"use strict";
window.QBTheme = (() => {
  const DEFAULT = "#1f5fd6";
  const root = document.documentElement;
  const HEX = /^#[0-9a-f]{6}$/i;

  const hexToRgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const rgbToHex = (r, g, b) =>
    "#" + [r, g, b].map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("");

  function rgbToHsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min, l = (max + min) / 2;
    let h = 0;
    if (d) {
      if (max === r) h = ((g - b) / d) % 6;
      else if (max === g) h = (b - r) / d + 2;
      else h = (r - g) / d + 4;
      h = (h * 60 + 360) % 360;
    }
    const s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    return [h, s * 100, l * 100];
  }

  function hslToRgb(h, s, l) {
    s /= 100; l /= 100;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => {
      const k = (n + h / 30) % 12;
      return 255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)));
    };
    return [f(0), f(8), f(4)];
  }

  const lum = (rgb) => {
    const [r, g, b] = rgb.map((c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

  // From any picked color, derive a readable accent for each mode:
  // light mode needs white text on it, dark mode needs it to stand out on black.
  function derive(hex) {
    const [h, s, l0] = rgbToHsl(...hexToRgb(hex));
    const WHITE = [255, 255, 255], BLACK = [10, 10, 10];
    let l = l0;
    while (l > 4 && contrast(hslToRgb(h, s, l), WHITE) < 4.6) l -= 1;
    let d = Math.max(l, Math.min(l0, 60));
    while (d < 96 && contrast(hslToRgb(h, s, d), BLACK) < 5.2) d += 1;
    return { light: rgbToHex(...hslToRgb(h, s, l)), dark: rgbToHex(...hslToRgb(h, s, d)) };
  }

  function read(key, fallback, valid) {
    try { const v = localStorage.getItem(key); return v && valid(v) ? v : fallback; } catch { return fallback; }
  }
  function write(key, value) { try { localStorage.setItem(key, value); } catch { /* private mode */ } }

  let color = read("quillbird-color", DEFAULT, (v) => HEX.test(v));
  let mode = read("quillbird-mode", "system", (v) => ["system", "light", "dark"].includes(v));

  function apply() {
    const c = derive(color);
    root.style.setProperty("--brand-l", c.light);
    root.style.setProperty("--brand-d", c.dark);
    if (mode === "system") delete root.dataset.theme;
    else root.dataset.theme = mode;
    document.dispatchEvent(new CustomEvent("qb-theme"));
  }

  apply();
  return {
    DEFAULT, hexToRgb, rgbToHex, rgbToHsl, hslToRgb, derive,
    get color() { return color; },
    get mode() { return mode; },
    setColor(hex) { if (HEX.test(hex)) { color = hex.toLowerCase(); write("quillbird-color", color); apply(); } },
    setMode(m) { mode = m; write("quillbird-mode", m); apply(); },
  };
})();
