// Shared by the sign-in pages. Nothing is stored or logged on this site.
//
// The TV makes a secret and sends only its fingerprint (hash) with the sign-in link. The service sends its one-time code
// back here; it is sealed with the fingerprint and passed through the phone to the TV. The TV opens it by sending the
// sealed code and its secret straight to /api/token. A sealed code seen on the way is useless without that secret.
const crypto = require('crypto');

const env = k => (process.env[k] || '').trim();
const SERVICES = {
  mal: { id: 'MAL_CLIENT_ID', secret: 'MAL_CLIENT_SECRET', authorize: 'https://myanimelist.net/v1/oauth2/authorize', token: 'https://myanimelist.net/v1/oauth2/token' },
  anilist: { id: 'ANILIST_CLIENT_ID', secret: 'ANILIST_CLIENT_SECRET', authorize: 'https://anilist.co/api/v2/oauth/authorize', token: 'https://anilist.co/api/v2/oauth/token' },
};
const ready = s => Boolean(SERVICES[s] && env(SERVICES[s].id) && env(SERVICES[s].secret));
const key = s => crypto.createHash('sha256').update('lantern-seal:' + s + ':' + env(SERVICES[s].secret)).digest();

function seal(service, data) {
  const iv = crypto.randomBytes(12), c = crypto.createCipheriv('aes-256-gcm', key(service), iv);
  const body = Buffer.concat([c.update(JSON.stringify({ ...data, until: Date.now() + 15 * 60000 })), c.final()]);
  return service + '.' + Buffer.concat([iv, c.getAuthTag(), body]).toString('base64url');
}
function unseal(text, kind) {
  try {
    const [service, rest] = String(text).split('.'), b = Buffer.from(rest, 'base64url');
    if (!ready(service)) return null;
    const d = crypto.createDecipheriv('aes-256-gcm', key(service), b.subarray(0, 12), { authTagLength: 16 });
    d.setAuthTag(b.subarray(12, 28));
    const data = JSON.parse(Buffer.concat([d.update(b.subarray(28)), d.final()]));
    return data.kind === kind && data.until > Date.now() ? { ...data, service } : null;
  } catch (e) { return null; }
}
// MyAnimeList wants the same long text at both ends of a sign-in. This one can be worked out only here.
const verifier = print => crypto.createHmac('sha256', key('mal')).update(print).digest('hex');
const fingerprint = secret => crypto.createHash('sha256').update(String(secret)).digest('base64url');

// Only a device on a home network can be sent the result, or Lantern's own page on GitHub.
const WEB = 'https://bthy5.github.io', WEB_PAGE = WEB + '/Lantern/';
const LAN = /^http:\/\/(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}:\d{2,5}\/[A-Za-z0-9_-]{8,40}$/;
const HOME = { test: back => back === WEB_PAGE || LAN.test(back) };
/** Lets Lantern's page, and no other, read the answer. True if the browser was only asking whether it may. */
function cors(req, res) {
  res.setHeader('Vary', 'Origin');
  if ((req.headers || {}).origin !== WEB) return false;
  for (const [k, v] of Object.entries({ 'Access-Control-Allow-Origin': WEB, 'Access-Control-Allow-Methods': 'GET, POST', 'Access-Control-Allow-Headers': 'content-type, authorization', 'Access-Control-Max-Age': '7200' })) res.setHeader(k, v);
  if (req.method !== 'OPTIONS') return false;
  res.statusCode = 204;
  res.end();
  return true;
}
// The address of this site as registered with the services. VERCEL_PROJECT_PRODUCTION_URL is set by Vercel.
const callback = () => 'https://' + (env('PUBLIC_HOST') || env('VERCEL_PROJECT_PRODUCTION_URL') || 'lantern-helper.vercel.app') + '/api/callback';

function send(res, code, type, body, extra) {
  res.statusCode = code;
  for (const [k, v] of Object.entries({ 'Content-Type': type + '; charset=utf-8', 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', ...extra })) res.setHeader(k, v);
  res.end(body);
}
const json = (res, code, data) => send(res, code, 'application/json', JSON.stringify(data));
const page = (res, code, text) => send(res, code, 'text/html', '<!DOCTYPE html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Lantern</title>' +
  '<body style="background:#10191c;color:#f3eee3;font:17px/1.5 system-ui;padding:24px"><h1 style="font-size:24px">Lantern</h1><p>' + text + '</p>');
const go = (res, url, cookie) => send(res, 302, 'text/html', '', { Location: url, ...(cookie ? { 'Set-Cookie': cookie } : {}) });

module.exports = { SERVICES, env, ready, seal, unseal, verifier, fingerprint, HOME, WEB, cors, callback, send, json, page, go };
