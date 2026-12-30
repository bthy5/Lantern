// Lantern's screens. What they show comes from call() (lantern_app.py). LanternNative is the Android side, or web/web.js in a browser.
'use strict';
(() => {
const N = window.LanternNative, $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
const WEB = !!(N && N.web), DROID = !!N && !WEB;       // the browser version; the Android app
const waiting = new Map();
let ticket = 0;
const call = (method, args = {}) => new Promise((yes, no) => {
  const done = r => 'error' in r ? no(new Error(r.error)) : yes(r.ok);
  if (!N) return fetch('/call', { method: 'POST', body: JSON.stringify([method, args]) }).then(r => r.json()).then(done, no);
  const id = ++ticket;
  waiting.set(id, done);
  N.call(id, method, JSON.stringify(args));
});
window.__done = (id, text) => { const f = waiting.get(id); waiting.delete(id); if (f) f(JSON.parse(text)); };
const esc = t => String(t ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const ico = n => n ? `<svg><use href="#i-${n}"/></svg>` : '';
const sleep = ms => new Promise(r => setTimeout(r, ms));

let boot, TV = false, turn = 0;
let DESK = false, keyed = false;       // the big look at a desk: with a mouse, or for now with the arrow keys
const S = { section: 'home', choice: {}, items: [], next: 0, rows: [], day: 0, when: 0, group: '', query: '', page: 1, busy: false };
const RAIL = [['home', 'Home', 'home'], ['foryou', 'For you', 'spark'], ['season', 'This season', 'leaf'], ['categories', 'Categories', 'tiles'], ['calendar', 'Calendar', 'calendar'], ['mylist', 'My list', 'bookmark'], ['watched', 'Watched', 'check'], ['search', 'Search', 'search']];
const NAME = Object.fromEntries(RAIL.map(r => [r[0], r[1]]));
const TABS = [['home', 'Home', 'home', ['home']], ['foryou', 'For you', 'spark', ['foryou']], ['season', 'Browse', 'compass', ['season', 'categories', 'calendar']], ['search', 'Search', 'search', ['search']], ['mylist', 'Library', 'bookmark', ['mylist', 'watched']]];
const RATED = ['heart', 'up', 'level', 'down', 'minus'], GROUPS = { Worlds: '#1f4e5a', Action: '#7a3524', 'Feel-good': '#52602a', Dark: '#4a2f52', 'Made for': '#35424f', 'Adults only': '#5a2438' };
const app = $('#app'), main = $('#main'), head = $('#head'), body = $('#body'), layers = $('#layers');

function toast(text, ms = 3200) { const t = $('#toast'); t.textContent = text; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), ms); }
toast.off = () => $('#toast').classList.remove('on');
const trouble = e => { console.error(e); toast(e.message); };

// ---------- pieces ----------
const meta = c => `<div class="meta dot">${[...c.meta, c.voice].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join('')}</div>`;
const picture = src => src ? `<img src="${esc(src)}" loading="lazy" decoding="async" alt="" class="art-">` : '';
document.addEventListener('load', e => { if (e.target.classList && e.target.classList.contains('art-')) e.target.classList.add('in'); }, true);
document.addEventListener('error', e => { if (e.target.classList && e.target.classList.contains('art-')) e.target.remove(); }, true);
const card = (c, wide, row = '') => `<button class="card${wide ? ' wide' : ''}" data-f data-id="${c.id}" data-kind="${row}" aria-label="${esc(c.name)}"><div class="pic">${picture(wide ? c.back || c.poster : TV ? c.poster : c.small)}
  ${c.dub ? `<span class="tag ${c.dub.toLowerCase()}">${c.dub}</span>` : ''}${c.watched && S.section !== 'watched' ? `<span class="mark">${ico('check')}</span>` : c.saved && S.section !== 'mylist' ? `<span class="mark">${ico('bookmarked')}</span>` : ''}
  ${wide ? `<div class="over"><div class="name">${esc(c.name)}</div><div class="badge ell">${esc(c.badge)}</div>${c.bar ? `<span class="bar"><i style="width:${c.bar * 100}%"></i></span>` : ''}</div>` : c.badge ? `<div class="over"><div class="badge ell">${esc(c.badge)}</div></div>` : ''}</div>
  ${DESK ? quick(c) : ''}${wide ? '' : `<div class="name">${esc(c.name)}</div>${c.fits ? `<div class="fits ell">${esc(c.fits)}</div>` : ''}`}</button>`;
/** With a mouse: what a title is most used for, on its picture. */
const quick = c => `<span class="quick">${[['watch', 'play', 'Watch'], ['save', c.saved ? 'bookmarked' : 'bookmark', c.saved ? 'Remove from my list' : 'Add to my list'], ['more', 'dots', 'More']].map(([k, i, t]) => `<span data-q="${k}" title="${t}">${ico(i)}</span>`).join('')}</span>`;
const cards = {};
const note = list => { for (const c of list) cards[c.id] = c; return list; };
const chip = (text, icon, act, on) => `<button class="chip${on ? ' on' : ''}" data-f data-act="${esc(act)}">${ico(icon)}${esc(text)}</button>`;
const leaving = () => TV && !WEB ? '' : `<button class="leave" aria-label="Back">${ico('back')}</button>`;
const wait = '<div class="wait"><svg><use href="#i-lantern"/></svg></div>';
const message = text => `<div class="msg">${ico('lantern')}${esc(text)}</div>`;

// ---------- layers: title pages, menus ----------
const top = () => layers.lastElementChild || app;
function layer(html, kind) {
  const l = document.createElement('div');
  l.className = 'layer ' + kind;
  l.innerHTML = html;
  l.before_ = document.activeElement;
  layers.append(l);
  level();
  return l;
}
function shut(l) {
  if (!l.isConnected) return;
  l.remove();
  level();
  if (l.gone) l.gone();
  if (TV && l.before_ && l.before_.isConnected) light(l.before_);
}
function back() {
  const l = layers.lastElementChild;
  if (l) { shut(l); return true; }
  if (DESK) { document.activeElement.blur(); return true; }
  if (TV) {
    if (S.section === 'categories' && S.choice.cats && S.choice.cats.length) { go('categories'); return true; }
    if (!$('#rail').contains(document.activeElement)) { light($('#rail .on') || $('#rail button')); return true; }
    return false;
  }
  if (S.section === 'categories' && S.choice.cats && S.choice.cats.length) { go('categories'); return true; }
  if (S.section !== 'home') { go('home'); return true; }
  return false;
}
window.__back = back;

/** A menu. rows: {label, note, icon, value, on, dot}. Resolves to the row picked, or -1. handler(i) may return new rows to stay open. */
function menu(title, rows, { sub = '', img = '', pos = 0, handler } = {}) {
  return new Promise(yes => {
    let out = -1;
    const l = layer(`<div class="menu" role="dialog" aria-label="${esc(title)}"><header>${img ? `<img src="${esc(img)}" alt="">` : ''}<div><h2>${esc(title)}</h2>${sub ? `<p>${esc(sub)}</p>` : ''}</div></header><div class="items"></div></div>`, 'shade');
    const list = $('.items', l);
    const draw = rows => { list.innerHTML = rows.map((r, i) => `<button class="item" data-f data-i="${i}">${r.dot ? `<span class="dotc" style="background:${esc(r.dot)}">${esc(r.label[0])}</span>` : ico(r.icon)}<span class="txt"><span class="ell" style="display:block">${esc(r.label)}</span>${r.note ? `<small class="ell">${esc(r.note)}</small>` : ''}</span>${r.on ? `<span class="val">${ico('check')}</span>` : r.value ? `<span class="val">${esc(r.value)}</span>` : ''}</button>`).join(''); };
    draw(rows);
    l.gone = () => yes(out);
    l.onclick = async e => {
      const b = e.target.closest('.item');
      if (!b) { if (!e.target.closest('.menu')) back(); return; }
      const i = +b.dataset.i;
      if (handler) {
        const more = await handler(i);
        if (more) { const y = list.scrollTop; draw(more); list.scrollTop = y; if (TV) light(list.children[Math.min(i, more.length - 1)]); return; }
      }
      out = i;
      close(l);
    };
    place(l);
    if (TV) light(list.children[Math.max(0, pos)] || list.firstElementChild);
    else if (DESK) (list.children[Math.max(0, pos)] || l).scrollIntoView({ block: 'nearest' });
  });
}
/** With a mouse, a menu opens next to what was pressed. Without that, in the middle. */
let spot = null;
function place(l) {
  const m = $('.menu', l);
  if (!DESK) return;
  if (!spot || m.classList.contains('big')) return l.classList.add('mid');
  l.classList.add('pop');
  const w = m.offsetWidth, h = m.offsetHeight, gap = 12;
  m.style.left = Math.max(gap, Math.min(spot.x, innerWidth - w - gap)) + 'px';
  const under = spot.y + h + gap <= innerHeight, over = (spot.top ?? spot.y) - h >= gap;
  m.style.top = (under ? spot.y : over ? (spot.top ?? spot.y) - h : Math.max(gap, innerHeight - h - gap)) + 'px';
}
const close = shut;
/** Keeps one step of browser history for each layer, so that going back closes the top one. A layer that takes the place of another changes nothing.
    In a browser there is one more for each page that was left for another. */
const trail = [];
let deep = 0, moving = false, due = 0;
function level() {
  if (TV && !WEB || due) return;
  due = setTimeout(() => {
    due = 0;
    if (moving) return;
    const want = layers.children.length + trail.length;
    for (; deep < want; deep++) history.pushState({}, '');
    if (deep > want) { moving = true; history.go(want - deep); deep = want; }
  }, 0);
}
addEventListener('popstate', () => {
  if (moving) { moving = false; return level(); }
  deep = Math.max(0, deep - 1);
  const l = layers.lastElementChild;
  if (l) shut(l);
  else if (trail.length) { const t = trail.pop(); S.query = t.query; go(t.section, t.choice, { back: t }); }
});
const ask = (c, sub, rows) => menu(c.name, rows, { sub, img: c.small || c.poster });
function words(title, value = '', kind = 'text', { icon = '', note: about = '', holds = '', done = 'Save', most = 30 } = {}) {      // asks for a name or a number
  return new Promise(yes => {
    let out = null;
    const l = layer(`<form class="menu${icon ? ' big' : ''}"><header><div><h2>${esc(title)}</h2>${about ? `<p>${esc(about)}</p>` : ''}</div></header><div class="ask">${icon ? ico(icon) : ''}<input data-f placeholder="${esc(holds)}" value="${esc(value)}" ${kind === 'number' ? 'type="number" inputmode="numeric" min="0"' : `type="text" maxlength="${most}"`} enterkeyhint="done"></div><div class="ends"><button type="button" class="btn" data-f>Cancel</button><button class="btn" data-f>${done}</button></div></form>`, 'shade');
    l.gone = () => { if (N && N.typing) N.typing(false); yes(out); };
    $('form', l).onsubmit = e => { e.preventDefault(); out = $('input', l).value; close(l); };
    $('[type=button]', l).onclick = () => close(l);
    if (DESK) l.classList.add('mid');
    const i = $('input', l);
    if (N && N.typing) { i.onfocus = () => N.typing(true); i.onblur = () => N.typing(false); }
    i.focus(); i.select();
  });
}

// ---------- the frame ----------
function frame() {
  $('#rail').innerHTML = `<div class="brand">${ico('lantern')}Lantern</div>` + RAIL.map(([k, n, i]) => `<button data-f data-go="${k}" class="${k === S.section ? 'on' : ''}">${ico(i)}${n}</button>`).join('') + `<button class="set" data-set>${ico('gear')}Settings</button><div class="hint">${WEB ? '' : `<span>${ico('gear')}Left: Settings</span>`}<span>${ico('dots')}${WEB && N.isDesk() ? 'Right-click: more' : 'Hold OK: more'}</span></div>`;
  $('#tabs').innerHTML = TABS.map(([k, n, i, all]) => `<button data-go="${k}" class="${all.includes(S.section) ? 'on' : ''}"><span>${ico(i)}</span>${n}</button>`).join('');
}
const title = () => S.section === 'categories' && S.choice.cats && S.choice.cats.length ? S.choice.cats.join('  +  ') : S.section === 'season' ? S.season || 'This season' : NAME[S.section];
function heading() {
  const c = S.told, cats = S.section === 'categories' && !(S.choice.cats || []).length, chips = [], phoneTab = TABS.find(t => t[3].includes(S.section));
  if (S.section === 'calendar') (S.days || []).forEach((d, i) => chips.push(chip(d, '', 'day:' + i, i === S.day)));
  else if (cats) ['', ...Object.keys(GROUPS)].filter(g => g !== 'Adults only' || boot.settings.adult === 'true').forEach(g => chips.push(chip(g || 'All', '', 'group:' + g, g === S.group)));
  else if (S.section !== 'search' || S.query || (S.choice.cats || []).length) {
    if ((S.section === 'watched' || S.section === 'foryou') && !boot.connected.length) chips.push(chip('Accounts', 'link', 'accounts'));
    if (S.section === 'home' && fresh_.got) chips.push(chip(`Update to ${fresh_.got.version}`, 'refresh', 'update', true));
    if (S.section === 'home' || S.section === 'foryou') chips.push(chip('Surprise me', 'dice', 'surprise'));
    if (S.section === 'watched') chips.push(chip('Your year', 'star', 'year'));
    chips.push(chip('Filter', 'filter', 'filter', c && c.tokens.length), chip(c ? c.sort : 'Sort', 'sort', 'sort'));
    if (S.section === 'season') chips.push(chip(S.season || 'Season', 'leaf', 'season'));
    if (c) c.tokens.forEach((t, i) => chips.push(chip(t[2], 'close', 'drop:' + i, true)));
    if (c && c.tokens.length > 1) chips.push(chip('Clear all', 'refresh', 'clear'));
  }
  const seg = !TV && phoneTab[3].length > 1 && !(S.choice.cats || []).length ? `<div class="seg">${phoneTab[3].map(k => `<button data-go="${k}" class="${k === S.section ? 'on' : ''}">${{ season: 'Seasons', categories: 'Categories', calendar: 'Calendar', mylist: 'My list', watched: 'Watched' }[k]}</button>`).join('')}</div>` : '';
  const n = S.items.length, count = cats || S.section === 'search' ? '' : n ? `${n}${S.next ? '+' : ''} title${n === 1 && !S.next ? '' : 's'}` : '';
  const old = !DESK && document.activeElement && head.contains(document.activeElement) ? document.activeElement.dataset.act : null;
  if (TV && S.section === 'search') { head.innerHTML = `<div class="top"><h1>Search</h1></div>`; return $('#gotchips') && ($('#gotchips').innerHTML = chips.join('')); }
  head.innerHTML = `<div class="top"><h1 class="ell${seg || !TV && S.section === 'search' ? ' unseen' : ''}">${esc(seg ? phoneTab[1] : title())}</h1><span class="count">${count}</span>${seg}${S.section === 'search' ? `<div class="ask">${ico('spark')}<input id="q" type="search" placeholder="A title, or describe it" value="${esc(S.query)}" enterkeyhint="search" autocomplete="off">${N && N.voice ? `<button class="round" data-voice aria-label="Speak">${ico('mic')}</button>` : ''}</div>` : ''}${TV ? '' : `<button class="round" data-set aria-label="Settings">${ico('gear')}</button>`}</div><div class="chips" data-row>${chips.join('')}</div>`;
  if (old && TV) { const b = $$('.chip', head).find(x => x.dataset.act === old) || $('.chip', head); if (b) light(b); }
  const q = $('#q');
  if (q && !DESK) q.oninput = () => search(q.value);
}

async function go(section, choice = {}, opts = {}) {
  const mine = ++turn;
  while (DESK && layers.lastElementChild) shut(layers.lastElementChild);
  if (WEB && !app.hidden && S.told_ && !opts.keep && !opts.back && JSON.stringify([section, choice.cats || []]) !== JSON.stringify([S.section, S.choice.cats || []])) trail.push({ section: S.section, choice: S.choice, query: S.query, day: S.day, when: S.when, group: S.group, y: main.scrollTop });
  S.told_ = true;
  Object.assign(S, { section, choice, items: [], next: 0, rows: [], day: 0, when: 0, page: 1, told: null, days: null, season: '', busy: true, group: opts.keep ? S.group : '' }, opts.back ? { day: opts.back.day, when: opts.back.when, group: opts.back.group } : {});
  if (WEB) level();
  app.className = `${TV ? 'tv' : 'phone'} ${section === 'search' ? 'searching' : ''} ${section === 'home' && TV ? 'home' : ''} size-${boot.settings.size}`;
  app.dataset.section = section;
  frame();
  heading();
  head.classList.remove('away'); body.onscroll = null; main.scrollTop = 0; body.scrollTop = 0; $('#hero').innerHTML = '';
  if (DESK) $('#q').value = section === 'search' ? S.query : '';
  if (section === 'search') return searchPage(opts.typed);
  const old = WEB && pages.get(pageKey());
  if (old) taken(old, true, mine); else body.innerHTML = wait;
  if (section === 'categories' && !(choice.cats || []).length) await categories(mine);
  else await load(mine, !old, old);
  if (opts.back && mine === turn) main.scrollTop = opts.back.y;
}

const pages = new Map(), pageKey = () => JSON.stringify([boot.person.id, S.section, S.choice, S.when, S.day]), looks = p => JSON.stringify([p.message, p.items.map(c => [c.id, c.badge, c.dub, c.watched, c.saved, c.name])]);       // in a browser: what a page showed before is there at once, and is then looked up again
async function load(mine, focus, old) {
  try {
    const at = S.page === 1 && WEB ? pageKey() : '', p = await call('page', { section: S.section, choice_: S.choice, page: S.page, when: S.when, day: S.day });
    if (at) { pages.delete(at); pages.set(at, p); if (pages.size > 24) pages.delete(pages.keys().next().value); }
    if (mine !== turn) return;
    if (old && looks(old) === looks(p)) { if (S.section === 'home') freshHome(mine); return; }
    taken(p, focus, mine);
  } catch (e) {
    if (mine !== turn) return;
    S.busy = false;
    if (S.page === 1 && !old) { body.innerHTML = message(e.message) + `<div class="retry">${chip('Try again', 'refresh', 'retry')}</div>`; if (TV && focus) light($('#rail .on')); } else trouble(e);
  }
}
function taken(p, focus, mine) {
    if (S.page === 1) S.items = [];
    const have = new Set(S.items.map(c => c.id)), fresh = note(p.items).filter(c => !have.has(c.id)), first = S.page === 1;
    S.items.push(...fresh);
    Object.assign(S, { told: p.choice, choice: structuredClone(p.choice.d), next: p.next, days: p.days, season: p.season || S.season, seasons: p.seasons, busy: false });
    if (first) S.rows = p.rows || [];
    S.rows.forEach(r => note(r.items));
    heading();
    if (first) { draw(p.message, focus); if (S.items.length) console.log(`shown ${S.section} ${S.items.length}`); }
    else { $('#trend, .grid', body).insertAdjacentHTML('beforeend', fresh.map(c => card(c)).join('')); $$('.more', body).forEach(x => x.remove()); }
    if (first && S.section === 'home') freshHome(mine);
    if (first && S.section === 'foryou') call('foryou').then(async more => { if (more && mine === turn) { const p = await call('page', { section: 'foryou', choice_: S.choice }); if (mine === turn) added(p.items, p.message); } }).catch(e => S.items.length || trouble(e));
}
function added(items, text) {       // For you: new picks go after the ones on screen
  const have = new Set(S.items.map(c => c.id)), more = note(items).filter(c => !have.has(c.id));
  const empty = !S.items.length;
  S.items.push(...more);
  if (empty) return draw(text, true);
  $('.grid', body).insertAdjacentHTML('beforeend', more.map(c => card(c)).join(''));
  heading();
}
const both = c => `--p:url('${esc(c.poster)}');--b:url('${esc(c.back || c.poster)}')`;       // the upright picture, and the wide one for a wide screen
const rowHtml = r => `<section class="row"><h3>${esc(r.name)}</h3><div class="line" data-row>${r.items.map(c => card(c, true, r.key)).join('')}</div></section>`;
function draw(text, focus) {
  if (S.section === 'home') {
    const trending = S.items.length ? `<section class="row"><h3>${S.told.tokens.length || S.told.d.sort !== 'TRENDING_DESC' ? esc(S.told.sort) : 'Trending'}</h3><div class="${TV && !DESK ? 'line' : 'grid'}" ${TV && !DESK ? 'data-row' : ''} id="trend">${S.items.map(c => card(c)).join('')}</div></section>` : message(text);
    const lead = !TV && (S.rows[0] ? S.rows[0].items[0] : S.items[0]);
    body.innerHTML = (DESK && S.items.length ? '<section id="feature"></section>' : '') + (lead ? `<div class="front" style="${both(lead)}" data-lead="${lead.id}"><div><h2>${esc(lead.name)}</h2>${lead.badge ? `<div class="meta">${esc(lead.badge)}</div>` : meta(lead)}<div class="btns"><button class="btn main" data-play="${lead.id}">${ico('play')}${S.rows[0] && S.rows[0].key === 'continue' ? 'Continue' : 'Watch'}</button><button class="btn" data-open="${lead.id}">Details</button></div></div></div>` : '') + S.rows.map(rowHtml).join('') + trending;
    if (DESK) feature(S.feat || 0);
  } else body.innerHTML = S.items.length ? `<div class="grid">${S.items.map(c => card(c)).join('')}</div>` : message(text);
  if (focus && TV) light($('.card', body) || $('.chip', head) || $('#rail .on'));
}
/** At a desk, the top of Home: a few titles in turn, with buttons, instead of the one that is lit. */
function feature(i) {
  const box = $('#feature'), some = S.items.filter(c => !c.watched && c.back).slice(0, 6), all = some.length ? some : S.items.slice(0, 6);
  if (!box || !all.length) return;
  S.feat = (i + all.length) % all.length;
  const c = all[S.feat];
  box.innerHTML = `<div class="art" style="background-image:url('${esc(c.back || c.poster)}')"></div><div class="words"><h2>${esc(c.name)}</h2>${meta(c)}<div class="gen dot">${c.genres.map(g => `<span>${esc(g)}</span>`).join('')}</div><p>${esc([c.why, c.plot].filter(Boolean).join(' '))}</p><div class="btns"><button class="btn main" data-f data-play="${c.id}">${ico('play')}Watch</button><button class="btn" data-f data-open="${c.id}">Details</button><button class="btn" data-f data-keep="${c.id}">${ico(c.saved ? 'bookmarked' : 'bookmark')}${c.saved ? 'In my list' : 'My list'}</button></div></div>
    <div class="turns"><button data-feat="${S.feat - 1}" aria-label="Previous">${ico('back')}</button>${all.map((x, n) => `<button data-feat="${n}" class="dot-${n === S.feat ? ' on' : ''}" aria-label="${esc(x.name)}" title="${esc(x.name)}"></button>`).join('')}<button data-feat="${S.feat + 1}" class="next" aria-label="Next">${ico('back')}</button></div>`;
}
async function freshHome(mine) {
  try {
    const rows = await call('home');
    if (mine !== turn || S.told.tokens.some(t => t[0] !== 'voice' && t[0] !== 'unseen')) return;
    const shape = rs => JSON.stringify(rs.map(r => [r.key, r.items.map(c => [c.id, c.badge])]));
    if (shape(rows) === shape(S.rows)) return;
    const f = document.activeElement, was = f && body.contains(f) ? [f.dataset.kind, f.dataset.id] : null;
    rows.forEach(r => note(r.items));
    S.rows = rows;
    const y = main.scrollTop;
    draw('', false);
    main.scrollTop = y;
    if (TV && was) light($$('.card', body).find(c => c.dataset.kind === was[0] && c.dataset.id === was[1]) || $('.card', body), true);
  } catch (e) { console.warn(e.message); }
}
const nearEnd = () => { if (S.next && !S.busy && !['search', 'categories'].includes(S.section) || S.section === 'categories' && S.next && !S.busy) { S.busy = true; S.page = S.next; if (!TV || DESK) body.insertAdjacentHTML('beforeend', `<div class="more">${wait}</div>`); load(turn, false).then(() => $$('.more', body).forEach(x => x.remove())); } };
let seenAt = 0;
main.addEventListener('scroll', () => {     // the heading makes room while going down, and is back as soon as you go up
  if (TV) return;
  const y = main.scrollTop, d = y - seenAt;
  if (Math.abs(d) < 8 && y > 8) return;
  seenAt = y;
  head.classList.toggle('away', d > 0 && y > 90 && !(document.activeElement && document.activeElement.id === 'q' && !S.items.length && !S.query));
}, { passive: true });
main.addEventListener('scroll', () => { if ((!TV || DESK) && main.scrollTop + main.clientHeight > main.scrollHeight - 1400) nearEnd(); }, { passive: true });

let cats;
async function categories(mine) {
  try { cats = await call('categories'); } catch (e) { return trouble(e); }
  if (mine !== turn) return;
  S.busy = false;
  tiles(true);
}
function tiles(focus) {
  heading();
  body.innerHTML = `<div class="tiles">${cats.filter(c => !S.group || c.group === S.group).map(c => `<button class="tile" data-f data-cat="${esc(c.name)}" style="--c:${GROUPS[c.group]}">${c.back ? `<span class="art" style="background-image:url('${esc(c.back)}')"></span>` : ''}<b>${esc(c.name)}</b></button>`).join('')}</div>`;
  if (focus && TV) light($('.tile', body));
}

// ---------- filters ----------
const again = async () => { const mine = ++turn; S.page = 1; S.busy = true; if (S.section === 'search') return search(S.query, true); await load(mine, false); };
async function act(a) {
  const [what, x] = [a.split(':')[0], a.slice(a.indexOf(':') + 1)];
  if (what === 'retry') return go(S.section, S.choice, { keep: true });
  if (what === 'day') { S.day = +x; return again(); }
  if (what === 'group') { S.group = x; return tiles(false); }
  if (what === 'surprise') return surprise();
  if (what === 'year') return yearPage();
  if (what === 'accounts') return connect();
  if (what === 'settings') return settings();
  if (what === 'update') return offer(true);
  if (what === 'filter') return filters();
  if (what === 'drop') { const [k, v] = S.told.tokens[+x]; S.choice[k] = Array.isArray(S.choice[k]) && ['cats', 'type'].includes(k) ? S.choice[k].filter(y => y !== v) : null; if (S.section === 'categories' && k === 'cats' && !S.choice.cats.length) return go('categories'); return again(); }
  if (what === 'clear') { for (const k in S.choice) if (k !== 'sort') S.choice[k] = Array.isArray(S.choice[k]) && ['cats', 'type'].includes(k) ? [] : null; if (S.section === 'categories') return go('categories'); return again(); }
  if (what === 'season') { const i = await menu('Season', S.seasons.map(([n, t]) => ({ label: t, icon: 'leaf', on: n === S.when })), { pos: S.seasons.findIndex(s => s[0] === S.when) }); if (i >= 0) { S.when = S.seasons[i][0]; again(); } return; }
  if (what === 'sort') { const k = (await call('filters', { section: S.section, choice_: S.choice }))[0]; const i = await menu('Sort by', k.options.map(o => ({ label: o.name, on: o.on })), { pos: k.options.findIndex(o => o.on) }); if (i >= 0) { S.choice.sort = k.options[i].value; again(); } }
}
async function filters() {
  const all = async () => { const k = await call('filters', { section: S.section, choice_: S.choice }); return TV ? k : [...k.filter(x => x.kind !== 'cats'), ...k.filter(x => x.kind === 'cats')]; };     // the long one last on a phone
  let kinds = await all(), at = 0;
  const l = layer(`<div class="menu filter" role="dialog" aria-label="Filter"><header><h2>Filter and sort</h2><span></span></header>${TV ? '<div class="panes"><div class="kinds"></div><div class="opts"></div></div>' : '<div class="items"></div>'}<div class="ends"><button class="btn" data-f data-end="clear">Clear all</button><button class="btn ${TV ? '' : 'main'}" data-f data-end="done">Done</button></div></div>`, 'shade');
  const count = () => { $('header span', l).textContent = S.items.length ? `${S.items.length}${S.next ? '+' : ''} titles` : 'Nothing fits'; if (!TV) $('[data-end=done]', l).textContent = S.items.length ? `Show ${S.items.length}${S.next ? '+' : ''} titles` : 'Nothing fits'; };
  const options = () => { $('.opts', l).innerHTML = kinds[at].options.map((o, i) => `<button class="item" data-f data-k="${at}" data-o="${i}"><span class="txt">${esc(o.name)}</span><span class="val">${o.on ? ico('check') : esc(o.note)}</span></button>`).join(''); };
  const paint = () => {
    if (TV) $('.kinds', l).innerHTML = kinds.map((k, i) => `<button class="item${k.on ? ' set' : ''}${i === at ? ' here' : ''}" data-f data-kind="${i}">${ico(k.icon)}<span class="txt">${esc(k.name)}<small class="ell">${esc(k.text)}</small></span></button>`).join('');
    else $('.items', l).innerHTML = kinds.map((k, n) => `<h4>${esc(k.name)}</h4><div class="wrap">${k.options.map((o, i) => `<button class="chip${o.on ? ' on' : ''}" data-k="${n}" data-o="${i}">${esc(o.name)}</button>`).join('')}</div>`).join('');
    if (TV) options();
    count();
  };
  l.at = i => { if (i !== at) { at = i; $$('.kinds .item', l).forEach((b, n) => b.classList.toggle('here', n === at)); options(); } };
  paint();
  place(l);
  let t;
  const changed = async () => {
    kinds = await all();
    const f = document.activeElement, sel = f && f.dataset.o !== undefined ? `[data-o="${f.dataset.o}"]` : null, y = TV ? $('.opts', l).scrollTop : $('.items', l).scrollTop;
    paint();
    (TV ? $('.opts', l) : $('.items', l)).scrollTop = y;
    if (TV && sel) light($('.opts ' + sel, l));
    clearTimeout(t);
    t = setTimeout(async () => { await again(); if (l.isConnected) count(); }, 350);
  };
  l.onclick = e => {
    const o = e.target.closest('[data-o]'), k = e.target.closest('[data-kind]'), end = e.target.closest('[data-end]');
    if (o) {
      const kind = kinds[+o.dataset.k], v = kind.options[+o.dataset.o].value;
      if (kind.many) S.choice[kind.kind] = kind.options.filter((x, i) => i === +o.dataset.o ? !x.on : x.on).map(x => x.value);
      else S.choice[kind.kind] = v;
      return changed();
    }
    if (k && TV) { l.at(+k.dataset.kind); return light($('.opts .item', l)); }
    if (end && end.dataset.end === 'clear') { for (const k in S.choice) S.choice[k] = ['cats', 'type'].includes(k) ? [] : null; delete S.choice.sort; return changed(); }
    if (end || !e.target.closest('.menu')) close(l);
  };
  if (TV) light($('.kinds .item', l));
}

// ---------- search ----------
/** One box for everything: a title, a kind, or a sentence about what happens in it. Below it, things to start from. */
let hub = null, shown_ = 0;
const hint = () => { const all = (hub && hub.ideas || []).concat(['Death Note', 'a guy writes names in a notebook', 'like Naruto but shorter']); return all[shown_ % all.length]; };
function searchPage(typed) {
  S.busy = false;
  body.innerHTML = `${TV && !DESK ? `<div class="askline" data-row><button class="ask" data-f data-ask aria-label="Search">${ico('spark')}<span id="typed"></span></button>${N && N.voice ? `<button class="say" data-f data-voice>${ico('mic')}Speak</button>` : ''}</div>` : ''}<div class="heard" id="heard"></div>${TV ? '<div class="chips" data-row id="gotchips"></div>' : ''}<div class="start" id="start"></div><div class="grid" id="got"></div><div id="more"></div>`;
  if (DESK && !typed) $('#q').focus();
  else if (TV) light($('.ask', body));
  search(S.query, !typed);
  start();
}
async function start() {
  const mine = turn;
  try { hub = await call('discover'); if (S.section === 'search') starting(); const more = await call('discover', { fresh: true }); if (more) { hub = more; if (S.section === 'search' && mine <= turn) starting(); } } catch (e) { console.warn(e.message); if (!hub) { hub = { rows: [], ideas: [], cats: [], recent: [] }; starting(); } }
}
function starting() {
  const box = $('#start');
  if (!box || !hub) return;
  const f = document.activeElement, was = f && box.contains(f) ? f.dataset.try || f.dataset.pick || f.dataset.id : null, on = S.choice.cats || [];
  hub.rows.forEach(r => note(r.items));
  const chips = (name, list, one) => list.length ? `<section class="row"><h3>${name}</h3><div class="line chipline" data-row>${list.map(one).join('')}</div></section>` : '';
  box.innerHTML = chips('Ask for anything', hub.ideas, x => `<button class="idea" data-f data-try="${esc(x)}">${ico('spark')}${esc(x)}</button>`) +
    chips('Or pick a category', hub.cats, x => `<button class="idea small${on.includes(x) ? ' on' : ''}" data-f data-pick="${esc(x)}">${esc(x)}</button>`) +
    chips('Lately', boot.fresh ? [] : boot.recent.slice(0, 6), x => `<button class="idea small" data-f data-try="${esc(x)}">${ico('clock')}${esc(x)}</button>`) +
    (hub.rows.length ? hub.rows.map(r => `<section class="row"><h3>${esc(r.name)}</h3><div class="line" data-row>${r.items.map(c => card(c)).join('')}</div></section>`).join('') : wait);
  if (was && TV) light($$('[data-f]', box).find(b => (b.dataset.try || b.dataset.pick || b.dataset.id) === was), true);
  asking();
}
/** What the box says, and whether the page shows results or things to start from. */
function asking() {
  const asked = !!(S.query.trim() || (S.choice.cats || []).length), t = $('#typed'), q = $('#q');
  if (t) { t.textContent = S.query || `Try “${hint()}”`; t.className = S.query ? '' : 'ph'; }
  if (q) q.placeholder = innerWidth > 480 ? `A title, or describe it: “${hint()}”` : 'A title, or describe it';
  if ($('#start')) { $('#start').hidden = asked; $('#got').hidden = !asked; $('#more').hidden = !asked; }
}
/** On a TV the box opens the keyboard. */
async function prompt_() {
  if (DESK) return $('#q').focus();
  const said = await words('What are you looking for?', S.query, 'text', { icon: 'spark', note: 'A title, a category, or describe it: what happens, the mood, how long, “like” another one', holds: hint(), done: 'Search', most: 120 });
  if (said === null) return;
  await search(said.trim(), true);
  if (said.trim()) { remember(); light($('#got .card') || $('.ask', body)); }
}
const remember = () => S.query.trim().length > 2 && call('remember', { text: S.query }).then(r => { boot.recent = r; boot.fresh = false; }).catch(() => 0);
async function search(q, now) {
  S.query = q;
  const mine = ++turn, cats_ = (S.choice.cats || []).length;
  asking();
  if (!q.trim() && !cats_) { S.items = []; $('#heard').innerHTML = ''; $('#got').innerHTML = ''; $('#more').innerHTML = ''; return TV ? heading() : refreshChips(); }
  for (const online of now ? [true] : [false, true]) {
    if (!now) await sleep(online ? 800 : 90);
    if (mine !== turn) return;
    if (online) $('#heard').innerHTML = `<span class="think">${ico('spark')}Looking</span>`;
    let r;
    try { r = await call('search', { text: q, choice_: S.choice, online }); } catch (e) { return trouble(e); }
    if (mine !== turn || S.section !== 'search') return;
    S.items = note(r.items); S.told = r.choice; S.choice = r.choice.d;
    $('#heard').innerHTML = r.heard.length ? `<b>Looking for</b>${r.heard.map(x => `<span>${esc(x)}</span>`).join('')}` : '';
    const chips = $('.chips', TV ? body : head), had = !!(chips && chips.children.length);
    if (!had || online) TV ? heading() : refreshChips();
    const g = $('#got'), f = document.activeElement, i = g.contains(f) ? $$('.card', g).indexOf(f) : -1;
    g.innerHTML = r.items.map(c => card(c)).join('') || (r.message ? message(r.message) : '');
    if (r.more) note(r.more.items);
    $('#more').innerHTML = r.more && r.more.items.length ? `<section class="row"><h3>${esc(r.more.name)}</h3><div class="line" data-row>${r.more.items.map(c => card(c)).join('')}</div></section>` : '';
    if (i >= 0 && TV) light($$('.card', g)[i] || $('.card', g) || $('.ask', body));
  }
}
async function pickCat(name) {
  const on = S.choice.cats || [];
  S.choice.cats = on.includes(name) ? on.filter(x => x !== name) : [...on, name];
  await search(S.query, true);
  if (TV) light($('#got .card') || $('.ask', body));
}
function refreshChips() {       // on a phone the text box must keep its focus
  const c = S.told, chips = c && (S.query || (S.choice.cats || []).length) ? [chip('Filter', 'filter', 'filter', c.tokens.length), chip(c.sort, 'sort', 'sort'), ...c.tokens.map((t, i) => chip(t[2], 'close', 'drop:' + i, true))] : [];
  $('.chips', head).innerHTML = chips.join('');
}
window.__voice = said => { if (!said) return; if (S.section !== 'search') return; const q = $('#q'); if (q) q.value = said; search(said, true).then(() => { remember(); const c = $('#got .card'); if (TV && c) light(c); }); };

// ---------- one title ----------
async function open(id, { surprised } = {}) {
  if (!cards[id]) try { note([await call('title', { id })]); } catch (e) { return trouble(e); }
  let c = cards[id], again = false, tab = 0;
  const l = layer('', 'title');
  const paint = () => {
    const f = document.activeElement && l.contains(document.activeElement) ? document.activeElement.dataset.do : null;
    const watch = c.next && c.next > 1 ? `Watch episode ${c.next}` : 'Watch', mine = c.links;
    $('.words', l).innerHTML = `<h2>${esc(c.name)}</h2>${c.other && c.other.length ? `<div class="other dot">${c.other.map(x => `<span>${esc(x)}</span>`).join('')}</div>` : ''}${meta({ ...c, meta: [...c.meta, c.voice], voice: c.studio })}<div class="gen dot">${c.genres.map(g => `<span>${esc(g)}</span>`).join('')}</div>
      <p class="shut">${esc([c.why, c.plot].filter(Boolean).join('\n')).replace(/\n/g, '<br>')}</p><div class="state">${c.state ? ico(c.watched ? 'check' : c.seen ? 'eye' : 'clock') + `<span>${esc(c.state)}</span>` : ''}</div>`;
    const btn = (k, t, i, on, m) => `<button class="btn${on ? ' on' : ''}${m ? ' main' : ''}" data-f data-do="${k}">${ico(i)}<span>${esc(t)}</span></button>`;
    $('.btns', l).innerHTML = btn('watch', watch, 'play', false, true) + (surprised ? btn('again', 'Another one', 'dice') : '') + (c.way && (c.way.site || c.way.kodi) ? btn('other', 'Elsewhere', 'puzzle') : '') + btn('save', c.saved ? 'In my list' : 'My list', c.saved ? 'bookmarked' : 'bookmark', c.saved) + btn('rate', c.watched ? 'Watched' : 'Mark watched', c.watched ? 'check' : 'eye', c.watched) + (!c.movie && !c.watched && c.full ? btn('seen', c.seen ? `Seen ${c.seen}` : 'Episodes', 'text') : '') + (c.trailer ? btn('trailer', 'Trailer', 'film') : '');
    if (TV && f) light($(`[data-do="${f}"]`, l) || $('.btn', l), true);
  };
  l.innerHTML = `${leaving()}<div class="art" style="${TV ? `background-image:url('${esc(c.back || c.poster)}')` : both(c)}"></div><div class="sheet-in"><div class="${TV ? 'up' : ''}"><img class="cover" src="${esc(c.poster)}" alt=""><div><div class="words"></div><div class="btns"></div></div></div><div class="tabs">${['Watch order', 'More like this'].map((t, i) => `<button class="btn${i ? '' : ' on'}" data-f data-tab="${i}">${t}</button>`).join('')}</div><div class="line" data-row></div></div>`;
  paint();
  if (TV) light($('.btn', l));
  const row = async n => {
    tab = n;
    $$('[data-tab]', l).forEach((b, i) => b.classList.toggle('on', i === n));
    const line = $('.line', l);
    line.innerHTML = '';
    try {
      const got = note(await call(n ? 'alike' : 'order', { id }));
      if (tab === n) line.innerHTML = got.map(x => card(x)).join('') || `<div class="msg" style="margin:0;padding:12px 0">${n ? 'No suggestions for this one yet.' : 'This one stands alone. Nothing to watch before or after it.'}</div>`;
    } catch (e) { if (tab === n) line.innerHTML = `<div class="msg" style="margin:0">${esc(e.message)}</div>`; }
  };
  const fresh = async full => { try { const t = await call('title', { id, full }); if (c.why && !t.why) t.why = c.why; c = cards[id] = { ...t, badge: '' }; if (l.isConnected) paint(); } catch (e) { if (full) console.warn(e.message); } };
  l.fresh = () => fresh(!!c.full);
  fresh(false).then(() => fresh(true));
  row(0);
  l.onclick = async e => {
    const b = e.target.closest('[data-do]'), t = e.target.closest('[data-tab]'), k = e.target.closest('.card');
    if (e.target.closest('.leave')) return close(l);
    if (e.target.closest('p.shut')) return e.target.closest('p').classList.remove('shut');
    if (t) return row(+t.dataset.tab);
    if (k) return +k.dataset.id === id ? null : open(+k.dataset.id);
    if (!b) return;
    const d = b.dataset.do;
    if (d === 'watch' || d === 'other') await watch(id, d === 'other');
    if (d === 'again') { again = true; return close(l); }
    if (d === 'save') { await save(id); }
    if (d === 'rate') await rate(id);
    if (d === 'seen') await tellSeen(id);
    if (d === 'trailer') return N ? N.open(c.trailer, 'YouTube') : window.open(c.trailer);
    fresh(!!c.full);
  };
  return new Promise(yes => { l.gone = () => { yes(again); if (!again) settle(id); }; });
}
/** A title's list state may have changed: update its pictures, and Home's rows. */
async function settle() {
  if (layers.lastElementChild) { if (layers.lastElementChild.fresh) layers.lastElementChild.fresh(); return; }
  if (['mylist', 'watched'].includes(S.section)) return again();
  await thin();
  if (S.section === 'home') freshHome(turn);
}
/** With Not watched on, and in For you, a title leaves the page once it has been watched. The rest stays where it is. */
async function thin() {
  const mine = turn;
  if (!S.items.length) return;
  let out;
  try { out = new Set(await call('gone', { section: S.section, choice_: S.choice, ids: S.items.map(c => c.id) })); } catch (e) { return console.warn(e.message); }
  if (mine !== turn || !out.size) return;
  const stays = c => !out.has(c.id), kept = pages.get(pageKey());
  S.items = S.items.filter(stays);
  if (kept) kept.items = kept.items.filter(stays);
  if (!S.items.length) {
    await again();
    if (TV && !layers.lastElementChild && !app.contains(document.activeElement)) light($('.card', body) || $('.chip', head) || $('#rail .on'));
    return;
  }
  const lead = $('[data-lead]', body), f = document.activeElement;
  if (lead && out.has(+lead.dataset.lead)) { const y = main.scrollTop; draw('', false); main.scrollTop = y; }
  else {
    const all = $$('.card', $('#trend, #got, .grid', body)), left = all.filter(b => !out.has(+b.dataset.id)), i = all.indexOf(f);
    for (const b of all) if (!left.includes(b)) b.remove();
    if (TV && i >= 0 && !f.isConnected) light(all.slice(i).find(b => b.isConnected) || left[left.length - 1], true);
    if (DESK) feature(S.feat || 0);
  }
  if (S.section !== 'search') heading();
  if (S.items.length < 21) nearEnd();
}
async function save(id) { const { on, said } = await call('save', { id }); if (cards[id]) cards[id].saved = on; toast(said || (on ? 'Added to My list' : 'Removed from My list')); marks(id); }
function marks(id) { for (const b of $$(`.card[data-id="${id}"]`)) { const c = cards[id], m = $('.mark', b), i = c.watched ? 'check' : c.saved ? 'bookmarked' : ''; if (m) m.remove(); if (i) $('.pic', b).insertAdjacentHTML('beforeend', `<span class="mark">${ico(i)}</span>`); } }
async function rate(id, sub = 'How was it?') {
  const c = cards[id], rows = boot.rate.map(([n, v], i) => ({ label: n, icon: RATED[i], on: c.watched && c.score === v }));
  if (c.watched) rows.push({ label: 'Remove from Watched', icon: 'close' });
  const i = await ask(c, sub, rows);
  if (i < 0) return;
  const off = i === boot.rate.length;
  try { const said = await call('rate', { id, score: off ? null : boot.rate[i][1] }); c.watched = !off; marks(id); toast(said || (off ? 'Removed from Watched' : 'Marked as watched')); } catch (e) { trouble(e); }
}
async function tellSeen(id) {
  const c = cards[id], n = await words('Episodes seen', c.seen || 0, 'number');
  if (n === null || n === '' || isNaN(n)) return;
  try { const r = await call('seen', { id, n: +n }); toast(r.said || `${n} episodes seen`); } catch (e) { trouble(e); }
}
/** Holding a title. */
async function hold(id, kind) {
  let c;
  try { c = { ...cards[id], ...(await call('title', { id })) }; cards[id] = { ...c, badge: cards[id].badge }; } catch (e) { return trouble(e); }
  const rows = [['watch', c.next > 1 ? `Watch episode ${c.next}` : 'Watch', 'play'], ['save', c.saved ? 'Remove from my list' : 'Add to my list', c.saved ? 'bookmarked' : 'bookmark'], ['rate', c.watched ? 'Watched' : 'Mark as watched', c.watched ? 'check' : 'eye', c.watched ? 'Change your rating or remove it' : ''], ['open', 'About this title', 'text']];
  if (c.way && c.way.site) rows.push(['other', 'Watch elsewhere', 'puzzle', 'Pick another service']);
  if (!c.movie && !c.watched) rows.push(['seen', 'Episodes seen', 'eye', '', String(c.seen)]);
  if (!c.watched) rows.push(['notforme', c.off ? 'Give it another chance' : 'Not for me', c.off ? 'refresh' : 'close', c.off ? '' : 'Stops suggesting it, and marks it as dropped']);
  if (kind === 'continue') rows.push(['hide', 'Remove from this row', 'close', 'Until you watch more of it']);
  const i = await ask(c, c.meta.join('  \u00b7  '), rows.map(r => ({ label: r[1], icon: r[2], note: r[3], value: r[4] })));
  const what = i < 0 ? '' : rows[i][0];
  if (what === 'watch' || what === 'other') await watch(id, what === 'other');
  if (what === 'save') await save(id);
  if (what === 'rate') await rate(id);
  if (what === 'open') return open(id);
  if (what === 'seen') await tellSeen(id);
  if (what === 'hide') await call('hide', { id });
  if (what === 'notforme') { const r = await call('notforme', { id }); c.off = r.off; cards[id] = c; toast(r.said, 4000); if (r.off && !['mylist', 'watched'].includes(S.section)) { if (TV) { const b = $(`.card[data-id="${id}"]`, body); if (b && b.nextElementSibling) light(b.nextElementSibling); } $$(`.card[data-id="${id}"]`, body).forEach(b => b.remove()); } }
  if (what) settle(id);
}

// ---------- watching ----------
async function watch(id, other) {
  let c = cards[id];
  if (!c.full) { toast('One moment', 900); try { c = await call('title', { id, full: true }); cards[id] = { ...c, badge: cards[id] ? cards[id].badge : '' }; } catch (e) { return trouble(e); } }
  const known = !other && c.way && c.links.find(l => l.site === c.way.site);
  if (known) return leave(c, known.site, known.url);
  if (!other && c.way && c.way.kodi && N && N.hasKodi()) return toKodi(c);
  const rows = [...c.links.map(l => ({ label: l.site, dot: l.color || '#35424f', note: N && N.hasApp(l.site) ? 'On this device' : 'Streaming service', go: () => leave(c, l.site, l.url) }))];
  rows.sort((a, b) => (b.note === 'On this device') - (a.note === 'On this device'));
  if (N && N.hasKodi()) rows.push({ label: 'Kodi', icon: 'kodi', note: 'Your own add-ons, through Lantern in Kodi', go: () => toKodi(c) });
  c.official.forEach(l => rows.push({ label: l.site, icon: 'globe', note: new URL(l.url).hostname, go: () => leave(c, '', l.url) }));
  if (!rows.length) rows.push({ label: 'Find where to watch', icon: 'search', note: 'Searches the web', go: () => leave(c, '', 'https://www.google.com/search?q=' + encodeURIComponent(c.name + ' anime where to watch')) });
  const i = await ask(c, c.links.length ? 'Watch with' : 'No streaming service listed for this one', rows);
  if (i >= 0) return rows[i].go();
}
async function leave(c, site, url) {
  if (WEB) {      // the new tab has to open right at the press. If the browser does not allow it, Lantern makes way
    const opened = N.open(url, site);
    if (site) await call('going', { id: c.id, site }).catch(() => 0);
    if (!opened) { await N.saved(); location.href = url; }
    return;
  }
  if (site) await call('going', { id: c.id, site });
  const how = N ? N.open(url, site) : (window.open(url), 'browser');
  if (!how) toast(site ? `${site} could not be opened on this device` : 'Nothing on this device can open that');
}
async function toKodi(c) {
  if (!N.openKodi()) return toast('Kodi could not be opened');
  const r = await call('kodi', { id: c.id });
  if (r === 'missing') toast('Install the Lantern add-on in Kodi first', 6000);
  if (r === 'away') toast('Kodi did not answer. In Kodi, turn on Settings > Services > Control > Allow remote control from applications on this system.', 9000);
}
/** Back in Lantern. Services do not say what was watched there, unless the phone let Lantern see it. */
window.__resume = async () => {
  spot = null;
  if (upkeep.at) setTimeout(update, 1500);
  let b;
  try { b = await call('back'); } catch (e) { return; }
  if (b && b.noted) toast(`Episode ${b.noted} of ${b.name} noted`);
  else if (b) {
    const c = { name: b.name, poster: b.poster }, rows = b.movie ? [{ label: 'I watched it', icon: 'check', n: 1 }] : [];
    if (!b.movie) { for (let n = b.first; n <= b.last; n++) rows.push({ label: n === b.first ? `Episode ${n}` : `Up to episode ${n}`, icon: 'check', n }); rows.push({ label: 'Another episode', icon: 'text', note: 'Type its number', n: -1 }); }
    rows.push({ label: 'Nothing this time', icon: 'close', n: 0 });
    const i = await ask(c, `What did you watch in ${b.site || 'there'}?`, rows);
    let n = i < 0 ? 0 : rows[i].n;
    if (n < 0) n = +(await words('Last episode you watched', b.first, 'number')) || 0;
    if (n > 0) {
      try {
        const r = await call('seen', { id: b.id, n, played: true });
        toast(r.said || (r.finished ? 'Finished' : `Episode ${n} noted`));
        if (r.finished) { cards[b.id] = { ...(cards[b.id] || {}), ...(await call('title', { id: b.id })) }; await rate(b.id, 'You finished it. How was it?'); }
      } catch (e) { trouble(e); }
    }
  }
  if (b) settle(b.id);
  if (Date.now() - (upkeep.at || 0) > 15 * 60e3) upkeep();
};
window.__noted = (name, ep) => { toast(`Episode ${ep} of ${name} noted`); if (!layers.lastElementChild) settle(); };

// ---------- picking, year, people, accounts, settings ----------
async function surprise() {
  const i = await menu('Surprise me', boot.moods.map(([n, t], k) => ({ label: n, note: t, icon: ['dice', 'smile', 'bolt', 'leaf', 'heart', 'globe', 'eye', 'drop'][k] })), { sub: 'What are you in the mood for?' });
  if (i < 0) return;
  const j = await menu('Surprise me', boot.times.map(([n, t], k) => ({ label: n, note: t, icon: k ? 'clock' : 'dice' })), { sub: 'How much time do you have?' });
  if (j < 0) return;
  const had = [];
  for (; ;) {
    let c;
    try { c = await call('surprise', { mood: i, length: j, had, choice_: S.section === 'home' ? S.choice : null }); } catch (e) { return trouble(e); }
    if (!c) return toast(had.length ? 'That was everything that fits' : 'Nothing fits that. Try another mood or length.');
    note([c]); had.push(c.id);
    if (!await open(c.id, { surprised: true })) return;
  }
}
async function yearPage(y = 'usual') {
  let t;
  try { t = await call('year', { year_: y }); } catch (e) { return trouble(e); }
  const l = layer('', 'page');
  const draw = () => {
    note(t.best);
    l.innerHTML = `${leaving()}<h2>${t.year ? `Your ${t.year} in anime` : 'All your anime'}</h2><div class="chips" data-row>${t.years.map((x, i) => `<button class="chip${x === t.year ? ' on' : ''}" data-f data-y="${i}">${x || 'All time'}</button>`).join('')}</div>
      <div class="sum"><div><div class="bigs">${[['hour', t.hours], ['episode', t.episodes], ['title', t.titles]].map(([n, v]) => `<div class="big"><b class="num">${v.toLocaleString()}</b>${n}${v === 1 ? '' : 's'}</div>`).join('')}</div><div class="notes">${t.hours >= 48 ? `That is ${(t.hours / 24).toFixed(1)} days without a break.<br>` : ''}${t.busiest ? `Your busiest month was ${t.busiest}.` : ''}</div></div>
      <div><h3>What you watched most</h3>${t.genres.map(([g, m, p]) => `<div class="gen-row"><span>${esc(g)}</span><span class="bar"><i style="width:${p * 100}%"></i></span><span class="num">${Math.max(1, Math.round(m / 60))} h</span></div>`).join('') || '<div class="notes">Nothing yet.</div>'}</div></div>
      <h3>Your favorites</h3><div class="line" data-row>${t.best.map(c => card(c)).join('') || '<div class="msg" style="margin:0;text-align:left">Rate titles when you finish them, and your favorites show here.</div>'}</div>`;
    if (TV) light($('.chip.on', l));
  };
  draw();
  l.onclick = async e => {
    if (e.target.closest('.leave')) return close(l);
    const c = e.target.closest('.card'), b = e.target.closest('[data-y]');
    if (c) open(+c.dataset.id);
    if (b) { t = await call('year', { year_: t.years[+b.dataset.y] }); draw(); }
  };
}
async function persons() {
  for (; ;) {
    const them = boot.people, now = boot.person;
    const rows = [...them.map(p => ({ label: p.name, icon: 'person', on: p.id === now.id })), { label: 'Add a person', icon: 'plus', note: 'With their own lists, picks and accounts' }, { label: `Rename ${now.name}`, icon: 'text' }];
    const others = them.filter(p => p.id && p.id !== now.id);
    if (others.length) rows.push({ label: 'Remove a person', icon: 'close', note: 'Deletes their history from this device' });
    const i = await menu('Who is watching', rows, { pos: them.findIndex(p => p.id === now.id) }), k = i - them.length;
    if (i < 0 || i < them.length && them[i].id === now.id) return false;
    if (i < them.length) { boot = await call('people', { act: 'switch', id: them[i].id }); return true; }
    if (k < 2) { const name = await words(k ? 'New name' : 'Name', k ? now.name : ''); if (name && name.trim()) { boot = await call('people', { act: k ? 'rename' : 'add', name }); if (!k) return true; } continue; }
    const j = await menu('Remove a person', others.map(p => ({ label: p.name, icon: 'person' })));
    if (j >= 0 && await menu(`Remove ${others[j].name}?`, [{ label: 'Keep them', icon: 'back' }, { label: 'Remove', icon: 'close' }], { sub: 'Their history, lists and accounts are deleted from this device. AniList and MyAnimeList keep what is there.' }) === 1) boot = await call('people', { act: 'remove', id: others[j].id });
  }
}
/** Accounts, in a browser: everything on one page, as there is no need for a second device. */
async function accounts_(said = '') {
  let p, changed = false;
  const does = async (act, more = {}) => p = await call('connect', { act, ...more });
  try { await does('look'); } catch (e) { return trouble(e); }
  const l = layer('', 'page'), LABEL = { anilist: 'AniList', mal: 'MyAnimeList', kitsu: 'Kitsu' };
  const draw = () => {
    const first = !p.agreed, by = ['anilist', 'mal'].filter(k => !p.signed[k]);
    l.innerHTML = `${leaving()}<div class="join"><h2>${first ? 'Before you connect' : 'Accounts'}</h2>${said ? `<p class="said">${esc(said)}</p>` : ''}` + (first
      ? `<p>${esc(p.short)}</p><button class="btn main" data-f data-do="agree">Agree and continue</button><button class="btn" data-f data-do="policy">Read the privacy policy</button><p>Nothing is connected until you agree.</p>`
      : `<p>Sign in on their own page. Lantern never sees your password, and what you watch is saved to your account.</p>
        ${p.services.map(k => p.signed[k] ? `<div class="has"><span>${LABEL[k]}<b>${esc(p.signed[k])}</b></span><button class="btn" data-f data-do="out" data-k="${k}">Sign out</button></div>` : `<button class="btn main" data-f data-do="sign" data-k="${k}">Sign in with ${LABEL[k]}</button>`).join('') || '<p>Signing in is not available right now. You can still connect by name.</p>'}
        <form><h3>${by.length ? 'Or read a public list by name' : 'Read a public list by name'}</h3>${[...by, 'kitsu'].map(k => `<label>${LABEL[k]} name<input name="${k}" value="${esc(p.names[k])}" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" maxlength="100" data-f></label>`).join('')}
        <button class="btn" data-f type="submit">Save names</button></form>`) + '</div>';
    said = '';
    if (TV) light($('.btn', l));
  };
  draw();
  l.onclick = async e => {
    if (e.target.closest('.leave')) return close(l);
    const b = e.target.closest('[data-do]'), what = b && b.dataset.do;
    if (!b) return;
    try {
      if (what === 'policy') return read('Privacy policy', 'privacy');
      if (what === 'sign') { b.disabled = true; const { url } = await call('connect', { act: 'link', service: b.dataset.k, back: N.home }); await N.saved(); location.href = url; return; }
      if (what === 'out') { await does('out', { service: b.dataset.k }); changed = true; }
      if (what === 'agree') await does('agree');
      draw();
    } catch (x) { b.disabled = false; trouble(x); }
  };
  l.addEventListener('submit', async e => {
    e.preventDefault();
    try { await does('names', { names: Object.fromEntries(new FormData(e.target)) }); changed = true; close(l); } catch (x) { trouble(x); }
  });
  await new Promise(yes => l.gone = yes);
  if (changed) await relist();
}
async function relist(said = '') {
  pages.clear();
  try {
    boot = await call('boot');
    if (!boot.connected.length) return go(S.section);
    toast(`${said}Reading your lists`, 9000);
    const got = await call('lists');
    boot.connected = got.connected; toast(got.problems[0] || `${said}Your lists have ${got.titles} titles`, 6000); go(S.section);
  } catch (e) { trouble(e); }
}
/** Back from AniList or MyAnimeList, with what they sent along. */
async function signedIn(back) {
  toast(back.declined ? 'Nothing was connected' : 'Signing in', 8000);
  if (back.declined) return accounts_('Nothing was connected. You can try again.');
  try { const r = await call('connect', { act: 'finish', sealed: back.signed }); await relist(`Signed in to ${r.label} as ${r.name}. `); } catch (e) { toast.off(); return accounts_(e.message); }
}
async function connect() {
  if (WEB) return accounts_();
  let p;
  toast('Getting ready', 1500);
  try { p = await call('connect', { act: 'start' }); } catch (e) { return trouble(e); }
  if (p.error) return toast(p.error);
  const l = layer(`${leaving()}<div class="scan">${TV ? `<img src="${p.qr}" alt="">` : ''}<div><h2>Connect accounts</h2>${TV ? '<ol><li><b>1</b>Put your phone on the same Wi-Fi as this device.</li><li><b>2</b>Scan the code with its camera and open the link.</li><li><b>3</b>Connect AniList, MyAnimeList or Kitsu there.</li></ol>' : '<p>Lantern opens a page in your browser where you connect AniList, MyAnimeList or Kitsu. Come back here when it says Done.</p>'}<p>Lantern never asks for your password.</p>${TV ? `<p>No camera? Type this address in the phone browser:<br><span class="url">${esc(p.url)}</span></p>` : ''}<div class="now"></div>${TV ? '' : `<button class="btn main" data-page>${ico('globe')}Open the page</button>`}<button class="btn" data-f data-shut>${TV ? 'Close' : 'Done'}</button></div></div>`, 'page');
  if (TV) light($('[data-shut]', l));
  l.onclick = e => { if (e.target.closest('[data-page]')) N ? N.open(p.url, '') : window.open(p.url); if (e.target.closest('.leave,[data-shut]')) close(l); };
  let r = {};
  await new Promise(async yes => {
    l.gone = yes;
    while (l.isConnected) {
      await sleep(1500);
      if (!l.isConnected) break;
      try { r = await call('connect', { act: 'poll' }); } catch (e) { continue; }
      $('.now', l).innerHTML = r.connected.length ? `<p>${r.connected.map(c => `${esc(c.label)}: <b>${esc(c.name)}</b>${c.signed ? ', signed in' : ''}`).join('<br>')}</p>` : '';
      if (r.done) { await sleep(900); if (l.isConnected) close(l); }
    }
  });
  try {
    r = await call('connect', { act: 'stop' });
    boot = await call('boot');
    if (r.done || r.changed) { toast('Reading your lists', 6000); const got = await call('lists'); boot.connected = got.connected; toast(got.problems[0] || `Your lists have ${got.titles} titles`); go(S.section); }
  } catch (e) { trouble(e); }
}
/** Shows what would change on the accounts first. */
async function match() {
  toast('Reading your lists', 8000);
  let p;
  try { p = await call('match'); } catch (e) { return trouble(e); }
  if (p.same) { await call('match', { act: 'go' }); boot = await call('boot'); return toast('Your lists already match, and Lantern keeps them that way', 6000); }
  if (p.instead) return toast(p.instead, 6000);
  toast.off();
  for (;;) {
    const i = await menu('Keep my lists matched', [{ label: `Make ${p.total === 1 ? 'this change' : `these ${p.total} changes`}`, icon: 'check', note: 'Nothing is removed or set back. AniList may show them in your activity' }, { label: 'See every change', icon: 'text' }, { label: 'Not now', icon: 'close' }], { sub: p.lines.join('. ') });
    if (i === 1) { await new Promise(yes => { read('Every change', '', p.text).then(l => l.gone = yes); }); continue; }
    if (i !== 0) return;
    break;
  }
  try { await call('match', { act: 'go' }); boot = await call('boot'); } catch (e) { return trouble(e); }
  toast('Matching your lists. It goes on while you use Lantern, and stays on in Settings.', 6000);
  for (let n = 0; n < 700; n++) {
    await sleep(5000);
    let left; try { left = await call('match', { act: 'left' }); } catch (e) { continue; }
    if (!left) { toast('Your lists match now', 5000); await call('lists').catch(() => 0); return settle(); }
  }
}
async function read(name, what, text) {
  try { text = text || await call('legal', { what }); } catch (e) { return trouble(e); }
  const l = layer(`${leaving()}<h2>${esc(name)}</h2><div class="read" data-f tabindex="0">${esc(text)}</div>`, 'page');
  l.onclick = e => { if (e.target.closest('.leave')) close(l); };
  if (TV) light($('.read', l));
  return l;
}
async function settings() {
  const get = k => boot.settings[k], onoff = k => get(k) === 'true' ? 'On' : 'Off', cycle = (k, all) => all[(all.findIndex(x => x[0] === get(k)) + 1) % all.length][0];
  const SIZE = [['normal', 'Normal'], ['large', 'Large'], ['small', 'Small']], LOOK = [['auto', 'Automatic'], ['tv', 'TV'], ['phone', 'Phone']];
  let keys, redo = false, leaveTo = null, left = 0;
  try { left = await call('match', { act: 'left' }); } catch (e) { console.warn(e.message); }
  const rows = () => {
    const c = boot.connected.map(x => x.label);
    const all = [['people', 'Who is watching', 'person', 'Lists, picks and accounts for each person', boot.person.name], ['accounts', 'Accounts', 'link', c.join(', ') || 'Connect AniList, MyAnimeList or Kitsu', c.length ? `${c.length} connected` : ''],
      ['sync', 'Keep my lists matched', 'refresh', 'Copies what is new between AniList and MyAnimeList', left ? `${left} to go` : onoff('sync')],
      ['size', 'Pictures', 'tiles', 'How big titles are shown', SIZE.find(x => x[0] === get('size'))[1]], ['interface', 'Made for', TV ? 'tv' : 'phone', WEB ? 'Mouse, remote control or touch' : 'Remote control or touch', LOOK.find(x => x[0] === get('interface'))[1]], ['titles', 'Names in', 'text', 'As titles are shown and searched', get('titles') === '1' ? 'Romaji' : 'English'],
      ['spoilers', 'Hide synopses', 'hide', 'Keeps stories free of spoilers', onoff('spoilers')], ['report', 'Update my accounts', 'send', 'With what you watch, once you have signed in', onoff('report')], ...(WEB ? [] : [['alerts', 'New episode alerts', 'bell', 'For titles you follow', onoff('alerts')]])];
    if (DROID) all.push(['access', 'Notice episodes by itself', 'eye', N.canSee() ? 'Lantern can see what other apps play' : 'Lets Lantern see what Crunchyroll and others play', N.canSee() ? 'On' : 'Off']);
    if (WEB && N.canKeep()) all.push(['keep', N.keepName, 'phone', N.keepNote, '']);
    if (N && N.hasKodi()) all.push(['kodi', 'Share with Kodi', 'kodi', 'Episodes seen there and here', onoff('kodi')]);
    all.push(['adult', 'Adults-only category', 'lock', 'For viewers 18 and over', onoff('adult')], ...(WEB ? [] : [['updates', 'Update by itself', 'refresh', 'Downloads new versions when they come out', onoff('updates')], ['check', 'Check for an update', 'refresh', `This is version ${boot.version}`, fresh_.got ? `${fresh_.got.version} is ready` : '']]), ['privacy', 'Privacy policy', 'text', 'What stays here, and what is sent', ''], ['notices', 'Open-source licenses', 'text', 'For the software inside this app', '']);
    keys = all.map(x => x[0]);
    return all.map(x => ({ label: x[1], icon: x[2], note: x[3], value: x[4] }));
  };
  await menu('Settings', rows(), {
    sub: 'Changes are saved as you make them', handler: async i => {
      const k = keys[i];
      if (['people', 'accounts', 'access', 'privacy', 'notices', 'check', 'keep'].includes(k) || k === 'sync' && get('sync') !== 'true') { leaveTo = k; return null; }
      if (k === 'sync') { await call('match', { act: 'off' }); left = 0; }
      const v = k === 'size' ? cycle(k, SIZE) : k === 'interface' ? cycle(k, LOOK) : k === 'titles' ? (get(k) === '1' ? '0' : '1') : get(k) === 'true' ? 'false' : 'true';
      boot = { ...boot, ...await call('setting', { key: k, value: v }) };
      if (['size', 'titles', 'spoilers', 'adult', 'interface'].includes(k)) redo = true;
      if (k === 'alerts' && v === 'true' && DROID) N.askAlerts();
      return rows();
    }
  });
  if (leaveTo === 'people') { if (await persons()) { S.group = ''; S.query = ''; for (const k in cards) delete cards[k]; return go('home'); } boot = await call('boot'); return; }
  if (leaveTo === 'accounts') return connect();
  if (leaveTo === 'check') return update(true);
  if (leaveTo === 'sync') return match();
  if (leaveTo === 'privacy' || leaveTo === 'notices') return read(leaveTo === 'privacy' ? 'Privacy policy' : 'Open-source licenses', leaveTo);
  if (leaveTo === 'access') return access();
  if (leaveTo === 'keep') return N.keep(menu, toast);
  if (redo) { pages.clear(); pick(); go(S.section, S.choice, { keep: true }); }
}
async function access() {
  const i = await menu('Notice episodes by itself', [{ label: N.canSee() ? 'Open that setting' : 'Turn it on', icon: 'eye', note: 'Android opens a list. Switch Lantern on there.' }, { label: 'Not now', icon: 'close' }], { sub: 'Android calls this notification access. Lantern uses it only to read the name and position of what is playing, on this device. Some services do not share names, and then Lantern asks you instead.' });
  if (i === 0 && !N.askToSee()) toast('This device has no screen for that. The README on GitHub shows another way.', 7000);
}

// ---------- pressing, holding, moving ----------
app.addEventListener('click', e => {
  if (held) { held = false; return; }
  const b = e.target.closest('button, [data-lead]');
  if (!b) return;
  const d = b.dataset;
  if (d.go) return go(d.go);
  if (d.set !== undefined) return settings();
  if (d.act !== undefined) return act(d.act);
  if (d.cat) return go('categories', { cats: [d.cat] });
  if (d.play) return S.rows[0] || true ? watch(+d.play).then(() => settle()) : 0;
  if (d.open || d.lead) return open(+(d.open || d.lead));
  if (d.keep) return save(+d.keep).then(() => feature(S.feat));
  if (d.feat !== undefined) return feature(+d.feat);
  if (d.voice !== undefined) { if (S.section !== 'search') go('search', {}, { typed: true }); return N.voice(); }
  if (d.ask !== undefined) return prompt_();
  if (d.pick) return pickCat(d.pick);
  if (d.try !== undefined) { const q = $('#q'); if (q) q.value = d.try; return search(d.try, true).then(() => { if (TV) light($('#got .card') || $('.ask', body)); }); }
  if (d.id) {
    if (S.section === 'search') remember();
    if (d.kind === 'continue') return watch(+d.id).then(() => settle());
    return open(+d.id);
  }
});
let held = false, press;
const holdable = e => { const c = e.target.closest && e.target.closest('.card'); return c && c.dataset.id ? c : null; };
document.addEventListener('contextmenu', e => { const c = holdable(e); if (c) { e.preventDefault(); if (!TV || WEB) { held = app.contains(c); hold(+c.dataset.id, c.dataset.kind); setTimeout(() => held = false, 700); } } });

function light(el, still) {
  if (!el || DESK && !keyed) return;       // with a mouse, nothing is lit but what it points at
  el.focus({ preventScroll: true });
  const line = el.closest('.line, .chips'), s = still || press && press.many ? 'instant' : 'smooth';
  if (line) { const r = el.getBoundingClientRect(), b = line.getBoundingClientRect(); line.last = el; if (r.left < b.left + 20 || r.right > b.right - b.width * .06) line.scrollTo({ left: line.scrollLeft + r.left - b.left - b.width * (r.left < b.left + 20 ? .4 : .5), behavior: s }); }
  if (DESK && main.contains(el)) { el.scrollIntoView({ block: el.closest('#feature, #head') ? 'end' : 'center', behavior: s }); return; }
  const box = el.closest('.items, .kinds, .opts, .got, .sheet-in, #body');
  if (box) {
    const r = el.getBoundingClientRect(), b = box.getBoundingClientRect(), row = el.closest('.row');
    if (row && box === body) box.scrollTo({ top: row.offsetTop, behavior: s });
    else if (box.classList.contains('sheet-in')) box.scrollTo({ top: el.closest('.line') ? box.scrollHeight : 0, behavior: s });
    else if (r.top < b.top + b.height * .12 || r.bottom > b.bottom - b.height * .12) box.scrollTo({ top: box.scrollTop + (r.top + r.height / 2) - (b.top + b.height / 2), behavior: s });
  }
  const f = el.closest('.filter');
  if (f && el.dataset.kind !== undefined) el.closest('.layer').at(+el.dataset.kind);
  if (S.section === 'home' && el.dataset.id && body.contains(el)) hero(cards[el.dataset.id], el.dataset.id);
  if (el.dataset.id && body.contains(el)) { const all = el.parentElement.children; if ([...all].indexOf(el) >= all.length - 14 && (S.section !== 'home' || el.closest('#trend'))) nearEnd(); }
}
function hero(c, id) {
  clearTimeout(hero.t);
  if (hero.id === id && $('#hero').firstChild) return;
  hero.t = setTimeout(() => { hero.id = id; $('#hero').innerHTML = `<div class="art" style="background-image:url('${esc(c.back || c.poster)}')"></div><div class="words"><h2 class="ell">${esc(c.name)}</h2>${meta(c)}<div class="gen dot">${c.genres.map(g => `<span>${esc(g)}</span>`).join('')}</div><p>${esc([c.why, c.plot].filter(Boolean).join(' '))}</p></div>`; }, press && press.many ? 220 : 60);
}
const seenBox = el => { const r = el.getBoundingClientRect(); return r.width && r.height ? r : null; };
function move(d) {
  const root = top(), cur = root.contains(document.activeElement) && document.activeElement !== document.body ? document.activeElement : null;
  if (!cur) return light(DESK && pointed && pointed.isConnected && root.contains(pointed) ? pointed : $$('[data-f]', root).find(x => !$('#rail').contains(x) && x.getBoundingClientRect().top > 60) || $('[data-f]', root));
  const side = d === 'left' || d === 'right', rail = $('#rail');
  if (rail.contains(cur)) {
    const all = $$('[data-go]', rail), i = all.indexOf(cur);
    if (cur.dataset.set !== undefined) return d === 'left' ? 0 : light(rail.last || $('.on', rail));
    if (d === 'left') { rail.last = cur; return light($('.set', rail)); }
    if (d === 'right') return light(main.last && main.last.isConnected && seenBox(main.last) ? main.last : $('#body [data-f]') || $('#head [data-f]'));
    return light(all[(i + (d === 'down' ? 1 : all.length - 1)) % all.length]);
  }
  if (side && cur.closest('.panes')) return light(d === 'right' ? cur.closest('.kinds') && ($$('.opts .item', root).find(b => $('svg', b)) || $('.opts .item', root)) : cur.closest('.opts') && $('.kinds .here', root));
  const row = cur.closest('[data-row]');
  if (side && row) {
    const all = $$('[data-f]', row), n = all[all.indexOf(cur) + (d === 'right' ? 1 : -1)];
    if (n) return light(n);
    if (d === 'right') return;
  } else if (side && cur.closest('.items')) return;
  const r = cur.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  let best = null, low = 1e9;
  for (const el of $$('[data-f]', root)) {
    if (el === cur || rail.contains(el) || row && row.contains(el)) continue;
    const q = seenBox(el);
    if (!q) continue;
    const X = q.left + q.width / 2, Y = q.top + q.height / 2;
    let far;
    if (side) { if (d === 'left' ? X >= r.left : X <= r.right) continue; if (q.bottom <= r.top + 4 || q.top >= r.bottom - 4) { if (!root.classList.contains('shade')) continue; far = Math.abs(X - x) + 6 * Math.abs(Y - y); } else far = Math.abs(X - x) + .3 * Math.abs(Y - y); }
    else { if (d === 'up' ? Y >= r.top - 2 : Y <= r.bottom + 2) continue; if (cur.closest('.opts, .kinds') && !(el.closest('.opts, .kinds') === cur.closest('.opts, .kinds') || cur.closest('.kinds') && el.closest('.ends'))) continue; far = 8 * Math.abs(Y - y) + Math.abs(X - x); }
    if (far < low) { low = far; best = el; }
  }
  if (best && !side) { const line = best.closest('[data-row]'); if (line && line.last && line.contains(line.last)) best = line.last; else if (line) { const vis = $$('[data-f]', line).filter(e => e.getBoundingClientRect().left >= -1); best = vis.find(e => e.getBoundingClientRect().right > x) || vis[0] || best; if (line.classList.contains('line')) best = vis[0]; } }
  if (best) return light(best);
  if (d === 'left' && root === app) { main.last = cur; light($('.on', rail)); }
}
/** Remote control keys. From Android they come through the app, in a browser from the keyboard. */
function key(name, down, many) {
  if (!TV) return false;
  if (DESK && name === 'ok' && !(document.activeElement && document.activeElement.dataset.f !== undefined)) return false;
  if (DESK && down && ['up', 'down', 'left', 'right'].includes(name) && !(document.activeElement.tagName === 'INPUT' && ['left', 'right'].includes(name))) byKeys(true);
  const f = document.activeElement, typing = f && f.tagName === 'INPUT';
  if (typing && !['back', 'up', 'down'].includes(name)) return false;
  if (name === 'ok') {
    if (down && !many) { press = { el: f, t: setTimeout(() => { const c = f && f.closest('.card'); if (c && c.dataset.id) { press.long = true; hold(+c.dataset.id, c.dataset.kind); } }, 520) }; return true; }
    if (!down && press) { clearTimeout(press.t); const p = press; press = null; if (!p.long && p.el && p.el.isConnected) p.el.click(); return true; }
    return true;
  }
  if (!down) { if (press && !press.t) press = null; return true; }
  if (name === 'back') return back();
  if (f && f.classList.contains('read') && (name === 'up' || name === 'down')) { f.scrollBy({ top: (name === 'up' ? -.7 : .7) * f.clientHeight, behavior: many ? 'instant' : 'smooth' }); return true; }
  if (name === 'menu') { const c = f && f.closest('.card'); if (DESK && !c) return false; if (c && c.dataset.id) hold(+c.dataset.id, c.dataset.kind); else settings(); return true; }
  press = { many };
  move(name);
  press = null;
  return true;
}
window.__key = key;
if (!DROID) {
  const K = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'ok', Escape: 'back', m: 'menu' };
  addEventListener('keydown', e => { if (K[e.key] && !(e.target.tagName === 'INPUT' && e.key.length === 1) && key(K[e.key], true, e.repeat)) e.preventDefault(); });
  addEventListener('keyup', e => { if (K[e.key] && !(e.target.tagName === 'INPUT') && key(K[e.key], false)) e.preventDefault(); });
}

// ---------- starting ----------
function pick() {
  const want = boot.settings.interface;
  TV = want === 'tv' || want !== 'phone' && (N ? N.isTv() : new URLSearchParams(location.search).get('as') === 'tv');
  DESK = WEB && TV && want !== 'tv' && N.isDesk();
  document.body.className = (TV ? 'tv' : 'phone') + (WEB ? ' web' : '') + (DESK ? ' desk' : '');
  if (DESK) desk();
  $('#bar') && ($('#bar').hidden = !DESK);
  shape();
}
/** A phone on its side, or a tablet: everything above the titles goes on one line. Not while the keyboard is up, which also makes the screen low. */
function shape() {
  const f = document.activeElement;
  if (!(f && f.tagName === 'INPUT')) document.body.classList.toggle('flat', !TV && innerWidth > innerHeight && innerWidth > 560);
}
addEventListener('resize', shape);
addEventListener('focusout', () => setTimeout(shape, 400));
async function upkeep() {
  upkeep.at = Date.now();
  try { const r = await call('upkeep'); if (r.dubs && !layers.lastElementChild && !S.query) go(S.section, S.choice, { keep: true }); else if (S.section === 'home' && !layers.lastElementChild) freshHome(turn); } catch (e) { console.warn(e.message); }
}
/** New versions. Looks when Lantern opens or comes back, and now and then. What was found stays on offer until it is installed. */
const fresh_ = { got: null, busy: false, at: 0, told: '' };
async function update(asked) {
  if (!DROID || fresh_.busy) return asked && toast('Already looking');
  if (!asked && (boot.settings.updates !== 'true' || Date.now() - fresh_.at < 10 * 60e3)) return offer();
  fresh_.busy = true; fresh_.at = Date.now();
  if (asked) toast('Looking for a new version');
  try {
    const is = await call('update');
    if (!is) { if (asked) toast(`Version ${boot.version} is the newest`); }
    else if (!fresh_.got || fresh_.got.version !== is.version) { toast(`Downloading Lantern ${is.version}`, 4000); fresh_.got = await call('update', { act: 'get' }); fresh_.told = ''; }
  } catch (e) { console.warn('update: ' + e.message); fresh_.at = Date.now() - 8 * 60e3; if (asked) toast(`Could not get the update. ${e.message}`, 6000); }
  fresh_.busy = false;
  if (fresh_.got && S.section === 'home') heading();
  offer(asked);
}
/** Android 12 and later let Lantern install by itself once you leave. Otherwise it asks, as soon as nothing else is open, and once per opening. */
async function offer(asked) {
  const got = fresh_.got;
  if (!got) return;
  if (N.quiet() && !asked) { N.installLater(got.path); if (fresh_.told !== got.version) toast(`Lantern ${got.version} is ready. It installs when you leave.`, 5000); fresh_.told = got.version; return; }
  if (!asked && fresh_.told === got.version) return;
  if (!asked && (layers.lastElementChild || document.hidden)) return setTimeout(offer, 15e3);
  fresh_.told = got.version;
  console.log(`update ready ${got.version}`);
  if (await menu(`Lantern ${got.version} is ready`, [{ label: 'Update now', icon: 'refresh', note: 'Lantern closes. Open it again when it is done' }, { label: 'Later', icon: 'clock', note: 'It stays on Home, at the top' }]) === 0) N.install(got.path);
}
window.__failed = why => toast(`The update was not installed. ${why}`, 8000);
const shown = () => { const s = $('#splash'); if (!s) return; s.id = 'gone'; s.remove(); };
(async () => {
  try {
    boot = await call('boot');
    pick();
    app.hidden = false;
    history.replaceState({}, '');
    if (boot.people.length > 1) { shown(); const i = await menu('Who is watching?', boot.people.map(p => ({ label: p.name, icon: 'person' })), { pos: boot.people.findIndex(p => p.id === boot.person.id) }); if (i >= 0 && boot.people[i].id !== boot.person.id) boot = await call('people', { act: 'switch', id: boot.people[i].id }); pick(); }
    await go('home');
    if (WEB && N.back) signedIn(N.back);
  } catch (e) { trouble(e); }
  shown();
  setTimeout(upkeep, 1500);
  setTimeout(update, 4000);
  window.__resume();
  setInterval(() => document.hidden || (upkeep(), update()), 20 * 60e3);
})();
// ---------- at a desk ----------
let pointed = null;
function byKeys(on) {
  if (keyed === on) return;
  keyed = on;
  document.body.classList.toggle('keyed', on);
  const f = document.activeElement;
  if (!on && f && f.tagName !== 'INPUT') f.blur();
}
/** The search field, which stays at the top of every page. */
function desk() {
  if ($('#bar')) return;
  main.insertAdjacentHTML('afterbegin', `<div id="bar"><form class="find">${ico('search')}<input id="q" type="text" placeholder="" aria-label="Search" enterkeyhint="search" autocomplete="off" spellcheck="false" maxlength="120"><kbd title="Press / to search">/</kbd><button type="button" class="wipe" aria-label="Clear">${ico('close')}</button>${N.voice ? `<button type="button" data-voice aria-label="Speak" title="Speak">${ico('mic')}</button>` : ''}</form></div>`);
  const q = $('#q'), form = $('.find');
  q.oninput = () => { if (S.section === 'search') { main.scrollTop = 0; return search(q.value); } S.query = q.value; go('search', {}, { typed: true }); };
  q.onfocus = () => asking();
  form.onsubmit = e => { e.preventDefault(); if (!q.value.trim()) return; if (S.section !== 'search') { S.query = q.value; go('search'); } else search(q.value, true); remember(); };
  $('.wipe', form).onclick = () => { q.value = ''; q.focus(); if (S.section === 'search') search('', true); };
  asking();
}
if (WEB) {
  let x = 0, y = 0;
  document.addEventListener('mousemove', e => {
    if (!DESK || e.clientX === x && e.clientY === y) return;       // a page that scrolls under a still mouse does not count
    x = e.clientX; y = e.clientY;
    byKeys(false);
    pointed = e.target.closest ? e.target.closest('[data-f]') : null;
  }, { passive: true });
  document.addEventListener('mousedown', e => {      // a press leaves nothing lit behind
    const b = DESK && e.target.closest('button, .card');
    if (!b) return;
    e.preventDefault();
    byKeys(false);
    const f = document.activeElement;
    if (f && f !== document.body && !b.closest('.find')) f.blur();
  });
  const from = e => {       // where a menu should open
    const b = e.target.closest('.chip, .btn, [data-q]');
    if (e.target.closest('.item')) return;
    if (e.type === 'contextmenu' && (e.clientX || e.clientY)) spot = { x: e.clientX + 2, y: e.clientY + 2 };
    else if (b) { const r = b.getBoundingClientRect(); spot = { x: r.left, y: r.bottom + 8, top: r.top - 8 }; }
    else if (e.target.closest('.card')) { const r = e.target.closest('.card').getBoundingClientRect(); spot = { x: e.clientX || r.left + 30, y: e.clientY || r.top + 60 }; }
    else spot = null;
  };
  document.addEventListener('click', e => {
    if (!DESK) return;
    from(e);
    const k = e.target.closest('[data-q]');
    if (!k) return;
    e.stopPropagation();
    const c = k.closest('.card'), id = +c.dataset.id, what = k.dataset.q;
    if (what === 'more') return hold(id, c.dataset.kind);
    if (what === 'watch') return watch(id).then(() => settle());
    save(id).then(() => { for (const m of $$(`.card[data-id="${id}"] [data-q="save"]`)) { m.innerHTML = ico(cards[id].saved ? 'bookmarked' : 'bookmark'); m.title = cards[id].saved ? 'Remove from my list' : 'Add to my list'; } });
  }, true);
  document.addEventListener('contextmenu', e => {
    if (!DESK) return;
    const shade = e.target.closest('.shade');
    if (shade) { e.preventDefault(); if (!e.target.closest('.menu')) shut(shade); return; }
    from(e);
  }, true);
  addEventListener('keydown', e => {
    if (!DESK || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Tab') return byKeys(true);
    if (e.key !== '/' || document.activeElement.tagName === 'INPUT') return;
    e.preventDefault();
    while (layers.lastElementChild) shut(layers.lastElementChild);
    $('#q').focus(); $('#q').select();
  });
  body.addEventListener('scroll', () => { if (TV && !DESK && body.scrollTop + body.clientHeight > body.scrollHeight - 1200) nearEnd(); }, { passive: true });
}
window.__fresh = marks => { if (marks) pages.clear(); if (!layers.lastElementChild && !S.query && !S.busy) marks ? go(S.section, S.choice, { keep: true }) : S.section === 'home' ? freshHome(turn) : S.section === 'search' ? start() : 0; };     // the browser's core has finished its chores
const relook = () => { if (!boot) return; const was = TV + '' + DESK, tv = boot.settings.interface === 'tv' || boot.settings.interface !== 'phone' && N.isTv(); if (was === tv + '' + (tv && boot.settings.interface !== 'tv' && N.isDesk())) return; layers.replaceChildren(); pick(); go(S.section, S.choice, { keep: true }); };
window.lantern = { relook, tv: () => TV, call, go, open, act, light, search, connect, toast, ask: prompt_ };       // for Android and the checks
})();
