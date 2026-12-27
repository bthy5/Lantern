// Looks up one person's public MyAnimeList anime list for Lantern.
// The client ID stays in this site's private settings (MAL_CLIENT_ID) and is never sent to anyone but MyAnimeList.
// Nothing is stored, cached or logged here.
const S = require('../lib/signin.js');
const BASE = 'https://api.myanimelist.net/v2/';

module.exports = async (req, res) => {
  if (S.cors(req, res)) return;
  const id = (process.env.MAL_CLIENT_ID || '').trim();
  const reply = (code, body) => {
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Cache-Control', 'no-store');
    res.statusCode = code;
    res.end(JSON.stringify(body));
  };
  if (req.method !== 'GET') return reply(405, { error: 'GET only' });
  const asked = new URL(req.url, 'http://x').searchParams;
  const user = asked.get('user'), dates = asked.get('dates') === '1';      // older Lanterns expect no fifth value
  if (user === null) return reply(200, { lantern: 'mal', ready: Boolean(id) });
  if (!/^[A-Za-z0-9_-]{2,20}$/.test(user)) return reply(400, { error: 'That is not a MyAnimeList name' });
  if (!id) return reply(503, { error: 'MAL_CLIENT_ID is not set' });

  const entries = [];
  let url = BASE + 'users/' + user + '/animelist?fields=list_status&limit=1000';
  try {
    for (let n = 0; url && n < 12; n++) {
      const r = await fetch(url, { headers: { 'X-MAL-CLIENT-ID': id }, signal: AbortSignal.timeout(12000) });
      if (!r.ok) return reply([400, 401, 403, 404, 429].includes(r.status) ? r.status : 502, { error: 'MyAnimeList answered ' + r.status });
      const page = await r.json();
      for (const { node, list_status: s } of page.data || []) {
        if (node && s) entries.push([node.id, s.status, s.score || 0, s.num_episodes_watched || s.num_watched_episodes || 0].concat(dates ? [s.finish_date || ''] : []));
      }
      url = page.paging && page.paging.next;
      if (url && !url.startsWith(BASE)) url = null;
    }
  } catch (e) {
    return reply(502, { error: 'MyAnimeList did not answer' });
  }
  return reply(200, { entries });      // never cached: MyAnimeList does not allow keeping people's lists on a server
};
