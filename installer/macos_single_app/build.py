"""Build both Finder disk images with one byte-identical Universal 2.2.3 client.

Build environment: macOS, CPython 3.12, dmgbuild 2.0.0 and Pillow.
Input: verified Universal 1.9.2 vendor libraries and the verified 2.1.5 client DMG and the approved OCR 4.1.2 archive.
"""
import argparse
import base64
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

import dmgbuild
from PIL import Image, ImageDraw, ImageFont

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parents[1]
sys.path.insert(0, str(ROOT))
from installer.bench_bundle import include
BASE_HASH = '4f520e8f5684d067dc6db0ececc8fdb121d505c7f3ed50474798ede40a82c8bc'
APP = 'KienzleDoku record.app'
WIZARD = 'Commander installieren.app'
INSTALLER_VERSION = '2.2.3'
CLIENT_DMG = f'KienzleDoku-{INSTALLER_VERSION}-macOS-Universal-nur-Client.dmg'
SERVER_DMG = f'KienzleDoku-{INSTALLER_VERSION}-macOS-Apple-Silicon-mit-Serverkomponente.dmg'


def run(*args):
    subprocess.run(args, check=True)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def plist(binary, identifier, name):
    return dict(CFBundleExecutable=binary, CFBundleIdentifier=identifier,
                CFBundleDisplayName=name, CFBundleName=name, CFBundlePackageType='APPL',
                CFBundleShortVersionString=INSTALLER_VERSION, CFBundleVersion=INSTALLER_VERSION, CFBundleIconFile='app.icns',
                NSHighResolutionCapable=True, LSMinimumSystemVersion='11.0',
                NSDesktopFolderUsageDescription='KienzleDoku schreibt das technische Einrichtungsprotokoll auf Ihren Schreibtisch.',
                NSLocalNetworkUsageDescription='KienzleDoku verbindet sich mit dem Commander und T2med im Praxisnetz.')


def assemble_client(base, directory):
    src = base/'KienzleDoku.app/Contents/Resources'
    contents = directory / APP / 'Contents'
    res = contents/'Resources'
    payload = res/'payload'
    for folder in (payload, contents/'Helpers', contents/'Frameworks', contents/'MacOS'):
        folder.mkdir(parents=True)
    for path in [*ROOT.glob('kienzledoku*.py'), ROOT/'prompt_documentation.txt', ROOT/'LICENSE', src/'payload/release.json']:
        shutil.copy2(path, payload/path.name)
    shutil.copytree(ROOT/'assets', payload/'assets')
    include('darwin', contents/'Helpers').rename(contents/'Helpers/KienzleBench')
    for name, target in [('libkienzledoku_product.dylib', contents/'Frameworks')]:
        shutil.copy2(src.parent/'Frameworks'/name, target/name)
        (payload/name).symlink_to(os.path.relpath(target/name, payload))
    archs = ['-arch','arm64','-arch','x86_64','-mmacosx-version-min=11.0','-fobjc-arc']
    window = contents/'Helpers/kienzledoku_window'
    window_info = directory/'record-window.plist'
    window_info.write_bytes(plistlib.dumps(dict(CFBundleIdentifier='de.kienzledoku.record.window',
        CFBundleName='KienzleDoku Record', CFBundleExecutable=window.name, CFBundleVersion=INSTALLER_VERSION)))
    run('clang', *archs, '-framework', 'Cocoa', '-framework', 'WebKit',
        '-Xlinker','-sectcreate','-Xlinker','__TEXT','-Xlinker','__info_plist','-Xlinker',window_info,
        ROOT/'native/KienzledokuWindow.m', '-o', window)
    run('codesign','--force','--sign','-','--identifier','de.kienzledoku.record.window',window)
    (payload/window.name).symlink_to(os.path.relpath(window,payload))
    shutil.copytree(src/'vendor',res/'vendor',symlinks=True)
    shutil.copy2(SOURCE/'client.py',res/'client.py')
    shutil.copy2(src/'app.icns',res/'app.icns')
    info = plist('KienzleDoku','de.kienzledoku.client.unified','KienzleDoku record')
    info.update(NSMicrophoneUsageDescription='Record benötigt das Mikrofon für den Audiotest und die Gesprächsaufzeichnung.',
                CFBundleURLTypes=[dict(CFBundleURLName='KienzleDoku T2med',CFBundleTypeRole='Viewer',
                                       CFBundleURLSchemes=['kienzledoku-record'])])
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    run('clang', *archs, '-Wall','-Werror','-framework','Cocoa',SOURCE/'Client.m','-o',contents/'MacOS/KienzleDoku')
    sign(contents.parent)


def sign(app):
    run('codesign','--force','--sign','-',app)
    run('codesign','--verify','--deep','--strict',app)


def assemble_commander(directory):
    contents = directory/WIZARD/'Contents'
    res = contents/'Resources'
    payload = res/'payload'
    payload.mkdir(parents=True)
    (contents/'MacOS').mkdir()
    (res/'commander-installer').touch()
    include('darwin',payload).rename(payload/'KienzleBench')
    shutil.copyfile(ROOT/'docs/universal.md',payload/'universal.md')
    client_resources = directory/APP/'Contents/Resources'
    shutil.copy2(client_resources/'app.icns',res/'app.icns')
    shutil.copy2(client_resources/'payload/release.json',payload/'release.json')
    for path in [*ROOT.glob('kienzledoku*.py'),ROOT/'LICENSE',ROOT/'prompt_documentation.txt',ROOT/'requirements-asr-client.txt']:
        shutil.copy2(path,payload/path.name)
    for name in ('kienzledoku_commander','local-ai-macos','assets','installer','docs/images'):
        shutil.copytree(ROOT/name,payload/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','macos_single_app'))
    shutil.copy2(SOURCE/'debug_bootstrap.py',payload/'installer/debug_bootstrap.py')
    info = plist('commander-installer','de.kienzledoku.installer.commander','Commander installieren')
    info['LSMinimumSystemVersion'] = '14.0'
    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
    run('clang','-arch','arm64','-mmacosx-version-min=14.0','-fobjc-arc','-DKIENZLEDOKU_INSTALLER_DEBUG_DESKTOP=1',
        '-I', ROOT/'native','-framework','Cocoa','-framework','WebKit','-framework','Security',
        SOURCE/'Commander.m','-o', contents/'MacOS/commander-installer')
    sign(contents.parent)


def app_folders(pkg, name):
    c = pkg/name/'Contents'
    (c/'MacOS').mkdir(parents=True)
    (c/'Resources').mkdir()
    return c, c/'Resources'

def module_plist(c, binary, identifier, name, version):
    info=plist(binary,identifier,name)
    info.update(CFBundleShortVersionString=version,CFBundleVersion=version,LSMinimumSystemVersion='12.0')
    (c/'Info.plist').write_bytes(plistlib.dumps(info))

# Already signed component packages. Same version numbers may have different bytes.
PREBUILT = {
    'connect': '31036f5c310dbb538ad516337ec66b55737e1b40d1292301c39f30f8c9d06da0',
    'sms': '015b9e0ad6c2dfe9454107c8edf720093e696a8d9c18c5d0c5791b18dfa4bcda',
    'befundwand': 'ab4dc2ab35636b14f0bc69fd6ee93f6b273c50e1e00d2799f1679a5f00a26878',
    'diktat': '1107d9b4d833ebcbcb08120fdc5bcea0e1dd470da110ac616d09d49323cd5c62',
    'ocr': '02a98f1cd16e3494ff4c9c2a349a4171be143d350865e8783f8c97ed8f93824f',
}


# PHP code is shared by all Mac users. Never alter any runtime or credential file.
SMS_CODE = ('telepraxis-sms-queue.php', 'telepraxis-sms-worker.php')


def import_packages(project, work, previous):
    import json
    catalog = json.loads((previous/'catalog.json').read_text())
    ocr = project.parent/'kienzledoku-ocr/dist/kienzledoku-ocr-4.1.2-macos-arm64.zip'
    target=work/'imported'
    target.mkdir(exist_ok=True)
    for id,expected in PREBUILT.items():
        name=NAMES[id]
        source=ocr if id=='ocr' else previous/(name+'.zip')
        if sha(source)!=expected:
            raise ValueError('Abweichendes Modularchiv '+name)
        archive=target/(name+'.zip')
        shutil.copyfile(source,archive)
        if sha(archive)!=expected: raise ValueError(name)
        run('ditto','-x','-k',archive,work/'pkgs')
        app=work/'pkgs'/name
        run('codesign','--verify','--strict','--deep',app)
        info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
        if id == 'sms':
            for file in SMS_CODE:
                script=app/'Contents/Resources/vendor'/file
                if script.is_symlink() or not script.is_file() or not script.resolve().is_relative_to(app.resolve()):
                    raise ValueError('SMS-Code nicht eindeutig erkannt.')
                if script.stat().st_mode & 0o777 != 0o644:
                    raise ValueError('Abweichende SMS-Dateirechte.')
        if id == 'ocr':
            if (info['CFBundleIdentifier'],info['CFBundleShortVersionString'],info['CFBundleExecutable']) != (
                    'de.kienzledoku.ocr','4.1.2','kienzledoku-ocr'):
                raise ValueError('Abweichendes OCR-Modul.')
        else:
            meta=catalog[id]
            if (meta['sha256'],meta['name'],meta['version'],meta['identifier'],meta['executable'])!=(
                expected,name,info['CFBundleShortVersionString'],info['CFBundleIdentifier'],info['CFBundleExecutable']):
                raise ValueError('Abweichender Katalogeintrag '+name)


def modules(project,work):
    previous=project/'dist/macos-2.1.5/KienzleDoku-2.1.5-macOS-Universal-nur-Client.dmg'
    if sha(previous)!='262ae1dab2aca929da909bf70a114711667ad897be64cb4133a26db1c738f6e0':
        raise ValueError('Geprüfte Client-DMG 2.1.5 für Connect, SMS, Befundwand und Diktat fehlt.')
    mount=work/'previous'
    mount.mkdir()
    run('hdiutil','attach','-nobrowse','-readonly','-mountpoint',mount,previous)
    try:
        run('codesign','--verify','--deep','--strict',mount/MANAGER)
        import_packages(project,work,mount/MANAGER/'Contents/Resources')
    finally:
        run('hdiutil','detach',mount)
    assemble_client(work/'runtime',work/'pkgs')
    assemble_commander(work/'pkgs')


MANAGER='KienzleDoku Installer.app'
NAMES={'record':APP,'connect':'KienzleDoku Connect.app','sms':'KienzleDoku SMS.app',
       'befundwand':'KienzleDoku Befundwand.app','diktat':'KienzleDoku Diktat.app','ocr':'KienzleDoku OCR.app'}

def archives(work):
    import json
    catalog={}
    out=work/'archives'
    out.mkdir(exist_ok=True)
    for id,name in NAMES.items():
        app=work/'pkgs'/name
        run('codesign','--verify','--strict','--deep',app)
        info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
        archive=out/(name+'.zip')
        if id in PREBUILT:
            shutil.copyfile(work/'imported'/archive.name,archive)
            if sha(archive)!=PREBUILT[id]: raise ValueError(name)
        else:
            run('ditto','-c','-k','--norsrc','--noextattr','--keepParent',app,archive)
        catalog[id]=dict(name=name,identifier=info['CFBundleIdentifier'],version=info['CFBundleShortVersionString'],
                         executable=info['CFBundleExecutable'],sha256=sha(archive),
                         binary=sha(app/'Contents/MacOS'/info['CFBundleExecutable']),
                         resources=sha(app/'Contents/_CodeSignature/CodeResources'))
    (out/'catalog.json').write_text(json.dumps(catalog,indent=2,sort_keys=True)+'\n')

def assemble_manager(work,folder,server):
    c,res=app_folders(folder,MANAGER)
    helpers=c/'Helpers'
    helpers.mkdir()
    shutil.copy2(work/'manager',c/'MacOS/modules')
    shutil.copy2(work/'pkgs'/NAMES['connect']/'Contents/MacOS/kienzleconnect',helpers/'kienzleconnect')
    run('codesign','--force','--sign','-','--identifier','de.kienzledoku.modules.connect',helpers/'kienzleconnect')
    shutil.copyfile(ROOT/'assets/kienzledoku-record.icns',res/'app.icns')
    shutil.copyfile(SOURCE/'Installation.txt',res/'Installation.txt')
    # Share the original wizard's styles in the self-contained WebKit page.
    styles=(ROOT/'installer/ui.html').read_text().split('<style>',1)[1].split('</style>',1)[0]
    logo=base64.b64encode((ROOT/'assets/kienzledoku-record.png').read_bytes()).decode()
    page=(SOURCE/'suite.html').read_text().replace('/* WIZARD_STYLE */',styles).replace('LOGO_DATA',logo)
    (res/'suite.html').write_text(page)
    for f in (work/'archives').iterdir():shutil.copyfile(f,res/f.name)
    include('darwin',res).rename(res/'KienzleBench 1.4.command')
    if server:shutil.copytree(work/'pkgs'/WIZARD,helpers/WIZARD,symlinks=True)
    module_plist(c,'modules','de.kienzledoku.installer.suite','KienzleDoku Installer',INSTALLER_VERSION)
    sign(c.parent)
    run(c/'MacOS/modules','--self-test')
    return c.parent

def finder_background(work,server):
    image=Image.new('RGB',(760,454),'#f5f8fa')
    draw=ImageDraw.Draw(image)
    def line(x,y,words,size=16,bold=False,color='#213e50'):
        fonts=Path('/System/Library/Fonts/Supplemental')
        font=ImageFont.truetype(str(fonts/('Arial Bold.ttf' if bold else 'Arial.ttf')),size)
        draw.text((x,y),words,font=font,fill=color)
    line(32,24,f'KienzleDoku {INSTALLER_VERSION}',31,True,'#026653')
    line(32,70,'Arbeitsplatz und Commander  ·  Apple Silicon' if server else 'Nur Arbeitsplatz  ·  Apple Silicon und Intel',19,True)
    line(32,117,'Öffnen Sie „KienzleDoku Installer“ mit einem Doppelklick.',20,True)
    line(32,148,'Der Assistent installiert die ausgewählten Apps direkt in „Programme“.')
    draw.line((32,342,726,342),fill='#cddade')
    line(32,362,'Record, Diktat, SMS und lokale Befundwand benötigen Python 3.12.',16,True)
    line(32,392,'Im Installer können Sie auch den lokalen Commander einrichten.' if server else 'Für lokale KI auf Apple Silicon gibt es das Paket mit Serverkomponente.')
    file=work/'finder.png'
    image.save(file)
    return file

def image(work,folder,server,output):
    name=SERVER_DMG if server else CLIENT_DMG
    dest=output/name
    if dest.exists() or (output/(name+'.sha256')).exists():raise FileExistsError(name)
    volume=f'KienzleDoku {INSTALLER_VERSION} ' + ('Server' if server else 'Client')
    path=folder/name
    dmgbuild.build_dmg(str(path),volume,settings=dict(format='UDZO',filesystem='HFS+',
        files=[str(folder/MANAGER),(str(SOURCE/'Installation.txt'),'Anleitung.txt')],
        icon_locations={MANAGER:(213,235),'Anleitung.txt':(537,235)},
        icon_size=68,text_size=12,window_rect=((120,100),(760,454)),show_toolbar=False,show_status_bar=False,
        show_tab_view=False,show_pathbar=False,background=str(finder_background(folder,server)),default_view='icon-view'))
    run('hdiutil','verify',path)
    mount=folder/'verify'
    mount.mkdir()
    run('hdiutil','attach','-nobrowse','-readonly','-mountpoint',mount,path)
    try:
        run('codesign','--verify','--deep','--strict',mount/MANAGER)
        run(mount/MANAGER/'Contents/MacOS/modules','--self-test')
        for f in (work/'archives').iterdir():
            if sha(f)!=sha(mount/MANAGER/'Contents/Resources'/f.name):raise ValueError(f.name)
        assert (mount/MANAGER/'Contents/Helpers'/WIZARD).exists()==server
    finally:
        run('hdiutil','detach',mount)
    output.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(path,dest)
    if sha(dest)!=sha(path):raise RuntimeError('Kopie prüfen')
    (output/(name+'.sha256')).write_text(f'{sha(dest)}  {name}\n')


def compile_manager(work):
    parts=[]
    for arch in ['arm64','x86_64']:
        part=work/('manager-'+arch)
        run('swiftc','-module-cache-path',work/'swift-cache','-O','-target',arch+'-apple-macos12.0',
            *sorted(SOURCE.glob('*.swift')),'-o',part)
        parts.append(part)
    run('lipo','-create',*parts,'-output',work/'manager')

def build_all(project,base,work,output):
    if sys.platform!='darwin' or sys.version_info[:2]!=(3,12) or sha(base)!=BASE_HASH:
        raise ValueError('Verifizierte Universal-Client-DMG 1.9.2 und CPython 3.12 auf macOS erforderlich.')
    if any((output/f).exists() for f in (CLIENT_DMG,SERVER_DMG)):
        raise FileExistsError('Freies Ausgabeverzeichnis wählen.')
    if any((work/n).exists() for n in ('runtime','pkgs','client','complete','archives','src')):
        raise FileExistsError('Für den Bau ein neues Arbeitsverzeichnis verwenden.')
    work.mkdir(parents=True,exist_ok=True)
    mount=work/'base'
    mount.mkdir()
    run('hdiutil','attach','-nobrowse','-readonly','-mountpoint',mount,base)
    try:
        run('codesign','--verify','--deep','--strict',mount/'KienzleDoku.app')
        run('ditto','--norsrc','--noextattr',mount/'KienzleDoku.app',work/'runtime/KienzleDoku.app')
    finally:
        run('hdiutil','detach',mount)
    (work/'pkgs').mkdir()
    modules(project,work)
    compile_manager(work)
    archives(work)
    for server in [False,True]:
        folder=work/('complete' if server else 'client')
        folder.mkdir()
        assemble_manager(work,folder,server)
        image(work,folder,server,output)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('project','base','work','output'):
        parser.add_argument('--'+name,required=True,type=Path)
    args=parser.parse_args()
    build_all(**{k:v.resolve() for k,v in vars(args).items()})
