"""Run the native finish actions on a disposable, offline application update."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DRIVER = """
let cycles=0;
setInterval(()=>{
 const go=document.getElementById('go'),more=document.getElementById('more');
 if(!go||go.disabled||!document.getElementById('error').hidden)return;
 if(page===1){
  if(!more.hidden)return;
  document.getElementById('connect').value='update';
  go.click()
 }else if(page===2||page===4)go.click();
 else if(page===5){
  if(more.hidden||more.innerText!=='Weitere Änderungen'||go.innerText!=='Installer beenden')return;
  if(!document.getElementById('reply').textContent.includes('Einrichtung abgeschlossen.'))return;
  if(cycles++===0)more.click();else go.click()
 }
},100);
"""
HERE = Path(__file__).resolve().parents[1]
stage = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix='kd-finish-') as name:
    root = Path(name)
    src = root / 'src'
    src.mkdir()
    for file in (HERE/'installer/macos_single_app').glob('*.swift'):
        shutil.copyfile(file,src/file.name)
    main = src/'main.swift'
    code = main.read_text()
    assert 'let cfg=WKWebViewConfiguration()' in code and 'let action=string(o,"action")' in code
    # Keep the actual WK message handler, completion state and terminate() call.
    code = code.replace('let cfg=WKWebViewConfiguration()', '''let cfg=WKWebViewConfiguration()
        cfg.websiteDataStore=WKWebsiteDataStore.nonPersistent()
        cfg.userContentController.addUserScript(WKUserScript(source:"""
''' + DRIVER + '''
""",injectionTime:.atDocumentEnd,forMainFrameOnly:true))''')
    code = code.replace('window.makeKeyAndOrderFront(nil)','').replace('NSApp.activate(ignoringOtherApps:true)','')
    code = code.replace('app.setActivationPolicy(.regular)','app.setActivationPolicy(.prohibited)')
    code = code.replace('let action=string(o,"action")','let action=string(o,"action"); print("TEST",action); fflush(stdout)')
    main.write_text(code)
    binary=root/'modules'
    subprocess.run(['swiftc','-D','SUITE_TEST','-module-cache-path',str(stage/'swift-cache'),
                    *sorted(src.glob('*.swift')),'-o',binary],check=True)
    for variant in ('client','complete'):
        base=root/variant
        apps=base/'Applications'
        apps.mkdir(parents=True)
        app=base/'Fixture.app'
        shutil.copytree(stage/variant/'KienzleDoku Installer.app',app,symlinks=True)
        exe=app/'Contents/MacOS/modules'
        shutil.copyfile(binary,exe)
        helper=app/'Contents/Helpers/kienzleconnect'
        helper.unlink()
        data=dict(revision='',profile='',config=dict(modules={},t2med=dict(target='',cdn_port=16570)),record=dict(connection={},commander={}))
        helper.write_text('#!/bin/sh\n[ "$1" = --suite-info ] || exit 1\ncat >/dev/null\n' +
                          "echo '" + json.dumps(data) + "'\n")
        helper.chmod(0o700)
        previous=os.getenv('KD_PREVIOUS_213_ARCHIVES')
        if previous:
            archive=Path(previous)/'KienzleDoku Connect.app.zip'
            assert hashlib.sha256(archive.read_bytes()).hexdigest()=='8034c6e4c6c73d60c3f6ff6ee59bf73555ab79a574777287fc35d4d6a7001ee5'
            subprocess.run(['ditto','-x','-k',archive,apps],check=True)
        else:
            shutil.copytree(stage/'pkgs/KienzleDoku Connect.app',apps/'KienzleDoku Connect.app',symlinks=True)
        env=dict(os.environ,KD_TEST_ROOT=str(base),KIENZLEDOKU_CONFIG_DIR=str(base/'profile'))
        subprocess.run(['codesign','-fs','-','--deep',app],check=True)
        def inventory():
            return json.loads(subprocess.check_output([exe,'--state'],env=env,timeout=30))
        before=inventory()
        assert before['installed']['connect']=='2.2.0'
        if previous:
            assert before['updates'].get('connect')=='update'
        r=subprocess.run([exe],env=env,capture_output=True,timeout=60,check=True,text=True)
        after=inventory()
        assert after['installed']['connect']=='2.2.0' and 'connect' not in after['updates']
        rel='KienzleDoku Connect.app/Contents/MacOS/kienzleconnect'
        assert (apps/rel).read_bytes()==(stage/'pkgs'/rel).read_bytes()
        if previous:
            print('PASS shipped Connect 2.2.0 from 2.1.3 updated to 2.2.3 payload',variant)
        events=[line.split()[1] for line in r.stdout.splitlines() if line.startswith('TEST ')]
        assert events==['state','preflight','plan','apply']*2+['quit'],events
        print('PASS native WebKit',variant,'->',' '.join(events),'-> terminated')
