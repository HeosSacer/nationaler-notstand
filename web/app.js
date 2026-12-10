import { fmtNum, fmtPeriod, lineChart, sparkline, stackChart } from './charts.js';

const GROUPS = ['Energie', 'Wirtschaft', 'Arbeit', 'Demografie & Rente', 'Migration', 'Sicherheit'];
const WORDS = { worse: 'schlechter', better: 'besser', same: 'unverändert' };
const ARROW = {
  up: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3M4 7l4-4 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  down: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M4 9l4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const safeUrl = (u) => (typeof u === 'string' && /^https?:\/\//i.test(u) ? u : null);
const extLink = (url, html) => `<a href="${esc(url)}" rel="noopener" referrerpolicy="no-referrer">${html}</a>`;
const slug = (s) => s.toLowerCase().replace(/[^a-z]+/g, '-');
const val = (pair, t) => (pair ? `${fmtNum(pair[1], t.decimals ?? 1)}${t.suffix ?? ''}` : '–');
// The power-mix chart is in GW whatever the topic's headline unit is.
const STACK = { decimals: 1, suffix: ' GW' };
const stamp = (iso) => new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

async function getJSON(path) {
  const res = await fetch(path, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

function trend(t) {
  if (!t.direction) return '<span class="dir same">kein Vergleich</span>';
  const dir = Object.hasOwn(WORDS, t.direction) ? t.direction : 'same';
  const arrow = t.latest?.[1] > t.previous?.[1] ? ARROW.up : t.latest?.[1] < t.previous?.[1] ? ARROW.down : '';
  return `<span class="dir ${dir}">${dir === 'same' ? '' : arrow}${WORDS[dir]}</span>`;
}

function renderHero(index) {
  const L = index.level;
  document.getElementById('stand').textContent = `Stand ${stamp(index.generated_at)}`;
  document.getElementById('level').textContent = L.level;
  const extra = [L.better ? `${L.better} besser` : '', L.same ? `${L.same} unverändert` : ''].filter(Boolean).join(', ');
  document.getElementById('level-text').textContent =
    `${L.name}: ${L.worse} von ${L.total} Themen sind schlechter als vor einem Jahr${extra ? `, ${extra}` : ''}.`;
  document.querySelectorAll('#scale li').forEach((li, i) => {
    li.classList.toggle('on', i + 1 === L.level);
    li.classList.toggle('past', i + 1 < L.level);
    if (i + 1 === L.level) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  });
  document.title = `Notstandsstufe ${L.level}/5 – Lagebild Deutschland`;
  document.getElementById('health').textContent = `${index.healthy} von ${index.topics.length} Quellen aktuell.`;
}

function renderList(index) {
  const rows = [];
  for (const g of GROUPS) {
    const topics = index.topics.filter((t) => t.group === g);
    if (!topics.length) continue;
    rows.push(`<tr class="grp"><td colspan="5">${esc(g)}</td></tr>`);
    for (const t of topics) {
      // A 30-day mean says so; every other value names its single period.
      const period = (pair) => (t.window_days ? `Ø ${t.window_days} Tage bis ${fmtPeriod(pair[0])}` : fmtPeriod(pair[0]));
      const cell = (pair) => (pair ? `${esc(val(pair, t))}<span class="sub">${esc(period(pair))}</span>` : '–');
      // The year-ago column is hidden on phones, so the current value repeats it as a small line.
      const ago = t.previous
        ? `<span class="sub ago">Vor 1 Jahr: ${esc(val(t.previous, t))}${t.window_days ? ` (${esc(period(t.previous))})` : ''}</span>`
        : '';
      rows.push(`<tr>
        <td><a href="#t-${esc(t.id)}">${esc(t.title)}</a>${t.stale ? '<span class="sub">veraltet</span>' : ''}</td>
        <td>${t.spark?.length > 1 ? sparkline(t.spark) : ''}</td>
        <td class="num">${cell(t.previous)}</td>
        <td class="num cur">${cell(t.latest)}${ago}</td>
        <td>${trend(t)}</td></tr>`);
    }
  }
  document.querySelector('#list tbody').innerHTML = rows.join('');
}

// One row per period, newest first, one column per plotted series; the unit sits in the header.
function table(columns, decimals, unit) {
  const maps = columns.map((c) => new Map(c.points));
  const periods = [...new Set(columns.flatMap((c) => c.points.map(([p]) => p)))].sort().reverse().slice(0, 500);
  const head = columns.map((c) => `<th scope="col">${esc(unit ? `${c.name} (${unit})` : c.name)}</th>`).join('');
  const body = periods.map((p) => `<tr><td>${esc(fmtPeriod(p))}</td>${maps.map((m) => `<td>${m.has(p) ? esc(fmtNum(m.get(p), decimals)) : ''}</td>`).join('')}</tr>`).join('');
  return `<details><summary>Tabelle</summary><div class="scroll"><table><thead><tr><th scope="col">Zeitraum</th>${head}</tr></thead><tbody>${body}</tbody></table></div></details>`;
}

// One swatch per drawn series, in the colours charts.js and style.css give the lines.
function legendItems(stacks, lines) {
  if (stacks.length) return stacks.map((s, i) => [s.name, `<i style="background:var(--s${i + 1})"></i>`]);
  const drawn = lines.filter((s) => s.points.length);
  if (drawn.length < 2) return [];
  const actual = drawn.filter((s) => s.kind === 'actual');
  const colors = ['var(--s3)', 'var(--s2)'];
  return drawn.map((s) => [s.name, s.kind === 'projection' ? '<i class="dash"></i>'
    : `<i style="background:${actual.length > 1 ? colors[actual.indexOf(s)] ?? 'var(--mut)' : 'var(--ink)'}"></i>`]);
}

const naBox = (url) => `<div class="na"><span>Daten gerade nicht verfügbar.</span>${url ? extLink(url, 'Zur Quelle') : ''}</div>`;

async function fillCard(t, card) {
  const path = `data/${encodeURIComponent(t.id)}.json`;
  let doc = null;
  try {
    doc = await getJSON(path);
  } catch (err) {
    console.error(`${path} konnte nicht geladen werden`, err);
  }
  const main = doc?.series?.[0]?.points ?? [];
  const src = doc?.source ?? t.source ?? {};
  const url = safeUrl(src.url);
  const stacks = doc?.series?.filter((s) => s.kind === 'stack') ?? [];
  const lines = doc?.series?.filter((s) => s.kind !== 'stack') ?? [];
  const badges = [
    doc?.label ? `<span class="badge">${esc(doc.label)}</span>` : '',
    doc?.stale ? '<span class="badge warn">veraltet</span>' : '',
    doc?.error && main.length ? '<span class="badge warn">letzter Abruf fehlgeschlagen</span>' : '',
  ].join('');
  const facts = (doc?.facts ?? []).map(([k, v]) => `<span>${esc(k)}: <b>${esc(v)}</b></span>`).join('');
  const legend = legendItems(stacks, lines).map(([n, swatch]) => `<span>${swatch}${esc(n)}</span>`).join('');
  const label = `${esc(src.name)}${src.dataset ? ` · ${esc(src.dataset)}` : ''}`;
  const unit = (doc?.suffix ?? '').trim();
  const tableHtml = stacks.length
    ? table(stacks, STACK.decimals, STACK.suffix.trim())
    : table(lines.map((s) => ({ name: s.name || t.title, points: s.points })), doc?.decimals ?? 1, unit);
  card.innerHTML = `<h3>${esc(t.title)}</h3>
    ${doc?.headline ? `<p class="headline">${esc(doc.headline)}</p>` : ''}
    <p class="unit">${esc(t.unit)}</p>
    ${badges ? `<div class="badges">${badges}</div>` : ''}
    ${facts ? `<p class="facts">${facts}</p>` : ''}
    ${legend ? `<div class="legend">${legend}</div>` : ''}
    ${main.length ? '<div class="fig"></div>' : naBox(url)}
    ${main.length ? tableHtml : ''}
    ${src.name ? `<p class="src">Quelle: ${url ? extLink(url, label) : label}${src.license ? ` · ${esc(src.license)}` : ''}${doc?.last_ok ? ` · abgerufen ${esc(stamp(doc.last_ok))}` : ''}</p>` : ''}`;
  if (!main.length) return;
  const fig = card.querySelector('.fig');
  try {
    if (stacks.length) stackChart(fig, stacks, STACK);
    else lineChart(fig, lines, { decimals: doc.decimals ?? 1, suffix: doc.suffix ?? '' });
  } catch (err) {
    console.error(`${path}: Grafik konnte nicht gezeichnet werden`, err);
    fig.outerHTML = naBox(url);
  }
}

function renderGroups(index) {
  const groups = GROUPS.filter((g) => index.topics.some((t) => t.group === g));
  document.getElementById('groups').innerHTML = groups.map((g) => `
    <section aria-labelledby="g-${slug(g)}">
      <h2 id="g-${slug(g)}">${esc(g)}</h2>
      <div class="grid">${index.topics.filter((t) => t.group === g)
        .map((t) => `<article class="card" id="t-${esc(t.id)}"><h3>${esc(t.title)}</h3></article>`).join('')}</div>
    </section>`).join('');
  // A card that breaks must not stop the others (or the jump to #hash below).
  return Promise.all(index.topics.map((t) => fillCard(t, document.getElementById(`t-${t.id}`))
    .catch((err) => console.error(`Karte ${t.id} konnte nicht aufgebaut werden`, err))));
}

async function init() {
  let index;
  try {
    index = await getJSON('data/index.json');
  } catch (err) {
    console.error('data/index.json konnte nicht geladen werden', err);
    document.getElementById('stand').textContent = 'Stand: Daten nicht verfügbar';
    document.getElementById('level-text').textContent = 'Die Daten konnten gerade nicht geladen werden. Bitte später erneut versuchen.';
    return;
  }
  renderHero(index);
  renderList(index);
  await renderGroups(index);
  if (location.hash) {
    try {
      document.querySelector(location.hash)?.scrollIntoView();
    } catch {
      // a fragment like "#1" is not a valid selector; stay at the top
    }
  }
}

init();
