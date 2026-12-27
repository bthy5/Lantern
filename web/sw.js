// Keeps Lantern itself on the device, so that it opens at once and also without a connection. What it asks AniList and
// the others for never comes through here. tools/build_site.py fills in the version and the files.
const VERSION = '@VERSION@', SHELL = 'lantern-' + VERSION, ENGINE = 'lantern-python-@PYODIDE@';
const FILES = @FILES@, PARTS = @PARTS@;

addEventListener('install', e => e.waitUntil((async () => {
  const shell = await caches.open(SHELL), engine = await caches.open(ENGINE);
  await shell.addAll(FILES.map(f => new Request(f, { cache: 'reload' })));
  for (const f of PARTS) if (!await engine.match(f)) await engine.add(f);
  await skipWaiting();
})()));
addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('lantern-') && k !== SHELL && k !== ENGINE) await caches.delete(k);
  await clients.claim();
})()));
addEventListener('fetch', e => {
  const u = new URL(e.request.url), here = new URL('.', location.href);
  if (e.request.method !== 'GET' || u.origin !== here.origin || !u.pathname.startsWith(here.pathname)) return;
  if (e.request.mode === 'navigate') {        // the page itself: the newest, or the kept one when that takes too long
    e.respondWith((async () => {
      const kept = await caches.match('./', { cacheName: SHELL });
      const fresh = fetch(here.href, { cache: 'no-cache' }).then(r => r.ok ? r : Promise.reject(new Error(r.status)));
      if (!kept) return fresh;
      return Promise.race([fresh, new Promise((_, no) => setTimeout(no, 2500))]).catch(() => kept);
    })());
    return;
  }
  e.respondWith(caches.match(e.request, { ignoreVary: true }).then(r => r || fetch(e.request)));
});
