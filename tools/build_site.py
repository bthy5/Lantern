"""Builds the browser version of Lantern: python3 tools/build_site.py OUT PYODIDE
OUT: the folder to fill. PYODIDE: the unpacked pyodide-core of the version below. The screens and the Python come from the
app and the add-on; web/ holds only what a browser needs on top."""
import hashlib, io, json, os, re, shutil, struct, sys, zipfile, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYODIDE = '0.27.7'      # Python 3.12. Also in .github/workflows/pages.yml, with the fingerprint of the download
LIBS = 'accounts api ask catalog choice clues dubs foryou home legal lists match people phone playing progress qr smart swap year'.split()
at = lambda *p: os.path.join(ROOT, *p)
read = lambda *p: open(at(*p), encoding='utf-8').read()


def version():
    return re.search(r'name="Lantern" version="([\d.]+)"', read('script.lantern', 'addon.xml')).group(1)


def core():
    """The Python, as one file."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        put = lambda name, data: z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        put('lantern/__init__.py', '')
        for n in LIBS:
            put('lantern/%s.py' % n, read('script.lantern/resources/lib/%s.py' % n))
        for n in ('lantern_app', 'kodi'):
            put(n + '.py', read('app/src/main/python/%s.py' % n))
        put('web_app.py', read('web/web_app.py'))
        put('lantern/NOTICES.txt', notices())
    return out.getvalue()


def notices():
    """The licenses of what is in the browser version."""
    return read('web/notices.txt')


def main(out, engine):
    v = version()
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out + '/pyodide')
    parts = ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']
    if '"%s"' % PYODIDE not in open(engine + '/package.json').read():
        raise SystemExit('PYODIDE has to be version ' + PYODIDE)
    for f in parts:
        shutil.copy(os.path.join(engine, f), out + '/pyodide/' + f)
    write = lambda name, data: open(os.path.join(out, name), 'wb').write(data.encode() if isinstance(data, str) else data)
    for f in ('app.js', 'icons.js', 'app.css'):
        write(f, read('app/src/main/assets/web', f))
    for f in ('web.js', 'web.css', 'worker.js'):
        write(f, read('web', f))
    for f in os.listdir(at('web/icons')):
        shutil.copy(at('web/icons', f), os.path.join(out, f))
    code = core()
    build = v + '-' + hashlib.sha256(code + read('web/worker.js').encode()).hexdigest()[:8]
    write('core-%s.zip' % build, code)
    shutil.copy(at('data/titles-1.json.gz'), out)
    # with the content's own mark, or a browser may mix the files of two versions
    mark = lambda f: hashlib.sha256(open(os.path.join(out, f), 'rb').read()).hexdigest()[:10]
    page = read('web/index.html').replace('@VERSION@', build)
    page = re.sub(r'(src|href)="((?:app|web|icons)\.(?:js|css))"', lambda m: '%s="%s?%s"' % (m.group(1), m.group(2), mark(m.group(2))), page)
    write('index.html', page)
    write('manifest.webmanifest', read('web/manifest.webmanifest'))
    files = ['./'] + re.findall(r'(?:src|href)="((?:app|web|icons)\.(?:js|css)\?\w+)"', page) + ['worker.js?v=' + build, 'core-%s.zip' % build, 'manifest.webmanifest', 'icon-192.png']
    write('sw.js', read('web/sw.js').replace('@VERSION@', v + '-' + hashlib.sha256(page.encode()).hexdigest()[:8]).replace('@PYODIDE@', PYODIDE).replace('@FILES@', json.dumps(files)).replace('@PARTS@', json.dumps(['pyodide/' + f for f in parts])))
    write('.nojekyll', '')
    print('Lantern %s for browsers: %.1f MB' % (v, sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs) / 1e6))


if __name__ == '__main__':
    main(*sys.argv[1:3])
