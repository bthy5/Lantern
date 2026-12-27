// Checks the helper site against a pretend MyAnimeList. Run: node tools/test_helper.js
const assert = require('assert'), fn = require('../helper/api/mal.js');
let asked = [], answer;
global.fetch = async (url, o) => { asked.push([url, o.headers['X-MAL-CLIENT-ID']]); const [status, body] = answer(url); return { ok: status === 200, status, json: async () => body }; };
const call = async (url, method = 'GET') => { asked = []; const h = {}; let out; const res = { setHeader: (k, v) => h[k] = v, end: b => out = b };
  await fn({ url, method }, res); assert(!out.includes('SECRETID')); return [res.statusCode, JSON.parse(out), h]; };
(async () => {
  delete process.env.MAL_CLIENT_ID;
  assert.deepStrictEqual((await call('/api/mal')).slice(0, 2), [200, { lantern: 'mal', ready: false }]);
  assert.equal((await call('/api/mal?user=me'))[0], 503);
  process.env.MAL_CLIENT_ID = ' SECRETID\n';
  assert.equal((await call('/api/mal'))[1].ready, true);
  for (const bad of ['', 'a', '../anime', 'x%2Fy', '@me', 'a'.repeat(30)]) { assert.equal((await call('/api/mal?user=' + bad))[0], 400, bad); assert.equal(asked.length, 0); }
  assert.equal((await call('/api/mal?user=me', 'POST'))[0], 405);
  const row = (id, status, score, n) => ({ node: { id }, list_status: { status, score, num_episodes_watched: n } });
  answer = u => u.includes('offset') ? [200, { data: [row(2, 'watching', 0, 3)], paging: { next: 'https://evil.example/' } }]
    : [200, { data: [row(1, 'completed', 9, 12)], paging: { next: 'https://api.myanimelist.net/v2/users/me_1/animelist?offset=1000' } }];
  const [code, body, head] = await call('/api/mal?user=me_1');
  assert.deepStrictEqual([code, body], [200, { entries: [[1, 'completed', 9, 12], [2, 'watching', 0, 3]] }]);
  assert.deepStrictEqual((await call('/api/mal?user=me_1&dates=1'))[1].entries[0], [1, 'completed', 9, 12, '']); asked.splice(2);
  assert.equal(asked.length, 2); assert(asked.every(a => a[1] === 'SECRETID')); assert(head['Cache-Control'].includes('s-maxage=600'));
  for (const [got, want] of [[404, 404], [403, 403], [500, 502]]) { answer = () => [got, {}]; const r = await call('/api/mal?user=me'); assert.equal(r[0], want); assert.equal(r[2]['Cache-Control'], 'no-store'); }
  answer = () => { throw new Error('down'); }; assert.equal((await call('/api/mal?user=me'))[0], 502);
  console.log('helper checks passed');
})();
