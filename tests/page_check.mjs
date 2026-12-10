// Opens web/ in headless Chromium at desktop and phone width. Fails on console errors, failed
// requests, sideways overflow, a missing chart, a dead tooltip or a wrong legend.
// Screenshots go to artifacts/.
import { createServer } from 'node:http';
import { mkdir, readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve } from 'node:path';
import { chromium } from 'playwright-core';

const ROOT = resolve('web');
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml',
};
const TOPIC_COUNT = 15; // the committed data has every topic
const LEGEND_ITEMS = { altenquotient: 2, bildung_herkunft: 2, strommix: 3 };
const TIP_TOPICS = ['strommix', 'arbeitslos']; // one stack chart, one line chart

const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
  const file = join(ROOT, path.endsWith('/') ? `${path}index.html` : path);
  if (!file.startsWith(ROOT)) return res.writeHead(403).end();
  try {
    const body = await readFile(file); // read first: headers must not be written before a failed read
    res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' }).end(body);
  } catch {
    res.writeHead(404).end('not found');
  }
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const base = `http://127.0.0.1:${server.address().port}/`;
await mkdir('artifacts', { recursive: true });
const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const failures = [];

async function checkCharts(page, name) {
  const fail = (msg) => failures.push(`${name}: ${msg}`);
  const cards = await page.evaluate(() => ({
    count: document.querySelectorAll('.card').length,
    withoutChart: [...document.querySelectorAll('.card')].filter((c) => !c.querySelector('.fig svg')).map((c) => c.id),
    unavailable: [...document.querySelectorAll('.card .na')].map((n) => n.closest('.card').id),
  }));
  if (cards.count !== TOPIC_COUNT) fail(`expected ${TOPIC_COUNT} cards, found ${cards.count}`);
  if (cards.withoutChart.length) fail(`cards without a chart: ${cards.withoutChart.join(', ')}`);
  if (cards.unavailable.length) fail(`cards showing "nicht verfügbar": ${cards.unavailable.join(', ')}`);

  for (const [id, expected] of Object.entries(LEGEND_ITEMS)) {
    const items = await page.$$eval(`#t-${id} .legend > span`, (spans) => spans.length);
    if (items !== expected) fail(`#t-${id} has ${items} legend items, expected ${expected}`);
  }

  for (const id of TIP_TOPICS) {
    const svg = await page.$(`#t-${id} .fig svg`);
    if (!svg) { fail(`#t-${id}: no chart to hover`); continue; }
    await svg.scrollIntoViewIfNeeded();
    const box = await svg.boundingBox();
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2);
    const tip = await page.$eval(`#t-${id} .tip`, (t) => {
      const r = t.getBoundingClientRect();
      const f = t.closest('.fig').getBoundingClientRect();
      return {
        shown: !t.hidden && getComputedStyle(t).display !== 'none' && r.width > 0,
        text: t.textContent,
        inside: r.left >= f.left - 1 && r.right <= f.right + 1 && r.top >= f.top - 1 && r.bottom <= f.bottom + 1,
      };
    });
    if (!tip.shown) fail(`#t-${id}: tooltip did not open on hover`);
    else if (!/\d/.test(tip.text)) fail(`#t-${id}: tooltip has no number: "${tip.text}"`);
    else if (!tip.inside) fail(`#t-${id}: tooltip sticks out of its chart`);
    await page.mouse.move(0, 0);
  }

  const wide = await page.$$eval('.scroll', (els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.id || e.className));
  if (wide.length) fail(`scrolls sideways: ${wide.join(', ')}`);
}

for (const [name, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 2 });
  page.on('console', (msg) => msg.type() === 'error' && failures.push(`${name}: console: ${msg.text()}`));
  page.on('pageerror', (err) => failures.push(`${name}: ${err.message}`));
  page.on('requestfailed', (req) => failures.push(`${name}: request failed ${req.url()}`));
  page.on('response', (res) => res.status() >= 400 && failures.push(`${name}: HTTP ${res.status()} ${res.url()}`));
  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForFunction(() => document.getElementById('level').textContent.trim() !== '–', null, { timeout: 15000 });
  try {
    await page.waitForFunction(
      () => [...document.querySelectorAll('.card')].every((c) => c.querySelector('.fig svg, .na')), null, { timeout: 15000 });
  } catch {
    failures.push(`${name}: some cards never finished loading`);
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 1) failures.push(`${name}: page is ${overflow}px wider than the screen`);
  await checkCharts(page, name);
  await page.screenshot({ path: `artifacts/${name}.png`, fullPage: true });
  await page.close();
}
await browser.close();
server.close();
if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
console.log('page check passed: desktop + phone');
