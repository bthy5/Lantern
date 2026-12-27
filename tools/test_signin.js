// Plays a whole sign-in against pretend services. Run: node tools/test_signin.js
const assert = require('assert'), crypto = require('crypto');
const [login, callback, token] = ['login', 'callback', 'token'].map(n => require('../helper/api/' + n + '.js'));
const call = async (fn, url, o = {}) => { const h = {}; let out; const res = { setHeader: (k, v) => h[k] = v, end: b => out = b };
  await fn({ url, method: o.method || 'GET', headers: o.headers || {}, body: o.body }, res); return { code: res.statusCode, h, out, json: () => JSON.parse(out) }; };
const secret = crypto.randomBytes(32).toString('base64url'), print = crypto.createHash('sha256').update(secret).digest('base64url');
const back = 'http://192.168.1.23:8765/AbCdEf123_-x', link = (s, p = print, b = back) => '/api/login?' + new URLSearchParams({ service: s, print: p, back: b });
(async () => {
  assert.deepStrictEqual((await call(login, '/api/login')).json(), { mal: false, anilist: false });
  assert.equal((await call(login, link('mal'))).code, 404);
  Object.assign(process.env, { MAL_CLIENT_ID: 'mid', MAL_CLIENT_SECRET: 'msecret', ANILIST_CLIENT_ID: '77', ANILIST_CLIENT_SECRET: 'asecret' });
  assert.deepStrictEqual((await call(login, '/api/login')).json(), { mal: true, anilist: true });
  for (const b of ['https://evil.example/x', 'http://8.8.8.8:8765/AbCdEf123', 'http://192.168.1.23.evil.example:80/AbCdEf123', 'http://192.168.1.2:80/AbCdEf123?x', 'http://user@192.168.1.2:80/AbCdEf123'])
    assert.equal((await call(login, link('mal', print, b))).code, 400, b);
  assert.equal((await call(login, link('mal', 'short'))).code, 400);
  let sent; const real = {};
  global.fetch = async (url, o) => { sent = { url, ...Object.fromEntries(new URLSearchParams(o.body)) }; return { ok: real.status === 200, status: real.status, json: async () => ({ access_token: 'A', refresh_token: 'R', expires_in: 2415600 }) }; };
  for (const s of ['mal', 'anilist']) {
    real.status = 200;
    const a = await call(login, link(s)), to = new URL(a.h.Location), cookie = a.h['Set-Cookie'].split(';')[0];
    assert.equal(a.code, 302); assert.equal(to.searchParams.get('redirect_uri'), 'https://lantern-helper.vercel.app/api/callback'); assert(!a.h.Location.includes('secret'));
    const state = to.searchParams.get('state'), cb = (q, c = cookie) => call(callback, '/api/callback?' + new URLSearchParams(q), { headers: { cookie: 'x=1; ' + c } });
    const good = await cb({ code: 'THECODE', state }); assert.equal(good.code, 302); assert(good.h.Location.startsWith(back + '?signed=')); assert(!good.h.Location.includes('THECODE'));
    assert.equal((await cb({ code: 'THECODE' })).code, 302);                    // a service that does not send state back
    assert.equal((await cb({ code: 'C', state }, 'y=2')).code, 400);              // another browser
    assert.equal((await cb({ code: 'C', state: state + 'x' })).code, 400);
    assert.equal((await cb({ error: 'access_denied', state })).h.Location, back + '?declined=' + s);
    const signed = new URL(good.h.Location).searchParams.get('signed'), swap = body => call(token, '/api/token', { method: 'POST', body });
    for (const bad of [{ signed }, { signed, secret: 'x' }, { signed: signed.slice(0, -3) + 'abc', secret }, { signed: state, secret }, {}, null, 'nope']) { sent = null; assert.equal((await swap(bad)).code, 400); assert.equal(sent, null); }
    assert.deepStrictEqual((await swap({ signed, secret })).json(), { service: s, access: 'A', refresh: 'R', expires: 2415600 });
    assert.equal(sent.code, 'THECODE'); assert.equal(sent.redirect_uri, 'https://lantern-helper.vercel.app/api/callback'); assert.equal(sent.client_secret, s === 'mal' ? 'msecret' : 'asecret');
    if (s === 'mal') { assert.equal(sent.code_verifier, to.searchParams.get('code_challenge')); assert(sent.code_verifier.length >= 43); }
    real.status = 400; assert.equal((await swap({ signed, secret })).code, 401); real.status = 503; assert.equal((await swap(JSON.stringify({ signed, secret }))).code, 502);
    const now = Date.now; Date.now = () => now() + 16 * 60000; assert.equal((await swap({ signed, secret })).code, 400); assert.equal((await cb({ code: 'C', state })).code, 400); Date.now = now;
  }
  real.status = 200; assert.equal((await call(token, '/api/token', { method: 'POST', body: { service: 'mal', refresh: 'OLD' } })).json().access, 'A'); assert.equal(sent.grant_type, 'refresh_token');
  assert.equal((await call(token, '/api/token')).code, 405);
  console.log('sign-in checks passed');
})();
