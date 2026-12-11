// Hand-written SVG charts. Every chart is drawn at its real pixel size and redrawn on resize.
const NS = 'http://www.w3.org/2000/svg';
const DAY = 864e5;
const formats = new Map();

export function fmtNum(value, decimals = 1) {
  if (!formats.has(decimals)) {
    formats.set(decimals, new Intl.NumberFormat('de-DE', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }));
  }
  const text = formats.get(decimals).format(value);
  // A value that rounds to zero must not keep its sign ("-0,0").
  return /[1-9]/.test(text) ? text.replace('-', '−') : text.replace(/^[-−]/, '');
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
  const at = (step) => {
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Number(v.toFixed(10)));
    return out;
  };
  // The finest nice step that gives at most count + 1 labels. Judging by span / step alone can
  // leave two labels when the grid does not line up with the range (e.g. 4 and 6 for 2.7 to 7.6).
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => at(s).length <= count + 1) ?? 10 * mag;
  // Label every tick with as many decimals as the step has, so 2.5 never reads as "3".
  const decimals = step.toFixed(10).split('.')[1].replace(/0+$/, '').length;
  return { ticks: at(step), decimals };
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
  if (t1 - t0 <= 366 * DAY) {
    const first = new Date(t0);
    const starts = [];
    for (let k = first.getUTCMonth(); ; k++) {
      const t = Date.UTC(first.getUTCFullYear(), k, 1);
      if (t > t1) break;
      if (t >= t0) starts.push(t);
    }
    // Thin to every 2nd, 3rd ... month on calendar boundaries until the labels fit.
    for (const every of [1, 2, 3, 4, 6, 12]) {
      const picked = starts.filter((t) => new Date(t).getUTCMonth() % every === 0);
      if (picked.length <= max || every === 12) {
        return picked.map((t) => [t, `${pad(new Date(t).getUTCMonth() + 1)}/${new Date(t).getUTCFullYear()}`]);
      }
    }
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

// Shared by both chart types: svg + tooltip, redraw on resize, hover. `draw(W, H)` returns
// { markup, top, bottom, nearest } for the current size; `nearest(px)` describes the hovered
// point as { x, ys, heading, lines } (pixel x, pixel y of each value shown, tooltip text).
function mount(fig, label, draw) {
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.hidden = true;
  fig.append(svg, tip);
  let geo = null;

  const render = () => {
    const W = fig.clientWidth;
    const H = fig.clientHeight;
    if (!W || !H) return;
    const { markup, top, bottom, nearest } = draw(W, H);
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = `${markup}<line class="cross" x1="0" x2="0" y1="${top}" y2="${bottom}" visibility="hidden"/>`;
    geo = { W, bottom, nearest, cross: svg.querySelector('.cross') };
  };

  const move = (ev) => {
    if (geo) showTip(tip, geo, geo.nearest(ev.clientX - svg.getBoundingClientRect().left));
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => hideTip(tip, geo?.cross));
  const observer = new ResizeObserver(render);
  observer.observe(fig);
  try {
    render();
  } catch (err) {
    observer.disconnect();
    throw err;
  }
}

function showTip(tip, { W, bottom, cross }, { x, ys, heading, lines }) {
  cross.setAttribute('x1', x);
  cross.setAttribute('x2', x);
  cross.setAttribute('visibility', 'visible');
  const strong = document.createElement('strong');
  strong.textContent = heading;
  tip.replaceChildren(strong, ...lines.map((text) => Object.assign(document.createElement('span'), { textContent: text })));
  tip.hidden = false;
  // Beside the crosshair: right of it if that fits, otherwise left of it.
  const w = tip.offsetWidth;
  const left = Math.max(0, Math.min(x + 12 + w + 4 <= W ? x + 12 : x - 12 - w, W - w - 4));
  tip.style.left = `${left}px`;
  // A wide tooltip on a narrow chart can still sit over the crosshair. Then it must keep 8 px
  // clear of every hovered value: first try the top of the plot, then the bottom, then just
  // below each value (that can be over the x labels, but never over the data).
  const h = tip.offsetHeight;
  const overCrosshair = left - 6 <= x && x <= left + w + 6;
  const clear = (top) => ys.every((y) => y <= top - 8 || y >= top + h + 8);
  const spots = [4, Math.max(4, bottom - h - 4), ...[...ys].sort((a, b) => a - b).map((y) => y + 12)];
  tip.style.top = `${overCrosshair ? spots.find(clear) : 4}px`;
}

function hideTip(tip, cross) {
  tip.hidden = true;
  cross?.setAttribute('visibility', 'hidden');
}

// Left margin sized to the longest y label (mono font: about 6.8 px per character at 11 px).
const labelMargin = (texts) => 10 + 6.8 * Math.max(...texts.map((t) => t.length));

function axes({ ticks, tickText, Y, X, xTicks, m, W, H }) {
  let s = '';
  ticks.forEach((v, i) => {
    const y = Y(v).toFixed(1);
    s += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}"/><text class="yl" x="${m.l - 6}" y="${(+y + 4).toFixed(1)}">${tickText[i]}</text>`;
  });
  for (const [t, label] of xTicks) s += `<text class="xl" x="${X(t).toFixed(1)}" y="${H - 6}">${label}</text>`;
  return s;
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
  const endText = lines.map((ln) => fmtNum(ln.pts.at(-1)[1], decimals));
  const label = `Verlauf von ${fmtPeriod(main[0][2])} bis ${fmtPeriod(main.at(-1)[2])}, zuletzt ${fmtNum(main.at(-1)[1], decimals)}${suffix}`;

  mount(fig, label, (W, H) => {
    const narrow = W < 520;
    const { ticks, decimals: td } = niceTicks(lo, hi, narrow ? 4 : 5);
    const tickText = ticks.map((v) => fmtNum(v, td));
    // Right margin sized to the longest end label (about 7.4 px per character at 12 px).
    const m = { l: labelMargin(tickText), r: 14 + 7.4 * Math.max(...endText.map((t) => t.length)), t: 12, b: 24 };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b);
    let s = axes({ ticks, tickText, Y, X, xTicks: timeTicks(t0, t1, narrow ? 3 : 6), m, W, H });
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
    const nearest = (px) => {
      let best = null;
      for (const ln of lines) {
        for (const p of ln.pts) {
          const d = Math.abs(X(p[0]) - px);
          if (!best || d < best.d) best = { d, t: p[0], period: p[2] };
        }
      }
      const hits = lines.map((ln) => [ln, ln.pts.find((p) => p[0] === best.t)]).filter(([, p]) => p);
      return {
        x: X(best.t),
        ys: hits.map(([, p]) => Y(p[1])),
        heading: fmtPeriod(best.period),
        lines: hits.map(([ln, p]) => `${lines.length > 1 ? `${ln.name}: ` : ''}${fmtNum(p[1], decimals)}${suffix}`),
      };
    };
    return { markup: s, top: m.t, bottom: H - m.b, nearest };
  });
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
  const label = `Stromerzeugung nach Quelle von ${fmtPeriod(times[0][1])} bis ${fmtPeriod(times.at(-1)[1])}`;

  mount(fig, label, (W, H) => {
    const narrow = W < 520;
    const { ticks, decimals: td } = niceTicks(0, hi, narrow ? 4 : 5);
    const tickText = ticks.map((v) => fmtNum(v, td));
    const m = { l: labelMargin(tickText), r: 16, t: 12, b: 24 };
    const X = (t) => m.l + ((t - t0) / (t1 - t0 || 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - v / hi) * (H - m.t - m.b);
    let s = axes({ ticks, tickText, Y, X, xTicks: timeTicks(t0, t1, narrow ? 4 : 7), m, W, H });
    layers.forEach((layer, k) => {
      const upper = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.top[i]).toFixed(1)}`);
      const lower = times.map(([t], i) => `${X(t).toFixed(1)},${Y(layer.base[i]).toFixed(1)}`).reverse();
      s += `<path class="a${k + 1}" d="M${upper.join('L')}L${lower.join('L')}Z"/><path class="ae" d="M${upper.join('L')}"/>`;
    });
    const nearest = (px) => {
      let i = 0;
      times.forEach(([t], k) => { if (Math.abs(X(t) - px) < Math.abs(X(times[i][0]) - px)) i = k; });
      const total = layers.reduce((sum, l) => sum + l.vals[i], 0);
      const fossil = layers.find((l) => l.name === 'Fossil');
      const rows = layers.map((l) => `${l.name}: ${fmtNum(l.vals[i], decimals)}${suffix}`);
      if (fossil && total) rows.push(`Fossiler Anteil: ${fmtNum((100 * fossil.vals[i]) / total, 1)} %`);
      return { x: X(times[i][0]), ys: [Y(layers.at(-1).top[i])], heading: fmtPeriod(times[i][1]), lines: rows };
    };
    return { markup: s, top: m.t, bottom: H - m.b, nearest };
  });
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
