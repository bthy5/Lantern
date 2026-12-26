"""Packages both add-ons and writes the feed Kodi reads. To release: raise the version in
script.lantern/addon.xml, run this, commit and push."""
import hashlib, os, re, shutil, zipfile
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
feed = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
for a in ('script.lantern', 'repository.lantern'):
    xml = open(a + '/addon.xml', encoding='utf-8').read()
    version = re.search(r'<addon\b[^>]*\bversion="([\d.]+)"', xml).group(1)
    out = 'repo/' + a
    os.makedirs(out, exist_ok=True)
    path = '%s/%s-%s.zip' % (out, a, version)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(a):
            dirs[:] = sorted(x for x in dirs if x != '__pycache__')
            for f in sorted(files):
                info = zipfile.ZipInfo(os.path.join(d, f), (2026, 1, 1, 0, 0, 0))   # same input, same zip
                info.external_attr, info.compress_type = 0o644 << 16, zipfile.ZIP_DEFLATED
                z.writestr(info, open(os.path.join(d, f), 'rb').read())
    open(path + '.sha256', 'w').write(hashlib.sha256(open(path, 'rb').read()).hexdigest())
    for f in ('icon.png', 'fanart.jpg'):
        shutil.copy(a + '/' + f, out)
    feed += re.sub(r'<\?xml.*?\?>\s*', '', xml).strip() + '\n'
    if a.startswith('repository'):
        shutil.copy(path, 'lantern.zip')
    print(path)
feed += '</addons>\n'
open('repo/addons.xml', 'w', encoding='utf-8').write(feed)
open('repo/addons.xml.md5', 'w').write(hashlib.md5(feed.encode()).hexdigest())
