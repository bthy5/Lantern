// Step 1: the phone comes here from the TV's page and is passed on to MyAnimeList or AniList to sign in.
const S = require('../lib/signin.js');

module.exports = async (req, res) => {
  const q = new URL(req.url, 'http://x').searchParams, service = q.get('service');
  if (S.cors(req, res)) return;
  if (req.method !== 'GET') return S.json(res, 405, { error: 'GET only' });
  if (service === null) return S.json(res, 200, { mal: S.ready('mal'), anilist: S.ready('anilist') });
  if (!S.ready(service)) return S.page(res, 404, 'Signing in to that service is not set up yet.');
  const print = q.get('print') || '', back = q.get('back') || '';
  if (!/^[A-Za-z0-9_-]{43}$/.test(print) || !S.HOME.test(back)) return S.page(res, 400, 'This link is not complete. Scan the code on your TV again.');
  const state = S.seal(service, { kind: 'state', print, back });
  const to = new URL(S.SERVICES[service].authorize);
  const add = { response_type: 'code', client_id: S.env(S.SERVICES[service].id), redirect_uri: S.callback(), state };
  if (service === 'mal') Object.assign(add, { code_challenge: S.verifier(print), code_challenge_method: 'plain' });
  for (const [k, v] of Object.entries(add)) to.searchParams.set(k, v);
  // the cookie ties the answer to this phone
  return S.go(res, to.href, 'lantern=' + state + '; Path=/api/callback; Max-Age=900; HttpOnly; Secure; SameSite=Lax');
};
