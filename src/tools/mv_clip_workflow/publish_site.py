"""Stage the v1 Pages site and export the build inputs. No git or network access."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import shutil
import zipfile

from build_release import HERE, ROOT, OUTPUT, STANDARD, WINDOWS, SUMS, VERSION, build

REPO = 'https://github.com/cityedge/mv-clip-workflow'


def downloads(lang):
    labels = ('標準セット', 'Windows版 Generator のみ', '旧版 v0.7.0') if lang=='ja' else (
        'Standard package', 'Windows · Generator only', 'Legacy v0.7.0')
    base = f'{REPO}/releases/download/{VERSION}/'
    links = [(base+STANDARD+'.zip', labels[0]+' '+VERSION+' · ZIP'),
             (base+WINDOWS+'.zip', labels[1]+' '+VERSION+' · ZIP'),
             (base+SUMS, 'SHA-256'), (REPO+'/releases/tag/v0.7.0', labels[2])]
    return '<div class="actions downloads">'+''.join(
        f'<a class="action" href="{url}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'
        for url,label in links)+'</div>\n'


def site(out, dest):
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'.nojekyll').touch()
    with zipfile.ZipFile(out/(STANDARD+'.zip')) as archive:
        for path in archive.namelist():
            data = archive.read(path)
            if path=='MV_Clip_Prep.html':
                path='index.html'
            elif path=='manual.html':
                html = data.decode().replace('href="MV_Clip_Prep.html"', 'href="index.html"')
                for lang in ('ja','en'):
                    start = html.index(f'<article lang="{lang}"')
                    pos = html.index('<div class="actions">',start)
                    html = html[:pos]+downloads(lang)+html[pos:]
                data = html.encode()
            elif path=='README.md':
                data=data.replace(b'MV_Clip_Prep.html',b'index.html')
            target=dest/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    # Preserve the URL linked by pre-v1 project notes.
    shutil.copyfile(dest/'examples/mv-video-plan.example.json',dest/'mv-video-plan.example.json')


def export(destination):
    if ROOT.name=='src' or destination.resolve().is_relative_to(ROOT):
        raise ValueError('Run export from the development workspace into a separate release checkout')
    files=(HERE/'release-inputs.txt').read_text('utf-8').splitlines()
    files+=['tools/mv_clip_workflow/'+name for name in ('publish_site.py','release-inputs.txt')]
    for name in files:
        src=ROOT/name
        if not src.is_file() or not src.resolve().is_relative_to(ROOT) or '..' in src.parts:
            raise ValueError(name)
        target=destination/'src'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,target)
    site(OUTPUT,destination/'docs')


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--export',type=Path)
    args=parser.parse_args()
    if args.export:
        export(args.export)
    else:
        build()
        site(OUTPUT,ROOT.parent/'docs' if ROOT.name=='src' else OUTPUT/'pages')
