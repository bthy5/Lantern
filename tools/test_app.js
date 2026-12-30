// Drives the app's real screens and backend in a browser, on a TV with a remote and on a phone by touch.
// node tools/test_app.js OUTPUT_FOLDER   (needs Playwright and Pillow)
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright'), { spawn } = require('child_process'), assert = require('assert'), fs = require('fs'), os = require('os'), path = require('path');
const out = process.argv[2] || 'shots'; fs.mkdirSync(out, { recursive: true });
const start = port => new Promise((yes, no) => { const p = spawn('python3', ['-B', path.join(__dirname, 'app_dev.py'), '--fake', String(port)], { env: { ...process.env, LANTERN_DATA: fs.mkdtempSync(os.tmpdir() + '/lt') } }); p.stdout.on('data', d => String(d).includes('http') ? yes(p) : process.env.V && console.log(String(d))); p.stderr.on('data', d => /Error|Traceback/.test(d) && console.log(String(d))); p.on('exit', no); setTimeout(() => no(new Error('no server')), 15000); });
const NATIVE = `window.__opened=[];window.LanternNative={call(i,m,a){fetch('/call',{method:'POST',body:JSON.stringify([m,JSON.parse(a)])}).then(r=>r.text()).then(t=>__done(i,t))},open(u,s){__opened.push([u,s]);return 'app'},hasApp:s=>s==='Crunchyroll',hasKodi:()=>false,openKodi:()=>false,voice(){__voice('death note')},isTv:()=>TVMODE,canSee:()=>false,askToSee:()=>false,askAlerts(){},quiet:()=>false,install(){},installLater(){}}`;
(async () => {
  const b = await chromium.launch(), errors = [];
  const make = async (port, tv) => {
    const c = await b.newContext(tv ? { viewport: { width: 960, height: 540 }, deviceScaleFactor: 2 } : { viewport: { width: 393, height: 852 }, deviceScaleFactor: 2, hasTouch: true, isMobile: true });
    const p = await c.newPage();
    p.on('pageerror', e => errors.push(e.stack)); p.on('console', m => m.type() === 'error' && !/404|ERR_/.test(m.text()) && errors.push(m.text()));
    await p.addInitScript(NATIVE.replace('TVMODE', tv)); await p.route(/^https:/, r => r.abort());
    await p.goto(`http://127.0.0.1:${port}/`); await p.waitForSelector('.card'); await p.waitForTimeout(900);
    return p;
  };
  const shot = (p, n) => p.waitForTimeout(420).then(() => p.screenshot({ path: `${out}/${n}.jpg`, quality: 82, type: 'jpeg' }));
  const at = p => p.evaluate(() => { const e = document.activeElement; return { text: e.innerText.trim(), id: e.dataset.id, kind: e.dataset.kind, act: e.dataset.act, cls: e.className }; });
  const press = async (p, ...keys) => { for (const k of keys) { await p.evaluate(k => { __key(k, true, false); __key(k, false, false); }, k); await p.waitForTimeout(170); } };
  const hold = async p => { await p.evaluate(() => { __key('ok', true, false); }); await p.waitForTimeout(650); await p.evaluate(() => __key('ok', false, false)); await p.waitForTimeout(250); };
  const text = (p, s) => p.$eval(s, e => e.innerText.replace(/\n+/g, '\n'));

  const only = process.argv[3];     // tv or phone, or both
  let p;
  if (only !== 'phone') {
  // ---------- the TV, with nothing but the remote ----------
  const s1 = await start(8391); p = await make(8391, true);
  await p.waitForTimeout(2500); assert.equal((await at(p)).cls.includes('card'), true); await shot(p, 'tv-1-home-first');
  await press(p, 'down'); await press(p, 'right', 'right'); let a = await at(p); assert.equal(a.id, '3', JSON.stringify(a));
  await press(p, 'ok'); await p.waitForTimeout(700); assert.match(await text(p, '.title h2'), /Attack on Titan Season 2/); assert.match(await text(p, '.title .meta'), /Sub only/); await shot(p, 'tv-2-title');
  await press(p, 'down', 'down'); a = await at(p); assert.equal(a.id, '2', 'watch order ' + JSON.stringify(a)); await press(p, 'back'); a = await at(p); assert.equal(a.id, '3');
  // hold OK, mark as watched, say how it was
  await press(p, 'left'); await hold(p); assert.match(await text(p, '.menu'), /Watch\nAdd to my list\nMark as watched/); await shot(p, 'tv-3-hold'); await press(p, 'down', 'down', 'ok'); await p.waitForTimeout(300); assert.match(await text(p, '.menu header'), /How was it/); await press(p, 'ok'); await p.waitForTimeout(900);
  assert.equal(await p.$$eval('.card[data-kind=sequels]', x => x.length), 1, 'the next season shows up');
  // watching: off to Crunchyroll, then one press on the way back
  const go = async (p, id) => { await p.evaluate(i => { lantern.open(i); }, id); await p.waitForTimeout(900); };
  await go(p, 1); await press(p, 'ok'); await p.waitForTimeout(400); assert.match(await text(p, '.menu'), /Crunchyroll\nOn this device[^]*HIDIVE/); await shot(p, 'tv-4-watch'); await press(p, 'ok'); await p.waitForTimeout(400);
  assert.deepEqual(await p.evaluate(() => __opened), [['https://www.crunchyroll.com/x', 'Crunchyroll']]);
  await p.evaluate(() => fetch('/call', { method: 'POST', body: JSON.stringify(['test_age', {}]) })); await p.evaluate(() => { __resume(); }); await p.waitForTimeout(600);
  assert.match(await text(p, '.menu'), /What did you watch in Crunchyroll\?\nEpisode 1\nUp to episode 2/); await shot(p, 'tv-5-back'); await press(p, 'down', 'ok'); await p.waitForTimeout(700);
  assert.match(await text(p, '.title .btns'), /Watch episode 3/); assert.match(await text(p, '.title .state'), /seen 2 of 28/); await press(p, 'back'); await p.waitForTimeout(900);
  assert.match(await text(p, '.row'), /Continue watching/); await p.evaluate(() => { lantern.light(document.querySelector('.card')); }); await shot(p, 'tv-6-home');
  // the menu on the left, categories, filters
  await press(p, 'back'); a = await at(p); assert.equal(a.text, 'Home'); await press(p, 'left'); a = await at(p); assert.equal(a.text, 'Settings'); await shot(p, 'tv-7-settings-button'); await press(p, 'ok'); await p.waitForTimeout(300); await shot(p, 'tv-8-settings'); assert.match(await text(p, '.menu'), /Who is watching/); await press(p, 'back', 'right', 'down', 'down', 'down', 'ok'); await p.waitForTimeout(700); await shot(p, 'tv-9-categories');
  await press(p, 'ok'); await p.waitForTimeout(700); assert.equal(await text(p, 'h1'), 'Isekai'); assert.equal(await p.$$eval('.card', x => x.length), 5); await press(p, 'up'); a = await at(p); assert.equal(a.act, 'filter', JSON.stringify(a)); await press(p, 'ok'); await p.waitForTimeout(400);
  await press(p, 'down', 'down', 'right'); a = await at(p); assert.equal(a.text, 'Either'); await press(p, 'down', 'ok'); await p.waitForTimeout(1200); assert.equal(await p.$$eval('.card', x => x.length), 3); await shot(p, 'tv-10-filter'); a = await at(p); assert.match(a.text, /Dubbed in English/); await press(p, 'left'); a = await at(p); assert.match(a.text, /Dub or sub/, JSON.stringify(a)); await press(p, 'back');
  // with Not watched on, a title leaves the page once it is marked, and the next one is lit
  const ids = () => p.$$eval('.grid .card, #trend .card', x => x.map(e => e.dataset.id)), choose = async (kind, name) => { await p.evaluate(() => { lantern.act('filter'); }); await p.waitForTimeout(400); await p.evaluate(k => lantern.light([...document.querySelectorAll('.kinds .item')].find(e => e.innerText.startsWith(k))), kind); await p.evaluate(n => [...document.querySelectorAll('.opts .item')].find(e => e.innerText.startsWith(n)).click(), name); await p.waitForTimeout(1100); await press(p, 'back'); await p.waitForTimeout(300); };
  await choose('Dub or sub', 'Either'); await choose('Already watched', 'Hide them'); let had = await ids(); assert.ok(had.length >= 3, had.join());
  await p.evaluate(() => lantern.light(document.querySelectorAll('.grid .card')[1])); await hold(p); await press(p, 'down', 'down', 'ok'); await p.waitForTimeout(300); await press(p, 'ok'); await p.waitForTimeout(900); assert.deepEqual(await ids(), had.filter((x, i) => i !== 1)); a = await at(p); assert.equal(a.id, had[2], JSON.stringify(a)); await shot(p, 'tv-10-thinned');
  await p.evaluate(() => { lantern.go('home'); }); await p.waitForTimeout(900); had = await ids(); await p.evaluate(() => lantern.light(document.querySelectorAll('#trend .card')[1])); await hold(p); await press(p, 'down', 'down', 'ok'); await p.waitForTimeout(300); await press(p, 'ok'); await p.waitForTimeout(1200); assert.deepEqual(await ids(), had.filter((x, i) => i !== 1)); a = await at(p); assert.equal(a.id, had[2], JSON.stringify(a));
  await choose('Already watched', 'Show them'); await p.evaluate(() => { lantern.go('categories'); }); await p.waitForTimeout(500); assert.equal(await text(p, 'h1'), 'Categories');
  // search: the box opens a prompt, what was understood is shown, and voice works
  await p.evaluate(() => { lantern.go('search'); }); await p.waitForTimeout(700); a = await at(p); assert.ok(a.cls.includes('ask'), JSON.stringify(a)); assert.equal(await p.$('[data-key]'), null); await shot(p, 'tv-11-search'); await press(p, 'ok'); await p.waitForSelector('.layer input'); await p.fill('.layer input', 'slime'); await p.press('.layer input', 'Enter'); await p.waitForTimeout(1500);
  assert.match(await text(p, '#body'), /Reincarnated as a Slime/); await shot(p, 'tv-11-found'); await p.evaluate(() => LanternNative.voice()); await p.waitForTimeout(1500); assert.match(await text(p, '#body'), /Death Note/);
  // surprise me, the year, people
  await p.evaluate(() => { lantern.go('home'); }); await p.waitForTimeout(700); await p.evaluate(() => { lantern.act('surprise'); }); await p.waitForTimeout(300); await shot(p, 'tv-12-mood'); await press(p, 'ok'); await p.waitForTimeout(300); await press(p, 'ok'); await p.waitForTimeout(900); const first = await text(p, '.title h2'); await press(p, 'right'); assert.match((await at(p)).text, /Another one/); await press(p, 'ok'); await p.waitForTimeout(900); assert.notEqual(await text(p, '.title h2'), first); await press(p, 'back');
  await p.evaluate(() => { lantern.go('watched'); }); await p.waitForTimeout(700); await p.evaluate(() => { lantern.act('year'); }); await p.waitForTimeout(600); await shot(p, 'tv-13-year'); assert.match(await text(p, '.bigs'), /episodes/); await press(p, 'back');
  await p.evaluate(() => { lantern.connect(); }); await p.waitForSelector('.scan'); await shot(p, 'tv-14-connect'); await press(p, 'back'); await p.waitForTimeout(500);
  // the long texts scroll with the remote
  for (const [name, n, says] of [['Privacy policy', 2, /What stays|WHAT STAYS/], ['Open-source licenses', 1, /Chaquo/]]) {
    await p.evaluate(() => { lantern.act('settings'); }); await p.waitForSelector('.menu'); const all = await p.$$eval('.item', x => x.map(e => e.innerText)); const i = all.findIndex(t => t.startsWith(name)); assert.ok(i > 0, all.join());
    await p.evaluate(i => { lantern.light(document.querySelectorAll('.menu .item')[i]); }, i); await press(p, 'ok'); await p.waitForSelector('.read'); assert.match(await text(p, '.read'), says); await press(p, 'down', 'down'); await p.waitForTimeout(700); assert.ok(await p.$eval('.read', e => e.scrollTop) > 100, 'scrolls'); await shot(p, 'tv-15-' + n); await press(p, 'back'); await p.waitForTimeout(400); assert.equal(await p.$('.read'), null);
  }
  await p.close(); s1.kill();
  }
  if (only !== 'tv') {

  // ---------- a phone, by touch ----------
  const s2 = await start(8392); p = await make(8392, false); await p.waitForTimeout(2500); await shot(p, 'phone-1-home');
  await p.tap('.front [data-open]'); await p.waitForTimeout(900); await shot(p, 'phone-2-title'); assert.match(await text(p, '.title .btns'), /Watch/); await p.tap('[data-do=save]'); await p.waitForTimeout(500); assert.match(await text(p, '.title .btns'), /In my list/);
  await p.tap('[data-do=watch]'); await p.waitForTimeout(600); await shot(p, 'phone-3-watch'); await p.tap('.item'); await p.waitForTimeout(300); assert.equal((await p.evaluate(() => __opened)).length, 1);
  await p.evaluate(() => fetch('/call', { method: 'POST', body: JSON.stringify(['test_age', {}]) })); await p.evaluate(() => { __resume(); }); await p.waitForTimeout(600); await shot(p, 'phone-4-back'); await p.tap('.item:nth-child(3)'); await p.waitForTimeout(800); assert.match(await text(p, '.title .state'), /seen 3 of/);
  await p.goBack(); await p.waitForTimeout(900); assert.equal(await p.$('.title'), null, 'Back leaves the title page'); await shot(p, 'phone-5-home');
  await p.tap('#tabs [data-go=season]'); await p.waitForTimeout(700); await shot(p, 'phone-6-browse'); await p.tap('[data-act=filter]'); await p.waitForTimeout(500); await p.tap('.filter .chip:has-text("Dubbed")'); await p.waitForTimeout(1200); await shot(p, 'phone-7-filter'); assert.match(await text(p, '.ends'), /Show \d+/); await p.tap('[data-end=done]'); await p.waitForTimeout(300); assert.match(await text(p, '#head'), /Dubbed/);
  // Not watched, from the title's own page: it is gone when that closes, and the page stays where it was
  const shows = () => p.$$eval('.grid .card', x => x.map(e => e.dataset.id)), unseen = async n => { await p.tap('[data-act=filter]'); await p.waitForTimeout(500); await p.tap(`.filter .chip:has-text("${n}")`); await p.waitForTimeout(1200); await p.tap('[data-end=done]'); await p.waitForTimeout(300); };
  await unseen('Hide them'); assert.match(await text(p, '#head'), /Not watched/); const had = await shows(), rated = async () => { await p.waitForTimeout(700); await p.tap('[data-do=rate]'); await p.waitForTimeout(300); await p.tap('.item'); await p.waitForTimeout(500); await p.goBack(); await p.waitForTimeout(900); };
  await p.evaluate(() => { document.querySelector('#main').scrollTop = 120; }); await p.evaluate(i => { lantern.open(+i); }, had[2]); await rated(); assert.deepEqual(await shows(), had.filter((x, i) => i !== 2)); assert.equal(await p.$eval('#main', e => e.scrollTop), 120); await shot(p, 'phone-7-thinned');
  // episodes up to the last one count as well
  await p.evaluate(i => lantern.call('title', { id: +i }).then(t => lantern.call('seen', { id: +i, n: 9999 })), had[0]); await p.evaluate(i => { lantern.open(+i); }, had[0]); await p.waitForTimeout(600); await p.goBack(); await p.waitForTimeout(900); assert.deepEqual(await shows(), had.filter((x, i) => i !== 2 && i !== 0));
  await unseen('Show them'); assert.deepEqual(await shows(), had); for (const i of [had[0], had[2]]) await p.evaluate(i => lantern.call('rate', { id: +i, score: null }), i);
  await p.tap('.seg [data-go=categories]'); await p.waitForTimeout(700); await shot(p, 'phone-8-categories'); await p.tap('.seg [data-go=calendar]'); await p.waitForTimeout(600);
  await p.tap('#tabs [data-go=search]'); await p.waitForTimeout(300); await p.fill('#q', 'funny isekai'); await p.waitForTimeout(1300); assert.match(await text(p, '#got'), /KONOSUBA/); assert.equal(await p.evaluate(() => document.activeElement.id), 'q', 'the keyboard stays up'); await shot(p, 'phone-9-search');
  await p.tap('#tabs [data-go=mylist]'); await p.waitForTimeout(600); assert.equal(await p.$$eval('.card', x => x.length), 1); await p.evaluate(() => document.querySelector('.card').dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }))); await p.waitForTimeout(500); await shot(p, 'phone-10-hold'); await p.touchscreen.tap(200, 60); await p.waitForTimeout(400); assert.equal(await p.$('.menu'), null, 'touching beside a menu closes it');
  await p.tap('#head [data-set]'); await p.waitForTimeout(500); await shot(p, 'phone-11-settings'); await p.goBack(); await p.waitForTimeout(400); await p.tap('.seg [data-go=watched]'); await p.waitForTimeout(500); await p.tap('[data-act=year]'); await p.waitForTimeout(700); await shot(p, 'phone-12-year'); await p.goBack(); await p.waitForTimeout(400);
  // on its side: one line above the titles, a slim bar at the edge, and at least two rows of whole posters
  await p.tap('#tabs [data-go=season]'); await p.waitForTimeout(600); const up = await p.$eval('#body', e => e.getBoundingClientRect().top); assert.ok(up < 104, 'room above the titles, upright: ' + up);
  await p.setViewportSize({ width: 975, height: 560 }); await p.waitForTimeout(500); const room = await p.evaluate(() => ({ top: document.querySelector('#body').getBoundingClientRect().top, bar: innerHeight - document.querySelector('#tabs').getBoundingClientRect().top, pics: [...document.querySelectorAll('.pic')].filter(e => e.getBoundingClientRect().bottom <= document.querySelector('#tabs').getBoundingClientRect().top).length, tall: (r => r.height / r.width)(document.querySelector('.pic').getBoundingClientRect()) }));
  assert.ok(room.top < 56 && room.bar < 42 && room.pics >= 14 && room.tall > 1.4, JSON.stringify(room)); await shot(p, 'phone-14-side');
  await p.evaluate(() => { const m = document.querySelector('#main'); m.scrollTop = 160; }); await p.waitForTimeout(500); assert.ok(await p.$eval('#head', e => e.getBoundingClientRect().bottom) <= 1, 'the heading makes room'); await p.evaluate(() => { document.querySelector('#main').scrollTop = 100; }); await p.waitForTimeout(500); assert.ok(await p.$eval('#head', e => e.getBoundingClientRect().top) >= 0, 'and comes back');
  await p.evaluate(() => { lantern.open(1); }); await p.waitForTimeout(800); assert.ok(await p.$eval('.title .btns .main', e => e.getBoundingClientRect().bottom < innerHeight * .75)); await shot(p, 'phone-15-side-title'); await p.goBack(); await p.waitForTimeout(500);
  await p.setViewportSize({ width: 393, height: 852 }); await p.waitForTimeout(500); assert.equal(await p.evaluate(() => document.body.classList.contains('flat')), false);
  // a new version: found while a page is open, then offered, kept at the top of Home, and installed on a press
  await p.evaluate(() => { const real = LanternNative.call; window.__in = []; LanternNative.install = x => __in.push(x); LanternNative.call = (i, m, a) => m === 'update' ? __done(i, JSON.stringify({ ok: { version: '9.9.9', path: '/x.apk' } })) : real(i, m, a); });
  await p.tap('#tabs [data-go=home]'); await p.waitForTimeout(700); await p.tap('#head [data-set]'); await p.waitForTimeout(400); await p.evaluate(() => { [...document.querySelectorAll('.item')].find(e => /Check for an update/.test(e.innerText)).click(); }); await p.waitForTimeout(900);
  assert.match(await text(p, '.menu'), /Lantern 9.9.9 is ready\nUpdate now/); await shot(p, 'phone-16-update'); await p.tap('.item:nth-child(2)'); await p.waitForTimeout(500); assert.match(await text(p, '#head .chips'), /^Update to 9.9.9/); await p.tap('#head [data-act=update]'); await p.waitForTimeout(400); await p.tap('.item'); await p.waitForTimeout(300); assert.deepEqual(await p.evaluate(() => __in), ['/x.apk']);
  // matching the lists: the changes first, then a yes
  await p.evaluate(() => { const real = LanternNative.call; window.__m = []; let left = 0; LanternNative.call = (i, m, a) => { if (m !== 'match') return real(i, m, a); const act = JSON.parse(a).act || 'plan'; __m.push(act); if (act === 'go') left = 12; __done(i, JSON.stringify({ ok: act === 'plan' ? { instead: '', lines: ['AniList: 3 titles to add', 'MyAnimeList: 9 titles to add'], text: 'ANILIST (3)\n- MONSTER: add as watched', total: 12 } : left })); }; });
  await p.waitForTimeout(600); await p.tap('#head [data-set]'); await p.waitForTimeout(500); await p.evaluate(() => { [...document.querySelectorAll('.item')].find(e => /Keep my lists matched/.test(e.innerText)).click(); }); await p.waitForTimeout(900);
  assert.match(await text(p, '.menu'), /Keep my lists matched\nAniList: 3 titles to add. MyAnimeList: 9 titles to add\nMake these 12 changes/); await shot(p, 'phone-17-match'); await p.tap('.item:nth-child(2)'); await p.waitForSelector('.read'); assert.match(await text(p, '.read'), /MONSTER: add as watched/); await p.goBack(); await p.waitForTimeout(900);
  assert.ok(!(await p.evaluate(() => __m)).includes('go')); await p.tap('.item'); await p.waitForTimeout(400); assert.ok((await p.evaluate(() => __m)).includes('go'));
  await p.tap('#head [data-set]'); await p.waitForTimeout(500); assert.match(await text(p, '.menu'), /12 to go/); await p.goBack(); await p.waitForTimeout(400);
  // another person starts with nothing
  await p.evaluate(() => fetch('/call', { method: 'POST', body: JSON.stringify(['people', { act: 'add', name: 'Kai' }]) })); await p.reload(); await p.waitForSelector('.menu'); await shot(p, 'phone-13-who'); await p.tap('.item:nth-child(2)'); await p.waitForTimeout(1500); await p.tap('#tabs [data-go=mylist]'); await p.waitForTimeout(600); assert.equal(await p.$$eval('.card', x => x.length), 0);
  s2.kill();
  }
  await b.close();
  assert.deepEqual(errors, []); console.log('app screens passed'); process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
