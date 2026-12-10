// Opens web/ in headless Chromium at desktop and phone width. Fails on console errors,
// failed requests, sideways overflow or a dead tooltip. Screenshots go to artifacts/.
import { createServer } from 'node:http';
import { mkdir, readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve } from 'node:path';
import { chromium } from 'playwright-core';

const ROOT = resolve('web');
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml',
};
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
for (const [name, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 2 });
  page.on('console', (msg) => msg.type() === 'error' && failures.push(`${name}: console: ${msg.text()}`));
  page.on('pageerror', (err) => failures.push(`${name}: ${err.message}`));
  page.on('requestfailed', (req) => failures.push(`${name}: request failed ${req.url()}`));
  page.on('response', (res) => res.status() >= 400 && failures.push(`${name}: HTTP ${res.status()} ${res.url()}`));
  await page.goto(base, { waitUntil: 'networkidle' });
  await page.waitForFunction(() => document.getElementById('level').textContent.trim() !== '–', null, { timeout: 15000 });
  await page.waitForFunction(
    () => [...document.querySelectorAll('.card')].every((c) => c.querySelector('.fig svg, .na')), null, { timeout: 15000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 1) failures.push(`${name}: page is ${overflow}px wider than the screen`);
  const svg = await page.$('.fig svg');
  if (svg) {
    await svg.scrollIntoViewIfNeeded();
    const box = await svg.boundingBox();
    await page.mouse.move(box.x + box.width * 0.6, box.y + box.height / 2);
    if (await page.$eval('.fig .tip', (t) => t.hidden)) failures.push(`${name}: tooltip did not open on hover`);
    await page.mouse.move(0, 0);
  }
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
