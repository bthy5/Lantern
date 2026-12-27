// Step 3: the TV swaps the sealed code and its own secret for access. Also renews access that is about to end.
const S = require('../lib/signin.js');

module.exports = async (req, res) => {
  if (S.cors(req, res)) return;
  if (req.method !== 'POST') return S.json(res, 405, { error: 'POST only' });
  let b;
  try { b = typeof req.body === 'string' ? JSON.parse(req.body) : req.body; } catch (e) { b = null; }
  if (!b || typeof b !== 'object') return S.json(res, 400, { error: 'Nothing sent' });
  let service, ask;
  if (b.signed) {
    const data = S.unseal(b.signed, 'code');
    if (!data || typeof b.secret !== 'string' || S.fingerprint(b.secret) !== data.print) return S.json(res, 400, { error: 'Not valid any more' });
    service = data.service;
    ask = { grant_type: 'authorization_code', code: data.code, redirect_uri: S.callback() };
    if (service === 'mal') ask.code_verifier = S.verifier(data.print);
  } else if (b.service === 'mal' && typeof b.refresh === 'string' && b.refresh.length < 4000 && S.ready('mal')) {
    service = 'mal';
    ask = { grant_type: 'refresh_token', refresh_token: b.refresh };
  } else return S.json(res, 400, { error: 'Not understood' });
  const at = S.SERVICES[service];
  try {
    const r = await fetch(at.token, {
      method: 'POST', signal: AbortSignal.timeout(15000), headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
      body: new URLSearchParams({ client_id: S.env(at.id), client_secret: S.env(at.secret), ...ask }).toString(),
    });
    if (!r.ok) return S.json(res, r.status >= 500 || r.status === 429 ? 502 : 401, { error: 'The service answered ' + r.status });
    const t = await r.json();
    if (!t.access_token) return S.json(res, 502, { error: 'No access came back' });
    return S.json(res, 200, { service, access: t.access_token, refresh: t.refresh_token || '', expires: Number(t.expires_in) || 0 });
  } catch (e) { return S.json(res, 502, { error: 'The service did not answer' }); }
};
