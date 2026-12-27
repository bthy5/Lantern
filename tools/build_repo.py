"""Packages both add-ons and writes the feed Kodi reads. To release: raise the version in
script.lantern/addon.xml, run this, commit and push.

Give it the output folder of build_skin_addon.py to package the skin again as well. Without one,
the skin zips already in repo/ stay as they are. Kodi picks the skin version that fits it."""
import glob, hashlib, os, re, shutil, sys, zipfile
SKIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.dont_write_bytecode = True; sys.path.insert(0, 'script.lantern/resources')
from lib import legal
open('PRIVACY.md', 'w', encoding='utf-8').write(legal.markdown())
feed = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
skins = sorted(glob.glob(SKIN + '/*/skin.lantern')) if SKIN else []
if skins:
    shutil.rmtree('repo/skin.lantern', ignore_errors=True)
for folder in ['script.lantern', 'repository.lantern'] + skins:
    a = os.path.basename(folder)
    xml = open(folder + '/addon.xml', encoding='utf-8').read()
    version = re.search(r'<addon\b[^>]*\bversion="([\d.]+)"', xml).group(1)
    out = 'repo/' + a
    os.makedirs(out, exist_ok=True)
    path = '%s/%s-%s.zip' % (out, a, version)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(folder):
            dirs[:] = sorted(x for x in dirs if x != '__pycache__')
            for f in sorted(files):
                info = zipfile.ZipInfo(os.path.join(a, os.path.relpath(os.path.join(d, f), folder)), (2026, 1, 1, 0, 0, 0))   # same input, same zip
                info.external_attr, info.compress_type = 0o644 << 16, zipfile.ZIP_DEFLATED
                z.writestr(info, open(os.path.join(d, f), 'rb').read())
    open(path + '.sha256', 'w').write(hashlib.sha256(open(path, 'rb').read()).hexdigest())
    for f in re.findall(r'<(?:icon|fanart)>(.*?)<', xml):
        os.makedirs(os.path.dirname(os.path.join(out, f)), exist_ok=True)
        shutil.copy(os.path.join(folder, f), os.path.join(out, f))
    feed += re.sub(r'<\?xml.*?\?>\s*', '', xml).strip() + '\n'
    if a.startswith('repository'):
        shutil.copy(path, 'lantern.zip')
    print(path)
if not skins:
    for z in sorted(glob.glob('repo/skin.lantern/*.zip')):
        feed += re.sub(r'<\?xml.*?\?>\s*', '', zipfile.ZipFile(z).read('skin.lantern/addon.xml').decode('utf-8')).strip() + '\n'
feed += '</addons>\n'
open('repo/addons.xml', 'w', encoding='utf-8').write(feed)
open('repo/addons.xml.md5', 'w').write(hashlib.md5(feed.encode()).hexdigest())
