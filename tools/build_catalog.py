"""Makes data/titles-1.json.gz from the open anime-offline-database: python3 tools/build_catalog.py anime-offline-database-minified.json
It keeps the titles AniList also has, with names in our alphabet, and leaves out adult ones, pictures and links.
For a newer edition raise the number in the name here and in script.lantern/resources/lib/catalog.py."""
import collections, gzip, json, os, re, sys
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT + '/script.lantern/resources')
from lib import smart
ADULT = {'hentai', 'plot with porn', 'lolicon', 'shotacon'}        # the other tags of that kind are on many ordinary titles. AniList has the last word on what is shown
DULL = re.compile(r' -- |^(new|place|time|present|past|future|earth|asia|japan|tropes|ending|manga|novel|game|sequel|original work|stereotypes|storytelling|dynamic|elements|setting|themes?|target audience|content indicators|based on .*|.* production|.*animation|cg.*|.*cgi)$')
FORMAT = {'TV': 'TV', 'MOVIE': 'MOVIE', 'OVA': 'OVA', 'ONA': 'ONA', 'SPECIAL': 'SPECIAL'}
STATUS = {'FINISHED': 'FINISHED', 'ONGOING': 'RELEASING', 'UPCOMING': 'NOT_YET_RELEASED'}
number = lambda x, site: next((int(m.group(1)) for m in (re.search(site + r'/anime/(\d+)$', s) for s in x['sources']) if m), 0)

d = json.load(open(sys.argv[1], encoding='utf-8'))
rows = [(number(x, r'anilist\.co'), x) for x in d['data'] if x['type'] in FORMAT and not ADULT & set(x['tags'])]
rows = sorted(((i, x) for i, x in rows if i), key=lambda r: (-len(r[1]['sources']), -((r[1].get('score') or {}).get('median') or 0), r[0]))
count = collections.Counter(t for _, x in rows for t in x['tags'] if not DULL.search(t))
tags = [t for t, n in count.most_common() if n >= 12]
sign = {t: chr(0x100 + n) for n, t in enumerate(tags)}
out = []
for i, x in rows:
    names = []
    for n in [x['title']] + sorted(x['synonyms'], key=len):
        k = smart.norm(n)
        if k.isascii() and 2 < len(k) < 90 and k not in names and len(names) < 14:
            names.append(k)
    if names:
        out.append([i, number(x, r'myanimelist\.net'), x['title'], '|%s|' % '|'.join(names), list(FORMAT).index(x['type']), x['episodes'], round((x.get('duration') or {}).get('value', 0) / 60),
                    x['animeSeason'].get('year') or 0, round(10 * (x.get('score') or {}).get('median', 0)), len(x['sources']), STATUS.get(x['status'], ''), ''.join(sign[t] for t in x['tags'] if t in sign)])
made = {'source': d['repository'], 'edition': d['lastUpdate'], 'license': d['license'], 'formats': list(FORMAT), 'tags': tags, 'rows': out,
        'notice': 'Contains information from anime-offline-database, made available under the Open Database License (ODbL). This trimmed version is under the same license.'}
with gzip.GzipFile(ROOT + '/data/titles-1.json.gz', 'wb', 9, mtime=0) as f:
    f.write(json.dumps(made, ensure_ascii=False, separators=(',', ':')).encode())
print(len(out), 'titles', len(tags), 'tags', os.path.getsize(ROOT + '/data/titles-1.json.gz'), 'bytes')
