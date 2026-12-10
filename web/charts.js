// Hand-written SVG charts. Every chart is drawn at its real pixel size and redrawn on resize.
const NS = 'http://www.w3.org/2000/svg';
const DAY = 864e5;
const formats = new Map();

export function fmtNum(value, decimals = 1) {
  if (!formats.has(decimals)) {
    formats.set(decimals, new Intl.NumberFormat('de-DE', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }));
  }
  return formats.get(decimals).format(value).replace('-', '−');
}

export function fmtPeriod(p) {
  let m;
  if (/^\d{4}$/.test(p)) return p;
  if ((m = p.match(/^(\d{4})-Q(\d)$/))) return `Q${m[2]}/${m[1]}`;
  if ((m = p.match(/^(\d{4})-(\d{2})$/))) return `${m[2]}/${m[1]}`;
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):00$/))) return `${m[3]}.${m[2]}. ${m[4]}:00`;
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})$/))) return `${m[3]}.${m[2]}.${m[1]}`;
  return p;
}

export function toTime(p) {
  let m;
  if ((m = p.match(/^(\d{4})$/))) return Date.UTC(+m[1], 0, 1);
  if ((m = p.match(/^(\d{4})-Q(\d)$/))) return Date.UTC(+m[1], (+m[2] - 1) * 3, 1);
  if ((m = p.match(/^(\d{4})-(\d{2})$/))) return Date.UTC(+m[1], +m[2] - 1, 1);
  if ((m = p.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):00)?$/))) return Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] ?? 0));
  return NaN;
}

function niceTicks(lo, hi, count) {
  const span = hi - lo || 1;
  const mag = 10 ** Math.floor(Math.log10(span / count));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => span / s <= count) ?? 10 * mag;
  const ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) ticks.push(Number(v.toFixed(10)));
  return { ticks, decimals: step >= 1 ? 0 : step >= 0.1 ? 1 : 2 };
}

function timeTicks(t0, t1, max) {
  const out = [];
  const pad = (n) => String(n).padStart(2, '0');
  if (t1 - t0 <= 20 * DAY) {
    const step = Math.max(1, Math.ceil((t1 - t0) / DAY / max)) * DAY;
    for (let t = Math.ceil(t0 / DAY) * DAY; t <= t1; t += step) {
      const d = new Date(t);
      out.push([t, `${pad(d.getUTCDate())}.${pad(d.getUTCMonth() + 1)}.`]);
    }
    return out;
  }
  const y0 = new Date(t0).getUTCFullYear();
  const y1 = new Date(t1).getUTCFullYear();
  if (y1 - y0 < 2) {
    for (let y = y0; y <= y1; y++) {
      for (const mo of [0, 6]) {
        const t = Date.UTC(y, mo, 1);
        if (t >= t0 && t <= t1) out.push([t, `${pad(mo + 1)}/${y}`]);
      }
    }
    return out;
  }
  const step = [1, 2, 5, 10, 20, 25].find((s) => (y1 - y0) / s <= max) ?? 50;
  for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
    const t = Date.UTC(y, 0, 1);
    if (t >= t0) out.push([t, String(y)]);
  }
  return out;
}

function frame(fig, label) {
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.hidden = true;
  fig.append(svg, tip);
  return { svg, tip };
}

function showTip(tip, svg, cross, x, W, heading, lines) {
  cross.setAttribute('x1', x);
  cross.setAttribute('x2', x);
  cross.setAttribute('visibility', 'visible');
  const strong = document.createElement('strong');
  strong.textContent = heading;
  tip.replaceChildren(strong, ...lines.map((text) => Object.assign(document.createElement('span'), { textContent: text })));
  tip.hidden = false;
  tip.style.left = `${Math.max(0, Math.min(x + 12, W - tip.offsetWidth - 4))}px`;
}

function hideTip(tip, cross) {
  tip.hidden = true;
  cross?.setAttribute('visibility', 'hidden');
}

export function lineChart(fig, series, { decimals = 1, suffix = '' } = {}) {
  const lines = series.filter((s) => s.points.length)
    .map((s) => ({ ...s, pts: s.points.map(([p, v]) => [toTime(p), v, p]) }));
  const actual = lines.filter((s) => s.kind === 'actual');
  const multi = actual.length > 1;
  const all = lines.flatMap((s) => s.pts);
  const t0 = Math.min(...all.map((p) => p[0]));
  const t1 = Math.max(...all.map((p) => p[0]));
  const vmin = Math.min(...all.map((p) => p[1]));
  const vmax = Math.max(...all.map((p) => p[1]));
  const pad = (vmax - vmin) * 0.08 || Math.abs(vmax) * 0.1 || 1;
  const lo = vmin - pad;
  const hi = vmax + pad;
  const main = (actual[0] ?? lines[0]).pts;
  const { svg, tip } = frame(fig, `Verlauf von ${fmtPeriod(main[0][2])} bis ${fmtPeriod(main.at(-1)[2])}, zuletzt ${fmtNum(main.at(-1)[1], decimals)}${suffix}`);
  let geo = null;

  const endText = lines.map((ln) => fmtNum(ln.pts.at(-1)[1], decimals));

  const draw = () => {
    const W = fig.clientWidth;
    const H = fig.clientHeight;
    if (!W || !H) return;
    const narrow = W < 520;
    const { ticks, decimals: td } = niceTicks(lo, hi, narrow ? 3 : 4);
    const tickText = ticks.map((v) => fmtNum(v, td));
    // Margins sized to the longest label (mono font: ~6.8 px per char at 11 px, ~7.4 at 12 px).
    const m = {
      l: 10 + 6.8 * Math.max(...tickText.map((t) => t.length)),
      r: 14 + 7.4 * Math.max(...endText.map((t) => t.length)),
      t: 12,
      b: 24,
    };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    let s = '';
    ticks.forEach((v, i) => {
      const y = Y(v).toFixed(1);
      s += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}"/><text class="yl" x="${m.l - 6}" y="${(+y + 4).toFixed(1)}">${tickText[i]}</text>`;
    });
    for (const [t, label] of timeTicks(t0, t1, narrow ? 3 : 6)) {
      s += `<text class="xl" x="${X(t).toFixed(1)}" y="${H - 6}">${label}</text>`;
    }
    for (const ln of lines) {
      const cls = ln.kind === 'projection' ? 'pj' : multi ? `c${actual.indexOf(ln) + 1}` : 'l0';
      s += `<path class="${cls}" d="M${ln.pts.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('L')}"/>`;
    }
    const ends = lines.map((ln, i) => ({ x: X(ln.pts.at(-1)[0]), y: Y(ln.pts.at(-1)[1]), text: endText[i] }))
      .sort((a, b) => a.y - b.y);
    let prev = -Infinity;
    for (const e of ends) {
      const ly = Math.max(e.y, prev + 14);
      prev = ly;
      s += `<circle class="dot" cx="${e.x.toFixed(1)}" cy="${e.y.toFixed(1)}" r="4"/><text class="el" x="${(e.x + 8).toFixed(1)}" y="${(ly + 4).toFixed(1)}">${e.text}</text>`;
    }
    s += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" visibility="hidden"/>`;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = s;
    geo = { X, W, cross: svg.querySelector('.cross') };
  };

  const move = (ev) => {
    if (!geo) return;
    const x = ev.clientX - svg.getBoundingClientRect().left;
    let best = null;
    for (const ln of lines) {
      for (const p of ln.pts) {
        const d = Math.abs(geo.X(p[0]) - x);
        if (!best || d < best.d) best = { d, t: p[0], period: p[2] };
      }
    }
    const rows = lines.map((ln) => [ln, ln.pts.find((p) => p[0] === best.t)]).filter(([, p]) => p)
      .map(([ln, p]) => `${lines.length > 1 ? `${ln.name}: ` : ''}${fmtNum(p[1], decimals)}${suffix}`);
    showTip(tip, svg, geo.cross, geo.X(best.t), geo.W, fmtPeriod(best.period), rows);
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => hideTip(tip, geo?.cross));
  new ResizeObserver(draw).observe(fig);
  draw();
}

export function stackChart(fig, stacks, { decimals = 1, suffix = '' } = {}) {
  const times = stacks[0].points.map(([p]) => [toTime(p), p]);
  const layers = [];
  let base = times.map(() => 0);
  for (const s of stacks) {
    const top = s.points.map(([, v], i) => base[i] + v);
    layers.push({ name: s.name, base, top, vals: s.points.map(([, v]) => v) });
    base = top;
  }
  const t0 = times[0][0];
  const t1 = times.at(-1)[0];
  const hi = Math.max(...base) * 1.05 || 1;
  const { svg, tip } = frame(fig, `Stromerzeugung nach Quelle von ${fmtPeriod(times[0][1])} bis ${fmtPeriod(times.at(-1)[1])}`);
  let geo = null;

  const draw = () => {
    const W = fig.clientWidth;
    const H = fig.clientHeight;
    if (!W || !H) return;
    const narrow = W < 520;
    const m = { l: 40, r: 16, t: 12, b: 24 };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - v / hi) * (H - m.t - m.b);
    const { ticks, decimals: td } = niceTicks(0, hi, narrow ? 3 : 4);
    let s = '';
    for (const v of ticks) {
      const y = Y(v).toFixed(1);
      s += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}"/><text class="yl" x="${m.l - 6}" y="${(+y + 4).toFixed(1)}">${fmtNum(v, td)}</text>`;
    }
    for (const [t, label] of timeTicks(t0, t1, narrow ? 4 : 7)) {
      s += `<text class="xl" x="${X(t).toFixed(1)}" y="${H - 6}">${label}</text>`;
    }
    layers.forEach((layer, k) => {
      const upper = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.top[i]).toFixed(1)}`);
      const lower = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.base[i]).toFixed(1)}`).reverse();
      s += `<path class="a${k + 1}" d="M${upper.join('L')}L${lower.join('L')}Z"/><path class="ae" d="M${upper.join('L')}"/>`;
    });
    s += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" visibility="hidden"/>`;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = s;
    geo = { X, W, cross: svg.querySelector('.cross') };
  };

  const move = (ev) => {
    if (!geo) return;
    const x = ev.clientX - svg.getBoundingClientRect().left;
    let i = 0;
    times.forEach(([t], k) => { if (Math.abs(geo.X(t) - x) < Math.abs(geo.X(times[i][0]) - x)) i = k; });
    const total = layers.reduce((sum, l) => sum + l.vals[i], 0);
    const fossil = layers.find((l) => l.name === 'Fossil');
    const rows = layers.map((l) => `${l.name}: ${fmtNum(l.vals[i], decimals)}${suffix}`);
    if (fossil && total) rows.push(`Fossiler Anteil: ${fmtNum((100 * fossil.vals[i]) / total, 1)} %`);
    showTip(tip, svg, geo.cross, geo.X(times[i][0]), geo.W, fmtPeriod(times[i][1]), rows);
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => hideTip(tip, geo?.cross));
  new ResizeObserver(draw).observe(fig);
  draw();
}

export function sparkline(points) {
  const W = 160;
  const H = 36;
  const ts = points.map(([p]) => toTime(p));
  const vs = points.map(([, v]) => v);
  const lo = Math.min(...vs);
  const hi = Math.max(...vs);
  const X = (t) => 3 + ((t - ts[0]) / (ts.at(-1) - ts[0] || 1)) * (W - 9);
  const Y = (v) => 3 + (1 - (v - lo) / (hi - lo || 1)) * (H - 6);
  const d = ts.map((t, i) => `${X(t).toFixed(1)},${Y(vs[i]).toFixed(1)}`).join('L');
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="M${d}"/><circle cx="${X(ts.at(-1)).toFixed(1)}" cy="${Y(vs.at(-1)).toFixed(1)}" r="3"/></svg>`;
}
