// For the browser version of Lantern. MyAnimeList answers programs, not web pages, so the page asks here and this passes
// the question on with the person's own access. Only the few questions Lantern has are let through. Nothing is stored or logged.
const S = require('../lib/signin.js');
const TO = {
  mal: { base: 'https://api.myanimelist.net/v2/', asks: [/^users\/@me\?fields=name$/, /^users\/@me\/animelist\?[A-Za-z0-9_=&,.%-]{1,200}$/, /^anime\/\d{1,7}\?fields=my_list_status[A-Za-z0-9_,{}%]{0,80}$/], changes: /^anime\/\d{1,7}\/my_list_status$/, token: true },
  kitsu: { base: 'https://kitsu.app/api/edge/', asks: [/^users\?filter%5B(slug|name)%5D=[^&#\s]{1,120}$/, /^library-entries\?(?=.*filter%5BuserId%5D=\d+)[A-Za-z0-9_=&,.%-]{1,400}$/] },
};
const FIELD = /^(status|score|num_watched_episodes|finish_date|start_date)$/;

module.exports = async (req, res) => {
  if (S.cors(req, res)) return;
  if (req.method !== 'POST') return S.json(res, 405, { error: 'POST only' });
  if (req.headers.origin !== S.WEB) return S.json(res, 403, { error: 'Only for Lantern in the browser' });
  let b;
  try { b = typeof req.body === 'string' ? JSON.parse(req.body) : req.body; } catch (e) { b = null; }
  const to = b && typeof b === 'object' && Object.hasOwn(TO, String(b.service)) ? TO[b.service] : null;
  if (!to || typeof b.path !== 'string') return S.json(res, 400, { error: 'Not understood' });
  const change = b.method === 'PATCH', head = { Accept: b.service === 'kitsu' ? 'application/vnd.api+json' : 'application/json' };
  if (change ? !(to.changes && to.changes.test(b.path)) : b.method !== 'GET' || !to.asks.some(x => x.test(b.path))) return S.json(res, 400, { error: 'Not understood' });
  if (to.token) {
    if (typeof b.token !== 'string' || !/^[A-Za-z0-9._~+/=-]{20,4000}$/.test(b.token)) return S.json(res, 401, { error: 'Not signed in' });
    head.Authorization = 'Bearer ' + b.token;
  }
  const ask = { method: b.method, headers: head, redirect: 'error', signal: AbortSignal.timeout(20000) };
  if (change) {
    const form = new URLSearchParams(String(b.form || ''));
    if (![...form.keys()].length || [...form.keys()].some(k => !FIELD.test(k))) return S.json(res, 400, { error: 'Not understood' });
    ask.body = form.toString();
    head['Content-Type'] = 'application/x-www-form-urlencoded';
  }
  try {
    const r = await fetch(to.base + b.path, ask), text = await r.text();
    return S.send(res, r.status, 'application/json', text.slice(0, 4000000));
  } catch (e) { return S.json(res, 502, { error: 'The service did not answer' }); }
};
