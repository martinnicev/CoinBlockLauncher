/* CoinBlock Launcher placeholder cover art generator.
 *
 * Draws an original, abstract cover for every game from its id, era and
 * title: seeded gradients plus an era motif (pixel blocks, low-poly shards,
 * dual screens, orbit rings, hex grid). No official artwork, logos or
 * characters are used - drop your own cover.png into user_files/<game_id>/
 * to override it.
 */
(function () {
  "use strict";

  const PALETTES = {
    "2d_classics": [["#ff5a4e", "#ffb347"], ["#3a7bfd", "#7ee0ff"], ["#2fbf71", "#c7f464"]],
    "n64_gc":      [["#5b3cc4", "#ff6ad5"], ["#1e8a7a", "#9df3c4"], ["#e94e3c", "#ffd166"]],
    "ds_3ds":      [["#0f9bd7", "#a3f7ff"], ["#d7263d", "#f49d6e"], ["#6c5ce7", "#a29bfe"]],
    "wii_wiiu":    [["#1f2a6b", "#59c3ff"], ["#11998e", "#38ef7d"], ["#4b1d7a", "#e0aaff"]],
    "switch":      [["#e60012", "#ff7a59"], ["#00a3e0", "#6effe8"], ["#ff4d6d", "#ffd6a5"]],
  };

  function hashStr(s) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }
  function rng(seed) {
    let t = seed >>> 0;
    return function () {
      t += 0x6d2b79f5;
      let r = Math.imul(t ^ (t >>> 15), 1 | t);
      r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }

  function wrap(ctx, text, maxWidth) {
    const words = text.split(/\s+/);
    const lines = [];
    let line = "";
    for (const w of words) {
      const test = line ? line + " " + w : w;
      if (ctx.measureText(test).width > maxWidth && line) { lines.push(line); line = w; }
      else line = test;
    }
    if (line) lines.push(line);
    return lines;
  }

  function motif(ctx, era, W, H, r, accent) {
    ctx.save();
    if (era === "2d_classics") {
      const s = Math.round(W / 14);
      for (let i = 0; i < 46; i++) {
        const x = Math.floor(r() * 14) * s, y = Math.floor(r() * 9) * s + H * 0.35;
        ctx.globalAlpha = 0.08 + r() * 0.22;
        ctx.fillStyle = r() > 0.5 ? "#ffffff" : accent;
        ctx.fillRect(x, y, s - 3, s - 3);
      }
      ctx.globalAlpha = 0.25; ctx.fillStyle = "#000";
      ctx.fillRect(0, H - s * 1.2, W, s * 1.2);
    } else if (era === "n64_gc") {
      for (let i = 0; i < 14; i++) {
        ctx.globalAlpha = 0.07 + r() * 0.18;
        ctx.fillStyle = r() > 0.5 ? "#ffffff" : accent;
        ctx.beginPath();
        const cx = r() * W, cy = H * 0.3 + r() * H * 0.7, sz = 40 + r() * 140;
        ctx.moveTo(cx, cy - sz); ctx.lineTo(cx + sz * 0.9, cy + sz * 0.6); ctx.lineTo(cx - sz * 0.8, cy + sz * 0.5);
        ctx.closePath(); ctx.fill();
      }
    } else if (era === "ds_3ds") {
      ctx.globalAlpha = 0.18; ctx.strokeStyle = "#fff"; ctx.lineWidth = 6;
      const w = W * 0.62, h = H * 0.2, x = (W - w) / 2;
      ctx.strokeRect(x, H * 0.4, w, h);
      ctx.strokeRect(x, H * 0.4 + h + 18, w, h);
      for (let i = 0; i < 30; i++) {
        ctx.globalAlpha = 0.1 + r() * 0.3; ctx.fillStyle = "#fff";
        ctx.beginPath(); ctx.arc(r() * W, r() * H, 1 + r() * 3, 0, Math.PI * 2); ctx.fill();
      }
    } else if (era === "wii_wiiu") {
      const cx = W * (0.3 + r() * 0.4), cy = H * 0.62;
      for (let i = 0; i < 6; i++) {
        ctx.globalAlpha = 0.08 + i * 0.03; ctx.strokeStyle = i % 2 ? accent : "#fff"; ctx.lineWidth = 3 + i;
        ctx.beginPath(); ctx.ellipse(cx, cy, 60 + i * 34, 22 + i * 13, -0.35, 0, Math.PI * 2); ctx.stroke();
      }
      for (let i = 0; i < 40; i++) {
        ctx.globalAlpha = 0.15 + r() * 0.5; ctx.fillStyle = "#fff";
        const x = r() * W, y = r() * H, s = 0.8 + r() * 2.2;
        ctx.fillRect(x, y, s, s);
      }
    } else {
      const s = 38;
      ctx.lineWidth = 2;
      for (let y = H * 0.32; y < H + s; y += s * 0.86) {
        for (let x = (Math.round(y / s) % 2) * s / 2; x < W + s; x += s) {
          ctx.globalAlpha = 0.05 + r() * 0.16; ctx.strokeStyle = r() > 0.8 ? accent : "#fff";
          ctx.beginPath();
          for (let k = 0; k < 6; k++) {
            const a = Math.PI / 3 * k + Math.PI / 6;
            const px = x + Math.cos(a) * s * 0.48, py = y + Math.sin(a) * s * 0.48;
            k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
          }
          ctx.closePath(); ctx.stroke();
        }
      }
    }
    ctx.restore();
  }

  const cache = new Map();

  function generate(game, opts) {
    const W = (opts && opts.width) || 480, H = (opts && opts.height) || 640;
    const key = game.id + ":" + W + "x" + H;
    if (cache.has(key)) return cache.get(key);

    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");
    const r = rng(hashStr(game.id));
    const pals = PALETTES[game.era_group] || PALETTES["2d_classics"];
    const [a, b] = pals[Math.floor(r() * pals.length)];

    const g = ctx.createLinearGradient(0, 0, W * 0.4, H);
    g.addColorStop(0, a); g.addColorStop(1, "#0b0f1e");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    const glow = ctx.createRadialGradient(W * 0.8, H * 0.15, 10, W * 0.8, H * 0.15, W * 0.9);
    glow.addColorStop(0, b + "cc"); glow.addColorStop(1, "transparent");
    ctx.fillStyle = glow; ctx.fillRect(0, 0, W, H);

    motif(ctx, game.era_group, W, H, r, b);

    // glossy top sheen
    const sheen = ctx.createLinearGradient(0, 0, 0, H * 0.45);
    sheen.addColorStop(0, "rgba(255,255,255,0.22)"); sheen.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = sheen; ctx.fillRect(0, 0, W, H * 0.45);

    // platform pill
    ctx.font = `700 ${Math.round(W * 0.042)}px "Segoe UI", system-ui, sans-serif`;
    const label = (game.platform || "").toUpperCase();
    const pw = ctx.measureText(label).width + 28;
    ctx.fillStyle = "rgba(0,0,0,0.38)";
    roundRect(ctx, 24, 24, pw, W * 0.075, W * 0.04); ctx.fill();
    ctx.fillStyle = "#fff"; ctx.textBaseline = "middle";
    ctx.fillText(label, 38, 24 + W * 0.0375);

    // title
    ctx.textBaseline = "alphabetic";
    let size = Math.round(W * 0.115);
    ctx.font = `800 ${size}px "Segoe UI", system-ui, sans-serif`;
    let lines = wrap(ctx, game.title, W - 56);
    while (lines.length > 4 && size > 20) {
      size -= 4; ctx.font = `800 ${size}px "Segoe UI", system-ui, sans-serif`;
      lines = wrap(ctx, game.title, W - 56);
    }
    let y = H * 0.27 + size;
    ctx.shadowColor = "rgba(0,0,0,0.45)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 4;
    for (const line of lines) { ctx.fillStyle = "#fff"; ctx.fillText(line, 28, y); y += size * 1.05; }
    ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;

    ctx.font = `600 ${Math.round(W * 0.05)}px "Segoe UI", system-ui, sans-serif`;
    ctx.fillStyle = "rgba(255,255,255,0.8)";
    ctx.fillText(String(game.release_year || ""), 28, H - 30);

    const url = c.toDataURL("image/png");
    cache.set(key, url);
    return url;
  }

  function roundRect(ctx, x, y, w, h, rad) {
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  window.CoinBlockCover = { generate };
})();
