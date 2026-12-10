import { fmtNum, fmtPeriod, lineChart, sparkline, stackChart } from './charts.js';

const GROUPS = ['Energie', 'Wirtschaft', 'Arbeit', 'Demografie & Rente', 'Migration', 'Sicherheit'];
const WORDS = { worse: 'schlechter', better: 'besser', same: 'unverändert' };
const ARROW = {
  up: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 13V3M4 7l4-4 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  down: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M4 9l4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const slug = (s) => s.toLowerCase().replace(/[^a-z]+/g, '-');
const val = (pair, t) => (pair ? `${fmtNum(pair[1], t.decimals ?? 1)}${t.suffix ?? ''}` : '–');
const stamp = (iso) => new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', dateStyle: 'medium', timeStyle: 'short' }).format(new Date(iso));

async function getJSON(path) {
  const res = await fetch(path, { cache: 'no-cache' });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

function trend(t) {
  if (!t.direction) return '<span class="dir same">kein Vergleich</span>';
  const arrow = t.latest[1] > t.previous[1] ? ARROW.up : t.latest[1] < t.previous[1] ? ARROW.down : '';
  return `<span class="dir ${t.direction}">${t.direction === 'same' ? '' : arrow}${WORDS[t.direction]}</span>`;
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
      const cell = (pair) => (pair ? `${esc(val(pair, t))}<span class="sub">${esc(fmtPeriod(pair[0]))}</span>` : '–');
      rows.push(`<tr>
        <td><a href="#t-${esc(t.id)}">${esc(t.title)}</a>${t.stale ? '<span class="sub">veraltet</span>' : ''}</td>
        <td>${t.spark?.length > 1 ? sparkline(t.spark) : ''}</td>
        <td class="num">${cell(t.previous)}</td>
        <td class="num cur">${cell(t.latest)}</td>
        <td>${trend(t)}</td></tr>`);
    }
  }
  document.querySelector('#list tbody').innerHTML = rows.join('');
}

function table(doc, title) {
  const lines = doc.series.filter((s) => s.kind !== 'stack');
  const maps = lines.map((s) => new Map(s.points));
  const periods = [...new Set(lines.flatMap((s) => s.points.map(([p]) => p)))].sort().reverse().slice(0, 500);
  const head = lines.map((s) => `<th scope="col">${esc(s.name || title)}</th>`).join('');
  const body = periods.map((p) => `<tr><td>${esc(fmtPeriod(p))}</td>${maps.map((m) => `<td>${m.has(p) ? esc(fmtNum(m.get(p), doc.decimals ?? 1)) : ''}</td>`).join('')}</tr>`).join('');
  return `<details><summary>Tabelle</summary><div class="scroll"><table><thead><tr><th scope="col">Zeitraum</th>${head}</tr></thead><tbody>${body}</tbody></table></div></details>`;
}

async function fillCard(t, card) {
  let doc = null;
  try {
    doc = await getJSON(`data/${t.id}.json`);
  } catch {
    doc = null;
  }
  const main = doc?.series?.[0]?.points ?? [];
  const src = doc?.source ?? {};
  const stacks = doc?.series?.filter((s) => s.kind === 'stack') ?? [];
  const lines = doc?.series?.filter((s) => s.kind !== 'stack') ?? [];
  const actual = lines.filter((s) => s.kind === 'actual');
  const legendItems = stacks.length ? stacks.map((s, i) => [s.name, `var(--s${i + 1})`])
    : actual.length > 1 ? actual.map((s, i) => [s.name, i === 0 ? 'var(--s3)' : 'var(--s2)']) : [];
  const badges = [
    doc?.label ? `<span class="badge">${esc(doc.label)}</span>` : '',
    doc?.stale ? '<span class="badge warn">veraltet</span>' : '',
    doc?.error && main.length ? '<span class="badge warn">letzter Abruf fehlgeschlagen</span>' : '',
  ].join('');
  const facts = (doc?.facts ?? []).map(([k, v]) => `<span>${esc(k)}: <b>${esc(v)}</b></span>`).join('');
  const legend = legendItems.map(([n, c]) => `<span><i style="background:${c}"></i>${esc(n)}</span>`).join('');
  const link = src.url ? `<a href="${esc(src.url)}" rel="noopener">${esc(src.name)}${src.dataset ? ` · ${esc(src.dataset)}` : ''}</a>` : esc(src.name);
  card.innerHTML = `<h3>${esc(t.title)}</h3>
    ${doc?.headline ? `<p class="headline">${esc(doc.headline)}</p>` : ''}
    <p class="unit">${esc(t.unit)}</p>
    ${badges ? `<div class="badges">${badges}</div>` : ''}
    ${facts ? `<p class="facts">${facts}</p>` : ''}
    ${legend ? `<div class="legend">${legend}</div>` : ''}
    ${main.length ? '<div class="fig"></div>' : `<div class="na"><span>Daten gerade nicht verfügbar.</span>${src.url ? `<a href="${esc(src.url)}" rel="noopener">Zur Quelle</a>` : ''}</div>`}
    ${main.length ? table(doc, t.title) : ''}
    <p class="src">Quelle: ${link}${src.license ? ` · ${esc(src.license)}` : ''}${doc?.last_ok ? ` · abgerufen ${esc(stamp(doc.last_ok))}` : ''}</p>`;
  if (!main.length) return;
  const fig = card.querySelector('.fig');
  if (stacks.length) stackChart(fig, stacks, { decimals: 1, suffix: ' GW' });
  else lineChart(fig, lines, { decimals: doc.decimals ?? 1, suffix: doc.suffix ?? '' });
}

function renderGroups(index) {
  const groups = GROUPS.filter((g) => index.topics.some((t) => t.group === g));
  document.getElementById('groups').innerHTML = groups.map((g) => `
    <section aria-labelledby="g-${slug(g)}">
      <h2 id="g-${slug(g)}">${esc(g)}</h2>
      <div class="grid">${index.topics.filter((t) => t.group === g)
        .map((t) => `<article class="card" id="t-${esc(t.id)}"><h3>${esc(t.title)}</h3></article>`).join('')}</div>
    </section>`).join('');
  return Promise.all(index.topics.map((t) => fillCard(t, document.getElementById(`t-${t.id}`))));
}

async function init() {
  let index;
  try {
    index = await getJSON('data/index.json');
  } catch {
    document.getElementById('level-text').textContent = 'Die Daten konnten gerade nicht geladen werden. Bitte später erneut versuchen.';
    return;
  }
  renderHero(index);
  renderList(index);
  await renderGroups(index);
  if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
}

init();
