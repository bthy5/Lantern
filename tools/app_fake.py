"""Made-up answers from AniList for tools/app_dev.py, from the same titles as the Kodi checks."""
import io, json, os, tempfile, time
import harness as K


def install(L, H):
    for m in K.M:
        i = m['id']; m['coverImage'] = {k: '/art/p/%d' % i for k in ('extraLarge', 'large', 'medium')}; m['bannerImage'] = '/art/b/%d' % i
    now = time.time(); spy = K.M[18]; spy.update(status='RELEASING', episodes=24, nextAiringEpisode={'episode': 9, 'airingAt': int(now + 86400)})
    K.M[0]['episodes'] = 28
    real = K.fake_post
    def post(self, q, v, token=''):
        d = real(self, q, v, token)
        if v.get('id_in') and self.catalog.load():        # titles from the real catalog, with made-up pictures
            rows, have = {r[0]: r for r in self.catalog.load()}, {m['id'] for m in d['Page']['media']}
            d['Page']['media'] = d['Page']['media'] + [dict(self.catalog.light(rows[i]), synonyms=[], description='Made up.', bannerImage='/art/b/%d' % (i % 97), coverImage={k: '/art/p/%d' % (i % 97) for k in ('extraLarge', 'large', 'medium')}) for i in v['id_in'] if i in rows and i not in have]
        if 'Media(id' in q:
            d['Media']['externalLinks'] = [{'site': 'Crunchyroll', 'url': 'https://www.crunchyroll.com/x', 'type': 'STREAMING', 'color': '#F88B24'}, {'site': 'HIDIVE', 'url': 'https://www.hidive.com/x', 'type': 'STREAMING', 'color': '#03A9F4'},
                                             {'site': 'Official Site', 'url': 'https://title.example/', 'type': 'INFO', 'language': 'Japanese'}]
        return d
    L.api_mod.Api._post = post
    L.api_mod.Api.build_index = lambda self, **k: L.api_mod.write_json(self.index_path, K.M)
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump({'dubbed': [m['idMal'] for m in K.M if m['id'] % 3] + list(range(90000, 91200)), 'incomplete': []}, f); f.close()
    L.dubs.LIST = 'file://' + f.name
    L.lists.helper_address = lambda folder, now=None: ''
    def art(p):
        _, _, kind, i = p.split('/'); b = io.BytesIO()
        K.art('%s:%s' % (kind, i), *((400, 600) if kind == 'p' else (1200, 520))).convert('RGB').save(b, 'JPEG', quality=80); return b.getvalue()
    H.art = staticmethod(art)
