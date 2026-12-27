// The browser version from start to end, with Python running in the page: node tools/test_site.js OUT PYODIDE [chromium|webkit]
const pw = require(process.env.PLAYWRIGHT || 'playwright'), { spawn } = require('child_process'), assert = require('assert'), fs = require('fs'), path = require('path');
const [out = 'shots', engine = 'pyodide', kind = 'chromium'] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
const PORT = kind === 'webkit' ? 8482 : 8481, HOME = `http://127.0.0.1:${PORT}/Lantern/`;
const server = spawn('python3', ['-B', path.join(__dirname, 'site_dev.py'), engine, String(PORT)]);
const up = new Promise((yes, no) => { server.stdout.on('data', d => String(d).includes('http') && yes()); server.stderr.on('data', d => /Error/.test(d) && console.error(String(d))); server.on('exit', c => no(new Error('server ' + c))); });
const log = async () => (await fetch(`http://127.0.0.1:${PORT}/pretend/log`)).json();
(async () => {
  await up;
  const b = await pw[kind].launch(), errors = [];
  const watch = p => { p.on('pageerror', e => errors.push(e.stack || e.message)); p.on('console', m => { if (m.type() === 'error' && !/ERR_|404|access control|due to/.test(m.text())) errors.push(m.text()); if (process.env.V) console.log(m.text()); }); return p; };
  const shot = (p, n) => p.waitForTimeout(500).then(() => p.screenshot({ path: `${out}/${kind}-${n}.jpg`, quality: 82, type: 'jpeg' }));
  const text = (p, s) => p.$eval(s, e => e.innerText.replace(/\n+/g, '\n'));
  const ready = async (p, url = HOME) => { await p.goto(url); await p.waitForSelector('.card', { timeout: 60000 }); };
  const settled = p => p.waitForEvent('console', { predicate: m => m.text() === 'chores done', timeout: 40000 });

  // ---------- a phone, by touch ----------
  const phone = await b.newContext({ ...pw.devices[kind === 'webkit' ? 'iPhone 14' : 'Pixel 7'], serviceWorkers: 'allow' });
  await phone.route(/^https:/, r => r.abort());
  let p = watch(await phone.newPage()); const began = Date.now(), done = settled(p); await ready(p, HOME + '?sw'); console.log(`${kind}: first titles after ${Date.now() - began} ms`); await done; await p.waitForTimeout(800);
  assert.equal(await p.evaluate(() => document.body.className), 'phone web'); assert.match(await text(p, '#body'), /Trending/); assert.ok(await p.$('.tag.dub')); await shot(p, '1-home');
  // connecting: the policy first, then the service's own page, and back
  await p.tap('#head [data-set]'); await p.waitForSelector('.menu'); const rows = await text(p, '.menu'); assert.ok(!/Check for an update|Notice episodes/.test(rows), rows); assert.equal(/Add to Home Screen/.test(rows), kind === 'webkit', rows); await shot(p, '2-settings');
  await p.evaluate(() => { [...document.querySelectorAll('.item')].find(e => /^Accounts/.test(e.innerText)).click(); }); await p.waitForSelector('[data-do=agree]'); assert.equal(await p.$('[data-do=sign]'), null); await p.tap('[data-do=agree]');
  await p.waitForSelector('[data-k=anilist]'); await shot(p, '3-accounts'); await p.tap('[data-k=anilist]'); await p.waitForURL(HOME); await p.waitForFunction(() => /AniList as Mika. Your lists have/.test(document.querySelector('#toast').innerText), null, { timeout: 60000 }); assert.ok(!p.url().includes('signed'));
  await p.evaluate(() => { lantern.connect(); }); await p.waitForSelector('[data-k=mal]'); assert.match(await text(p, '.join'), /AniList\nMika/); await p.tap('[data-k=mal]'); await p.waitForURL(HOME); await p.waitForFunction(() => /as MikaM. Your lists have/.test(document.querySelector('#toast').innerText), null, { timeout: 60000 });
  assert.ok((await log()).some(([to, q]) => to === '/api/relay' && /animelist/.test(q.path)), 'MyAnimeList goes through the helper');
  // marked here, sent there
  await p.evaluate(() => { lantern.open(8); }); await p.waitForSelector('.title .btns'); await p.waitForTimeout(700); await shot(p, '4-title'); await p.evaluate(() => { [...document.querySelectorAll('.title .btns button')].find(x => /Mark/.test(x.innerText)).click(); }); await p.waitForSelector('.menu .item'); await p.tap('.menu .item'); await p.waitForTimeout(1500);
  const sent = await log(); assert.ok(sent.some(([to, q, who]) => to === '/pretend/anilist' && /SaveMediaListEntry/.test(q.query) && q.variables.status === 'COMPLETED' && /^Bearer tok_/.test(who)), 'AniList is told'); assert.ok(sent.some(([to, q]) => to === '/api/relay' && q.method === 'PATCH' && /status=completed/.test(q.form)), 'and MyAnimeList');
  // going back closes one thing at a time, and then leads Home
  assert.equal(await p.$$eval('.layer', x => x.length), 1); await p.goBack(); await p.waitForTimeout(500); assert.equal(await p.$$eval('.layer', x => x.length), 0); await p.tap('#tabs [data-go=mylist]'); await p.waitForTimeout(900); await p.goBack(); await p.waitForTimeout(900); assert.match(await text(p, '#tabs .on'), /Home/);
  // holding a picture
  await p.evaluate(() => { const c = document.querySelector('#trend .card, .grid .card'); c.scrollIntoView({ block: 'center' }); const t = { identifier: 1, target: c, clientX: 60, clientY: 300 };
    if (window.LanternNative.isIphone) { const e = new Event('touchstart', { bubbles: true, cancelable: true }); e.touches = [t]; c.dispatchEvent(e); } else c.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })); });
  await p.waitForSelector('.menu', { timeout: 4000 }); assert.match(await text(p, '.menu'), /Not for me|About this title/); await shot(p, '5-hold'); await p.goBack(); await p.waitForTimeout(500);
  // on its side, and searching
  const port = p.viewportSize(); await p.setViewportSize({ width: 844, height: 390 }); await p.waitForTimeout(700); assert.ok(await p.evaluate(() => document.body.classList.contains('flat'))); assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await shot(p, '6-side');
  await p.tap('#tabs [data-go=search]'); await p.waitForTimeout(2500); await shot(p, '7-search-side'); await p.setViewportSize(port); await p.waitForTimeout(500); await p.evaluate(() => lantern.search('a guy writes names in a notebook', true)); await p.waitForSelector('#got .card', { timeout: 20000 }); assert.match(await text(p, '#got .card'), /DEATH NOTE|Death Note/i); await p.waitForTimeout(400); await shot(p, '8-search');
  assert.ok(await p.$eval('#q', e => parseFloat(getComputedStyle(e).fontSize)) >= 16, 'an iPhone zooms in on smaller text');
  // closed and opened again: everything is still there
  await p.close(); p = watch(await phone.newPage()); await ready(p); await p.evaluate(() => { lantern.go('watched'); }); await p.waitForTimeout(1500); assert.ok(await p.$('.card[data-id="8"]'), 'kept'); await shot(p, '9-watched');
  // one tab at a time
  const q = watch(await phone.newPage()); await q.goto(HOME); await q.waitForSelector('#stop'); assert.match(await text(q, '#stop'), /another tab/); await q.tap('#stop button'); await q.waitForSelector('.card', { timeout: 60000 }); await p.waitForSelector('#stop'); assert.match(await text(p, '#stop'), /somewhere else/); await p.close();
  // without a connection it still opens, with what it has
  if (kind === 'chromium') { await q.waitForFunction(() => navigator.serviceWorker.controller || navigator.serviceWorker.ready, null, { timeout: 20000 }); await q.waitForTimeout(1500); await phone.setOffline(true); await q.goto(HOME); await q.waitForFunction(() => window.lantern && !document.querySelector('#splash'), null, { timeout: 40000 }); assert.match(await q.evaluate(() => lantern.call('boot').then(b => b.connected.map(c => c.name).join())), /Mika/); await phone.setOffline(false); }
  await q.close();

  // ---------- a computer: the look of the add-on, with a mouse and with keys ----------
  const big = await b.newContext({ viewport: { width: 1440, height: 810 } }); await big.route(/^https:/, r => r.abort());
  p = watch(await big.newPage()); const d2 = settled(p); await ready(p); await d2; await p.waitForTimeout(900); assert.equal(await p.evaluate(() => document.body.className), 'tv web');
  await p.hover('.card:nth-child(3)'); await p.waitForTimeout(500); assert.match(await text(p, '#hero h2'), /Attack on Titan Season 2/); await shot(p, 'big-1-home');
  await p.click('#rail [data-go=season]'); await p.waitForTimeout(900); await p.click('.card:nth-child(2)'); await p.waitForSelector('.title .btns'); await p.waitForTimeout(600); await shot(p, 'big-2-title'); await p.click('.title .leave'); await p.waitForTimeout(400); assert.equal(await p.$('.title'), null);
  await p.click('.card:nth-child(4)', { button: 'right' }); await p.waitForSelector('.menu'); await shot(p, 'big-3-more'); await p.keyboard.press('Escape'); await p.waitForTimeout(400); assert.equal(await p.$('.menu'), null);
  await p.keyboard.press('ArrowRight'); await p.keyboard.press('Enter'); await p.waitForSelector('.title'); await p.goBack(); await p.waitForTimeout(500); assert.equal(await p.$('.title'), null);
  await p.click('#rail [data-set]'); await p.waitForSelector('.menu'); assert.match(await text(p, '.menu'), /Accounts/); await p.keyboard.press('Escape'); await p.waitForTimeout(300);
  await p.click('#rail [data-go=search]'); await p.waitForTimeout(3000); await p.click('.ask'); await p.waitForSelector('.layer input'); await p.keyboard.type('octopus teacher'); await p.keyboard.press('Enter'); await p.waitForSelector('#got .card', { timeout: 20000 }); await p.waitForTimeout(600); await shot(p, 'big-4-search'); assert.match(await text(p, '#got .card'), /Assassination|Ansatsu/);
  // made narrow, it changes to the other look
  await p.setViewportSize({ width: 620, height: 800 }); await p.waitForTimeout(1500); assert.match(await p.evaluate(() => document.body.className), /^phone web/); await shot(p, 'big-5-narrow');
  await b.close(); server.kill();
  assert.deepEqual(errors, []); console.log(`browser version passed in ${kind}`); process.exit(0);
})().catch(e => { console.error(e); server.kill(); process.exit(1); });
