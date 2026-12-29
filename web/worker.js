// Runs Lantern's Python core next to the page, so that the page never waits for it. Files are kept in the browser's own
// storage (IndexedDB), and written there after everything that is done.
'use strict';
const HERE = new URL('.', self.location).href, VERSION = new URL(self.location).searchParams.get('v');
const todo = [];
let touched = 0, waited = 0;       // when the person last did something; since when a chore is waiting
let py = null, core = null, call = null, dirty = false, saving = null, idle = 0, chores = false;
const say = (what, x) => postMessage({ what, ...x });

const flush = load => new Promise((yes, no) => py.FS.syncfs(load, e => e ? no(e) : yes()));
/** Writes what changed. While it writes, more can change: then once more. */
function save() {
  dirty = true;
  if (!saving) saving = (async () => { while (dirty) { dirty = false; try { await flush(false); } catch (e) { console.warn('not saved: ' + e); say('unsaved'); } } saving = null; })();
  return saving;
}

(async () => {
  try {
    importScripts('pyodide/pyodide.js');
    say('step', { n: 1 });
    const code = fetch(`core-${VERSION}.zip`).then(r => { if (!r.ok) throw new Error('core ' + r.status); return r.arrayBuffer(); });
    py = await loadPyodide({ indexURL: HERE + 'pyodide/', stdout: x => console.log(x), stderr: x => console.warn(x) });
    say('step', { n: 2 });
    py.FS.mkdir('/data');
    py.FS.mount(py.FS.filesystems.IDBFS, {}, '/data');
    try { await flush(true); } catch (e) { console.warn('storage: ' + e); say('unsaved'); }      // private windows of some browsers have none
    py.unpackArchive(await code, 'zip', { extractDir: '/core' });
    py.runPython('import sys; sys.path.insert(0, "/core"); import web_app');
    core = py.pyimport('web_app');
    core.start('/data', VERSION.split('-')[0], HERE);
    call = py.pyimport('lantern_app').call;
    say('ready');
    run();
  } catch (e) { console.error(e); say('broken', { why: String(e && e.message || e).slice(0, 300) }); }
})();

/** One thing at a time. What the page asks goes first, and the chores wait until nothing has been asked for a moment. */
function run() {
  if (!core) return;
  clearTimeout(idle);
  const c = todo.shift();
  if (!c) { idle = setTimeout(chore, chores ? 30 : 350); return; }
  if (c.method === 'saved') (saving || Promise.resolve()).then(() => say('done', { id: c.id, text: '{"ok": true}' }));
  else {
    let text;
    try { text = call(c.method, c.args); } catch (e) { console.error(e); text = '{"error": "Something went wrong. Please try again."}'; }
    say('done', { id: c.id, text });
    save();
  }
  setTimeout(run, 0);         // lets the next question in first
}
function chore() {
  if (todo.length) return run();
  const now = Date.now();
  waited = waited || now;
  if (now - touched < 900 && now - waited < 15000) { idle = setTimeout(chore, 250); return; }
  waited = 0;
  const left = core.next_();
  if (Date.now() - now > 400) console.log(`a chore took ${Date.now() - now} ms`);
  if (left < 0) return;
  chores = left > 0;
  save();
  if (!left) say('fresh', { marks: core.news() });
  setTimeout(run, 0);
}
onmessage = e => { if (e.data.method === 'busy') { touched = Date.now(); return; } todo.push(e.data); run(); };
