"""Writes script.lantern/resources/lib/clues.py from tools/clues.txt: what people remember about well-known titles, by AniList id."""
import os, sys
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT + '/script.lantern/resources')
from lib import catalog, smart
C = catalog.Catalog(ROOT + '/data'); rows = C.load(); exact, out = {}, {}
for r in rows: exact.setdefault(smart.norm(r[catalog.TITLE]), r)
for line in open(ROOT + '/tools/clues.txt', encoding='utf-8'):
    title, clues = [x.strip() for x in line.split(' | ')]
    r = exact.get(smart.norm(title)) or next((x for x in rows if '|%s|' % smart.norm(title) in x[catalog.NAMES]), None)
    if r and clues != '-' and r[catalog.ID] not in out: out[r[catalog.ID]] = clues
with open(ROOT + '/script.lantern/resources/lib/clues.py', 'w', encoding='utf-8') as f:
    f.write('"""What people remember about well-known titles, by AniList id. Made by tools/build_clues.py from tools/clues.txt."""\nCLUES = {\n' + ''.join('    %d: %r,\n' % x for x in sorted(out.items())) + '}\n')
print(len(out), 'titles')
