// Step 2: the service sends the phone back here. The one-time code is sealed and handed to the TV.
const S = require('../lib/signin.js');

module.exports = async (req, res) => {
  const q = new URL(req.url, 'http://x').searchParams;
  const cookie = ((req.headers.cookie || '').match(/(?:^|;\s*)lantern=([A-Za-z0-9._-]+)/) || [])[1];
  const returned = q.get('state');
  const state = cookie && (!returned || returned === cookie) ? S.unseal(cookie, 'state') : null;
  if (!state) return S.page(res, 400, 'That took too long, or it was opened in a different browser. Scan the code on your TV again.');
  const clear = 'lantern=; Path=/api/callback; Max-Age=0; HttpOnly; Secure; SameSite=Lax';
  const code = q.get('code');
  if (!code || code.length > 4000) return S.go(res, state.back + '?declined=' + state.service, clear);
  return S.go(res, state.back + '?signed=' + S.seal(state.service, { kind: 'code', print: state.print, code }), clear);
};
