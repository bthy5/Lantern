// What the browser version has in place of the Android side: the worker with Lantern's core, opening other sites, voice,
// long presses on an iPhone, one tab at a time, and keeping Lantern on the device.
'use strict';
(() => {
const $ = s => document.querySelector(s), VERSION = document.documentElement.dataset.version;
const UA = navigator.userAgent, IPHONE = /iPhone|iPad|iPod/.test(UA) || /Macintosh/.test(UA) && navigator.maxTouchPoints > 1;
const kept = () => matchMedia('(display-mode: standalone), (display-mode: fullscreen)').matches || navigator.standalone === true;
const asked = new URLSearchParams(location.search), back = asked.get('signed') ? { signed: asked.get('signed') } : asked.get('declined') ? { declined: asked.get('declined') } : null;
if (back) history.replaceState({}, '', location.pathname);
let worker, began = Date.now(), offer = null, away = 0, saves = 0, n = 0;
const waits = new Map();

const splash = text => { const p = $('#splash p'); if (p) p.textContent = text; };
/** Another tab with Lantern would overwrite what this one keeps. The newest one goes on, once the person says so. */
function stop(title, text, button, go) {
  document.body.insertAdjacentHTML('beforeend', '<div id="stop"><div><h2></h2><p></p><button></button></div></div>');
  const s = $('#stop'); $('#stop h2').textContent = title; $('#stop p').textContent = text;
  const b = $('#stop button'); if (button) { b.textContent = button; b.onclick = go; } else b.remove();
  return s;
}
function alone() {
  if (!navigator.locks) return Promise.resolve();
  return new Promise(yes => {
    const hold = () => { yes(); return new Promise(() => 0); };
    const lost = () => { if (worker) worker.terminate(); worker = null; stop('Lantern is open somewhere else', 'It moved to another tab or window, so that your history is kept in one place.', 'Use it here', () => location.reload()); };
    navigator.locks.request('lantern', { ifAvailable: true }, lock => {
      if (lock) return hold();
      splash('');
      stop('Lantern is open in another tab', 'It runs in one tab at a time, so that your history is kept in one place.', 'Use it here', () => { $('#stop').remove(); navigator.locks.request('lantern', { steal: true }, hold).catch(lost); });
    }).catch(lost);
  });
}
const queue = [];
const send = m => worker ? worker.postMessage(m) : queue.push(m);
alone().then(() => {
  setTimeout(() => $('#splash p') && splash('Getting Lantern ready. The first time takes a little longer.'), 1800);
  worker = new Worker(`worker.js?v=${VERSION}`);
  // the chores wait while someone is busy, so that a press is answered at once
  let told = 0;
  const busy = () => { if (worker && Date.now() - told > 400) { told = Date.now(); worker.postMessage({ method: 'busy' }); } };
  for (const k of ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchmove']) addEventListener(k, busy, { passive: true, capture: true });
  worker.onerror = e => broken(e.message);
  worker.onmessage = ({ data: d }) => {
    if (d.what === 'done') { const f = waits.get(d.id); if (f) { waits.delete(d.id); f(); } else window.__done(d.id, d.text); }
    if (d.what === 'fresh') { console.log('chores done'); if (window.__fresh) window.__fresh(d.marks); }
    if (d.what === 'ready') console.log(`core ready in ${Date.now() - began} ms`);
    if (d.what === 'broken') broken(d.why);
    if (d.what === 'unsaved' && !saves++) setTimeout(() => window.lantern.toast('This browser is not keeping anything. In a private window, your history is gone when you close it.', 9000), 4000);
  };
  queue.splice(0).forEach(send);
});
function broken(why) {
  console.error('core: ' + why);
  stop('Lantern could not start', navigator.onLine === false ? 'You seem to be offline. The first time, Lantern needs a connection.' : 'It needs a browser from 2023 or later: Safari 16.4, Chrome 111, Firefox 113 or Edge 111. If yours is newer, try again.', 'Try again', () => location.reload());
}

const N = window.LanternNative = {
  web: true, back, home: location.origin + location.pathname.replace(/index\.html$/, ''),
  call: (id, method, args) => send({ id, method, args }),
  saved: () => new Promise(yes => { const id = 's' + ++n; waits.set(id, yes); setTimeout(yes, 2500); send({ id, method: 'saved', args: '{}' }); }),
  // the look of the add-on on a big screen with a mouse or a remote, the look of the app on anything you touch
  isTv: () => /\b(TV|Tizen|Web0S|webOS|CrKey|BRAVIA|AFT[A-Z])/i.test(UA) || matchMedia('(min-width: 960px) and (min-height: 480px) and (pointer: fine)').matches || matchMedia('(min-width: 960px) and (pointer: none)').matches,
  isDesk: () => matchMedia('(pointer: fine) and (hover: hover)').matches && !/\b(TV|Tizen|Web0S|webOS|CrKey|BRAVIA|AFT[A-Z])/i.test(UA),
  isIphone: IPHONE,
  open: url => { if (!/^https?:/.test(url)) return true; const w = window.open(url, '_blank'); if (!w) return false; try { w.opener = null; } catch (e) { /* it is on its way */ } away = Date.now(); return true; },
  hasApp: () => false, hasKodi: () => false,
  canKeep: () => !kept() && (IPHONE || Boolean(offer)),
  get keepName() { return IPHONE ? 'Add to Home Screen' : 'Install Lantern'; },
  get keepNote() { return IPHONE ? 'Opens like an app, and Safari keeps your history' : 'Opens in its own window, like an app'; },
  keep: async (menu, toast) => {
    if (offer && !IPHONE) { offer.prompt(); const r = await offer.userChoice; if (r.outcome === 'accepted') offer = null; return; }
    await menu('Add to Home Screen', [{ label: 'Press Share', icon: 'send', note: 'At the bottom or top of Safari. It may be behind the ••• button' }, { label: 'Pick Add to Home Screen', icon: 'plus', note: 'Scroll down a little if you do not see it' }, { label: 'Open Lantern from there', icon: 'home', note: 'It starts fresh there: sign in again and your history is back' }], { sub: 'Safari can delete what a site keeps after a week without a visit. It leaves sites on the Home Screen alone.' });
  },
};
addEventListener('beforeinstallprompt', e => { e.preventDefault(); offer = e; });

// speaking, where the browser can listen
const Ear = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Ear) N.voice = () => {
  const ear = new Ear(), say = (t, ms) => window.lantern.toast(t, ms);
  let got = false;
  ear.lang = navigator.language || 'en-US'; ear.interimResults = false; ear.maxAlternatives = 1;
  ear.onstart = () => say('Listening', 6000);
  ear.onresult = e => { got = true; window.__voice(e.results[0][0].transcript.replace(/[.?!]$/, '')); };
  ear.onerror = e => { got = true; say(e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'Allow the microphone for this site to speak' : e.error === 'no-speech' ? 'Nothing heard' : 'Speaking does not work in this browser', 4000); };
  ear.onend = () => { if (!got) say('Nothing heard'); };
  try { ear.start(); } catch (e) { say('Speaking does not work in this browser', 4000); }
};

// back from a streaming site or app
document.addEventListener('visibilitychange', () => { if (!document.hidden && window.lantern && !$('#splash')) { away = 0; window.__resume(); } });

// Safari on an iPhone does not say when a picture is held
if (IPHONE) {
  let t = 0, from = null, long = false;
  const end = () => { clearTimeout(t); t = 0; };
  document.addEventListener('touchstart', e => {
    long = false; end();
    const c = e.touches.length === 1 && e.target.closest('.card');
    if (!c) return;
    from = e.touches[0];
    t = setTimeout(() => { long = true; c.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })); }, 480);
  }, { passive: true });
  document.addEventListener('touchmove', e => { const p = e.touches[0]; if (t && Math.hypot(p.clientX - from.clientX, p.clientY - from.clientY) > 10) end(); }, { passive: true });
  document.addEventListener('touchend', e => { end(); if (long) { long = false; e.preventDefault(); } }, { passive: false });
  document.addEventListener('touchcancel', end);
}

// arrows at the ends of a row, for a mouse
document.addEventListener('mouseover', e => {
  if (!window.lantern || !lantern.tv || !lantern.tv()) return;
  const line = e.target.closest && e.target.closest('.row .line, .title .line, #body .line, .page .line');
  if (!line || line.nextElementSibling && line.nextElementSibling.classList.contains('ends-') || line.scrollWidth <= line.clientWidth + 4) return;
  line.insertAdjacentHTML('afterend', '<div class="ends-"><button data-by="-1" tabindex="-1" aria-label="Back"><svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg></button><button data-by="1" tabindex="-1" aria-label="More"><svg viewBox="0 0 24 24"><path d="M9 5l7 7-7 7"/></svg></button></div>');
  const box = line.nextElementSibling, set = () => { box.children[0].hidden = line.scrollLeft < 4; box.children[1].hidden = line.scrollLeft + line.clientWidth > line.scrollWidth - 4; };
  box.style.top = line.offsetTop + 'px'; box.style.height = line.offsetHeight + 'px';
  line.addEventListener('scroll', set, { passive: true }); set();
  box.onclick = x => { const b = x.target.closest('button'); if (b) { x.stopPropagation(); line.scrollBy({ left: b.dataset.by * line.clientWidth * .7, behavior: 'smooth' }); } };
});

// a window made narrow, or wide again, gets the other look
let was = null;
addEventListener('resize', () => { if (window.lantern && lantern.tv) { clearTimeout(was); was = setTimeout(() => { if (lantern.relook) lantern.relook(); }, 400); } });

if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => 0);
if ('serviceWorker' in navigator && location.protocol === 'https:' || /[?&]sw/.test(location.search)) navigator.serviceWorker.register('sw.js').catch(e => console.warn('offline copy: ' + e.message));
})();
