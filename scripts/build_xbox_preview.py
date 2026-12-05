"""Build the separate Windows test app: pip install -r requirements.txt pyinstaller pywebview."""
from pathlib import Path
from importlib import metadata
import shutil
import struct
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
NAME = 'XboxCloudPreview'


def icon(path):
    # A separate cloud mark for the modified preview, not the upstream product logo.
    size = 64
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            cloud = (17 <= x <= 48 and 30 <= y <= 43 or (x-22)**2+(y-32)**2 < 10**2
                     or (x-33)**2+(y-26)**2 < 12**2 or (x-45)**2+(y-34)**2 < 9**2)
            rows.extend((255,255,255,255) if cloud else (16,124,16,255))
    def chunk(name, raw):
        return struct.pack('>I',len(raw))+name+raw+struct.pack('>I',zlib.crc32(name+raw))
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')
    path.write_bytes(struct.pack('<3H4B2H2I',0,1,1,size,size,0,0,1,32,len(png),22)+png)


def main():
    if sys.platform != 'win32' or struct.calcsize('P') != 8:
        raise SystemExit('Build this preview on Windows x64.')
    build = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'build_out/xbox-preview'
    build.mkdir(parents=True,exist_ok=True)
    staged = {}
    for name,source in [('vendor',ROOT/'vendor'),('workers',ROOT/'engine/workers'),
                        ('broker',ROOT/'engine/xbox_cloud/windows')]:
        staged[name] = build/('data-'+name)
        shutil.copytree(source,staged[name],dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.pyo'))
    ui = build/'ui'
    shutil.copytree(ROOT/'ui',ui,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    notice = ('Xbox Cloud Preview is a modified version of Save Garage, not an official release. '
              'NotHGM does not make, check or support this build.')
    attribution = 'Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)'
    legal = f'<p data-no-i18n>{notice}<br><a href="https://github.com/NotHGM/save-garage" target="_blank" rel="noopener">{attribution}</a></p>'
    index = (ui/'index.html').read_text('utf-8')
    index = index.replace('<title>Save Garage</title>',f'<title>{NAME}</title>')
    index = index.replace('href="art/icon.svg"','href="art/xbox-preview.svg"')
    index = index.replace('<img src="art/wordmark.svg" alt="Save Garage" width="182" height="30">',
                          '<span class="preview-brand"><img src="art/xbox-preview.svg" width="32" height="32" alt=""> Xbox Cloud Preview</span>')
    index = index.replace('<footer class="foot">','<footer class="foot">'+legal)
    index = index.replace('</head>','<style>.preview-brand{display:flex;align-items:center;gap:10px;font-size:24px;font-weight:700}#update,#support-pill,.support-link{display:none!important}</style></head>')
    (ui/'index.html').write_text(index,'utf-8',newline='\n')
    (ui/'art/xbox-preview.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#107c10"/><path d="M19 44a11 11 0 1 1 2-22 13 13 0 0 1 25 3 10 10 0 0 1 1 19Z" fill="white"/></svg>','utf-8')
    js=(ui/'app.js').read_text('utf-8')
    js=js.replace('<div class="credits">','<div class="credits">'+legal)
    (ui/'app.js').write_text(js,'utf-8',newline='\n')
    i18n=(ui/'i18n.js').read_text('utf-8')
    (ui/'i18n.js').write_text(i18n.replace("document.title = 'Save Garage'",f"document.title = '{NAME}'"),'utf-8',newline='\n')
    readme=build/'README.md'
    readme.write_text(f'# Xbox Cloud Preview\n\n{notice}\n\n{attribution}\n\n'
                      'Run XboxCloudPreview.exe. Sign in to the Windows Xbox app, choose Xbox in the app, '
                      'check and explicitly confirm the account, then download. Close the console game and wait '
                      'for cloud sync before transferring. Keep a local backup. Official automatic updates are disabled '
                      'for this preview. Runtime data is stored under LocalAppData/XboxCloudPreview.\n\n'
                      'The corresponding source and build scripts are in the accompanying PR source archive. '
                      'See LICENSE, NOTICE and CREDITS.md.\n','utf-8')
    ico=build/'preview.ico';icon(ico)
    args=[sys.executable,'-m','PyInstaller',str(ROOT/'scripts/xbox_preview.py'),'--name',NAME,
          '--noconsole','--onedir','--noconfirm','--clean','--icon',str(ico),
          '--distpath',str(build/'dist'),'--workpath',str(build/'work'),'--specpath',str(build),
          '--paths',str(ROOT/'engine'),'--collect-all','cryptography','--collect-all','psutil',
          '--collect-all','webview','--hidden-import','app','--hidden-import','bootstrap',
          '--hidden-import','xbox_cloud.controller']
    data=[(staged['vendor'],'vendor'),(ui,'ui'),(staged['workers'],'engine/workers'),
          (staged['broker'],'xbox_cloud/windows'),(ROOT/'LICENSE','.'),
          (ROOT/'NOTICE','.'),(ROOT/'CREDITS.md','.'),(readme,'.')]
    for source,dest in data:
        args+=['--add-data',f'{source};{dest}']
    subprocess.run(args,check=True,cwd=ROOT)
    for source in (ROOT/'LICENSE',ROOT/'NOTICE',ROOT/'CREDITS.md',readme):
        shutil.copyfile(source,build/'dist'/NAME/source.name)
    runtime = ('cryptography','cffi','pycparser','psutil','pywebview','bottle','proxy_tools','pythonnet',
               'clr_loader','typing_extensions','anyio','exceptiongroup','idna','certifi','httpx','httpcore','h11')
    licences = build/'dist'/NAME/'licenses'
    for name in runtime:
        dist = metadata.distribution(name)
        for entry in dist.files or ():
            parts = Path(entry).parts
            if not any(x.endswith('.dist-info') for x in parts):
                continue
            if not ('licenses' in parts or Path(entry).name.upper().startswith(('LICENSE','COPYING','NOTICE'))):
                continue
            source = Path(dist.locate_file(entry))
            if source.is_file():
                target = licences/name/Path(entry).name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,target)
    python_license = Path(sys.base_prefix)/'LICENSE.txt'
    if python_license.is_file():
        shutil.copyfile(python_license,licences/'LICENSE-Python.txt')
    # proxy_tools 0.1.0 omits its upstream BSD notice from both wheel and sdist.
    (licences/'proxy_tools').mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'scripts/licenses/proxy_tools-LICENSE.txt',licences/'proxy_tools/LICENSE.txt')
    shutil.make_archive(str(build/NAME)+'-Windows-x64','zip',build/'dist')
    print(build/(NAME+'-Windows-x64.zip'))


if __name__ == '__main__':
    main()
