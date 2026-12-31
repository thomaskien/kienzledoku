"""Independent test-only binaries use paths in a new disposable directory. No real URL registration."""
import hashlib, json, os, plistlib, shutil, subprocess, sys, tempfile, tomllib
from pathlib import Path
src=Path(__file__).resolve().parents[1]
stage=Path(sys.argv[1])
def run(*a,**kw):
    subprocess.run(a,check=True,**kw)
with tempfile.TemporaryDirectory(prefix='kd suite ') as temp:
    tmp=Path(temp)
    apps=tmp/'Applications'
    apps.mkdir()
    env=dict(os.environ,KD_TEST_ROOT=temp,KIENZLEDOKU_CONFIG_DIR=str(tmp/'profile'))
    go=tmp/'connect'
    shutil.copytree(src/'connect',go)
    def edit(f,old,new):
        s=f.read_text()
        assert old in s
        f.write_text(s.replace(old,new))
    edit(go/'config.go','func systemPath() string {','func systemPath() string {return filepath.Join(os.Getenv("KD_TEST_ROOT"),"system","kienzledoku.toml")}\nfunc unusedSystemPath() string {')
    edit(go/'launch.go','const preferred = "/Applications/KienzleDoku record.app/Contents/Resources/payload"','preferred := filepath.Join(os.Getenv("KD_TEST_ROOT"),"Applications","KienzleDoku record.app","Contents","Resources","payload")')
    edit(go/'launch.go','return "/Applications/KienzleDoku.app/Contents/Resources/payload"','return filepath.Join(os.Getenv("KD_TEST_ROOT"),"Applications","KienzleDoku.app","Contents","Resources","payload")')
    edit(go/'cli.go','case "--check":','case "--check":\nif os.Getenv("KD_BREAK")=="yes"{return errors.New("injected check failure")}')
    demo=tmp/'kienzleconnect'
    run('go','build','-buildvcs=false','-o',demo,'.',cwd=go)
    mgr=tmp/'Module.app'
    shutil.copytree(stage/'client/KienzleDoku Installer.app',mgr,symlinks=True)
    res=mgr/'Contents/Resources'
    exe=mgr/'Contents/MacOS/modules'
    shutil.copy2(stage/'test-manager',exe)
    shutil.copy2(demo,mgr/'Contents/Helpers/kienzleconnect')
    main=tmp/'KienzleDoku Connect.app'
    shutil.copytree(stage/'pkgs'/main.name,main)
    shutil.copy2(demo,main/'Contents/MacOS/kienzleconnect')
    run('codesign','-fs','-',main)
    cfile=res/'catalog.json'
    catalog=json.loads(cfile.read_text())
    out=res/(main.name+'.zip')
    out.unlink()
    run('ditto','-c','-k','--keepParent',main,out)
    catalog['connect']['sha256']=hashlib.sha256(out.read_bytes()).hexdigest()
    catalog['connect']['binary']=hashlib.sha256((main/'Contents/MacOS/kienzleconnect').read_bytes()).hexdigest()
    catalog['connect']['resources']=hashlib.sha256((main/'Contents/_CodeSignature/CodeResources').read_bytes()).hexdigest()
    cfile.write_text(json.dumps(catalog))
    run('codesign','-fs','-','--deep',mgr)
    def invoke(arg,input=None,fail=False):
        result=subprocess.run([exe,'--'+arg],env=env,input=json.dumps(input).encode(),capture_output=True,timeout=80)
        assert bool(result.returncode)==fail,(arg,result.returncode,result.stderr[:500])
        return (result.stderr if fail else result.stdout).decode()
    def state():return json.loads(invoke('state'))
    def command(**sel):
        status=state()
        return dict(selection=sel,connect=True,revision=status['revision'],profile=status['profile'],target='https://t2.praxis.invalid:16567/aps/fhir/api/r4',cdn=16570,ca='',commander='http://127.0.0.1:8185',urls={k:f'https://server.praxis.invalid:{p}' for k,p in dict(ocr=8443,befundwand=8445,sumup=8446,datenpflege=8444).items()})
    cf=tmp/'system/kienzledoku.toml'
    rf=tmp/'profile/config.toml'
    if os.getenv('KD_LOCAL_TLS_TEST'):
        import ssl, threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from contextlib import ExitStack
        with ExitStack() as stack:
            tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(src/'tests/fixtures/localhost-cert.pem',src/'tests/fixtures/localhost-key.pem')
            ports=[]
            for _ in range(2):
                service=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),BaseHTTPRequestHandler))
                service.socket=tls.wrap_socket(service.socket,server_side=True)
                threading.Thread(target=service.serve_forever,daemon=True).start()
                stack.callback(service.shutdown)
                ports.append(service.server_port)
            query=dict(command(),target=f'https://127.0.0.1:{ports[0]}/aps/fhir/api/r4',cdn=ports[1])
            previews=json.loads(invoke('test-tls',query))['reports']
            assert {r['module'] for r in previews}=={'t2med','cdn'} and not cf.exists()
            assert all(r['can_pin'] for r in previews)
            invoke('test-tls',dict(query,approve=['cdn','cdn']),True)
            invoke('test-tls',dict(query,approve=['t2med','cdn']))
            assert cf.is_file()
            invoke('test-tls',query,True)
            query['revision']=state()['revision']
            reports=json.loads(invoke('test-tls',query))['reports']
            assert all(r['allowed'] and r['previous']==r['sha256'] and not r['can_pin'] for r in reports)
            print('PASS native TLS review, explicit double approval, stale revision, recognition')
        if os.getenv('KD_TLS_ONLY'):sys.exit(0)
        # Separate the TLS fixture and the pristine-install scenario.
        cf.rename(tmp/'tls-only.toml')
        (apps/main.name).rename(tmp/'tls-only.app')
    initial=command(befundwand='server',sumup='server',datenpflege='server',ocr='server')
    assert not json.loads(invoke('plan',initial))['changed'] and not cf.exists()
    print('PASS plan')
    req=dict(initial,pins=[{'address':'private.invalid','sha256':'secret'}],server_token='forbidden',
             ca='/private/example', datenpflegeCA='/private/ca.pem', station='private-station', devices=[dict(number='1',tablet='ipad-links')],retireManager=True)
    req['selection']=dict(initial['selection'],sms='remove',connect='local',record='off')
    safe=json.loads(invoke('test-profile',req))
    assert set(safe)=={'format','target','selection','urls','cdn'}
    assert safe['format']=='kienzledoku-macos-2.1'
    assert not {'sms','record'} & safe['selection'].keys()
    assert not any(word in json.dumps(safe) for word in ('secret','private','forbidden','ipad','empfang','remove'))
    for bad in ['https://secret@test.invalid:8443','https://server.invalid:8443/?token=secret','https://server.invalid/%40secret','http://server.invalid:8443']:
        invoke('test-profile',dict(initial,urls=dict(initial['urls'],ocr=bad)),True)
    invoke('test-resume',req)
    assert 'resume' not in state()
    invoke('test-resume',initial)
    assert state()['resume']['selection']==initial['selection']
    pending=tmp/'profile/Auswahl-Mac-2.1.json'
    assert pending.stat().st_mode & 0o777 == 0o600
    pending.write_text(json.dumps(dict(safe,token='should not load')))
    assert 'resume' not in state()
    print('PASS profile and checkpoint restrictions')
    invoke('plan',command(diktat='local'),True)
    summary=invoke('test-apply',initial)
    assert 'Nur bei aktiver IP-Beschränkung' in summary and 'ausdrücklich freigeben' not in summary
    assert 'allowedNetworks' not in cf.read_text()
    assert not rf.exists() and (apps/main.name).is_dir()
    invoke('plan',initial,True)
    remote=state()['config']['modules']['datenpflege']
    assert remote['url']=='https://server.praxis.invalid:8444'
    assert all(not remote.get(k) for k in ('workstation','devices','default_device','default_tablet'))
    key=cf.with_name('datenpflege.key')
    assert not key.exists() and 'hasKey' not in state()
    print('PASS remote-only without key, devices or workstation ID, stale revision')

    def edit_role(**props):
        msg=dict(changes=[dict(module='datenpflege',role='workstation',enabled=True,**props)])
        for action in ('--suite-plan','--suite-apply'):
            result=json.loads(subprocess.check_output([demo,action],env=env,input=json.dumps(msg).encode()))
            msg['revision']=result['revision']
    key.write_bytes(b'old-test-key')
    edit_role(workstation='empfang',default_device='1',devices=[dict(number='1',tablet='ipad-links',label='Test')])
    legacy_settings=state()['config']['modules']['datenpflege']
    if prior:=os.getenv('KD_PREVIOUS_211_ARCHIVES'):
        archive=Path(prior)/(main.name+'.zip')
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='eeb0576e564c46567d9c57f16296a70c9ed177c0ec487c62f1a037415cc6658a'
        (apps/main.name).rename(tmp/'fresh-connect.app')
        run('ditto','-x','-k',archive,apps)
        assert state()['installed']['connect']=='2.1.0'
        assert 'Connect 2.2.0' in invoke('plan',dict(command(datenpflege='server'),connect=False,connectMode='keep'),True)
        before=cf.read_bytes()
        invoke('test-apply',dict(command(connect='update'),connect=False,connectMode='update'))
        assert cf.read_bytes()==before and state()['installed']['connect']=='2.2.0'
        print('PASS 2.1.1 Connect 2.1.0 to 2.2.0 without rewriting configuration')
    invoke('test-apply',command(datenpflege='server'))
    assert state()['config']['modules']['datenpflege']==legacy_settings
    edit_role(default_tablet='ipad-links')
    assert 'default_tablet' in cf.read_text()
    custom='https://server.praxis.invalid:9844'
    ca_file=str(src/'tests/fixtures/localhost-cert.pem')
    def custom_request():
        req=command(datenpflege='server')
        req['urls']['datenpflege']=custom
        return req
    bad=custom_request()
    bad['urls']['datenpflege']='http://server.praxis.invalid:9844'
    invoke('plan',bad,True)
    invoke('test-apply',dict(custom_request(),datenpflegeCA=ca_file,datenpflegeCAFor=custom))
    invoke('test-apply',custom_request())
    dp=state()['config']['modules']['datenpflege']
    assert dp['default_tablet']=='ipad-links' and dp['devices']==legacy_settings['devices']
    assert dp['url']==custom and dp['ca_file']==ca_file and dp['workstation']=='empfang'
    if prior:=os.getenv('KD_PREVIOUS_213_ARCHIVES'):
        # The version in Info.plist is intentionally still 2.2.0. Detect the changed app by content.
        archive=Path(prior)/(main.name+'.zip')
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='8034c6e4c6c73d60c3f6ff6ee59bf73555ab79a574777287fc35d4d6a7001ee5'
        (apps/main.name).rename(tmp/'before-refresh.app')
        run('ditto','-x','-k',archive,apps)
        inventory=state()
        assert inventory['installed']['connect']=='2.2.0' and inventory['updates']['connect']=='update'
        saved=cf.read_bytes()
        invoke('test-apply',dict(command(connect='update'),connect=False,connectMode='update'))
        refreshed=state()
        assert refreshed['installed']['connect']=='2.2.0' and 'connect' not in refreshed['updates']
        assert cf.read_bytes()==saved and key.read_bytes()==b'old-test-key'
        assert refreshed['config']['modules']['datenpflege']==dp
        print('PASS 2.1.3 to 2.2.3 Connect 2.2.0 content refresh, unchanged local defaults, CA and custom port')
    valid=cf.read_bytes()
    invalid=valid.replace(b'ipad-links',b'../wrong')
    assert valid!=invalid
    cf.write_bytes(invalid)
    assert 'neu einrichten' in invoke('state',fail=True) and cf.read_bytes()==invalid
    cf.write_bytes(valid)
    print('PASS custom port, CA, legacy aliases, default tablet and incompatible data protected')
    assert state()['installerVersion']=='2.2.3'
    assert 'Connect wird noch' in invoke('plan',dict(command(),connectMode='remove'),True)
    enabled=state()['config']['modules']
    invoke('test-apply',command(datenpflege='off',sumup='off'))
    disabled=state()['config']['modules']
    for name in ['datenpflege','sumup']:
        assert disabled[name]==dict(enabled[name],enabled=False)
    invoke('test-apply',command(datenpflege='remove',sumup='remove'))
    cleared=state()['config']['modules']
    for name in ['datenpflege','sumup']:
        assert all(not cleared[name].get(k) for k in ('enabled','url','ca_file','adapter','workstation','devices','default_device','default_tablet'))
        assert cleared[name].get('service')==enabled[name].get('service')
    assert cleared['ocr']==enabled['ocr']
    assert key.read_bytes()==b'old-test-key'
    print('PASS server roles, disable vs remove with tablet assignments, old key preserved')
    original=stage/'runtime/KienzleDoku.app'
    legacy=apps/'KienzleDoku.app'
    personal=tmp/'User/Applications/kienzledoku.app'
    current=apps/'KienzleDoku record.app'
    shutil.copytree(original,legacy,symlinks=True)
    assert state()['installed']['legacy']=='1.9.2'
    assert str(legacy) in '\n'.join(json.loads(invoke('plan',command(record='local')))['changes'])
    old=cf.read_bytes()
    env['KD_BREAK']='yes'
    msg=invoke('test-apply',command(record='local'),True)
    assert 'Keine neuen Programme' in msg and cf.read_bytes()==old and (apps/'KienzleDoku.app').exists() and not rf.exists(),msg
    del env['KD_BREAK']
    print('PASS rollback')
    combined=command(record='local',sms='local',befundwand='local',diktat='local')
    invoke('test-apply',combined)
    assert (apps/'KienzleDoku record.app').exists() and not (apps/'KienzleDoku.app').exists()
    assert tomllib.loads(rf.read_text())['connection']['mode']=='connect'
    old=cf.read_bytes()
    assert state()['installed']['befundwand']=='1.6.4'
    assert state()['installed']['record']=='2.2.3'
    print('PASS migration and local roles')
    if previous:=os.getenv('KD_PREVIOUS_215_ARCHIVES'):
        before_roles, before_record = cf.read_bytes(), rf.read_bytes()
        name=catalog['record']['name']
        archive=Path(previous)/(name+'.zip')
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='d9fcb3c23dbf0afe62e54f52a7121b9f8057d59c944adbc362b40e1f5e5b7075'
        (apps/name).rename(tmp/('before-215-'+name))
        run('ditto','-x','-k',archive,apps)
        run('codesign','--verify','--deep','--strict',apps/name)
        assert state()['installed']['record']=='2.1.5'
        invoke('test-apply',dict(command(record='update'),connect=False,connectMode='keep'))
        assert state()['installed']['record']=='2.2.3'
        run('codesign','--verify','--deep','--strict',apps/name)
        assert (cf.read_bytes(),rf.read_bytes())==(before_roles,before_record)
        print('PASS 2.1.5 to 2.2.3 Record with unchanged profiles')
    if previous:=os.getenv('KD_PREVIOUS_21_ARCHIVES'):
        # Substitute the released 2.1 workstation apps inside the disposable
        # test directory and run the real app-only update.
        before_roles=cf.read_bytes()
        before_record=rf.read_bytes()
        for module,expected in [('record','8dd68cf8d778588d3abc524ddbcb99b64842344de49378de78287756f93141d0'),
                                ('befundwand','5337eb8415c5e41656ddc07147d80a0e8af1a8af58bf6ba00cfdfde4f7ebb173')]:
            name=catalog[module]['name']
            archive=Path(previous)/(name+'.zip')
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==expected
            (apps/name).rename(tmp/('fresh-'+name))
            run('ditto','-x','-k',archive,apps)
        inventory=state()
        assert inventory['installed']['record']=='2.1'
        assert inventory['installed']['befundwand']=='1.6.3'
        assert all(inventory['updates'][k]=='update' for k in ('record','befundwand'))
        patch=dict(command(record='update',befundwand='update'),connect=False,connectMode='keep')
        invoke('test-apply',patch)
        assert cf.read_bytes()==before_roles and rf.read_bytes()==before_record
        patched=state()
        assert patched['installed']['record']=='2.2.3' and patched['installed']['befundwand']=='1.6.4'
        assert not set(patched['updates']).intersection(('record','befundwand'))
        run(apps/catalog['befundwand']['name']/'Contents/MacOS/befundwand','--check')
        print('PASS 2.1 to 2.2.3 upgrade with Befundwand 1.6.3 to 1.6.4 and unchanged profiles')

    vendor=apps/'KienzleDoku SMS.app/Contents/Resources/vendor'
    scripts=[vendor/('telepraxis-sms-'+name+'.php') for name in ('queue','worker')]
    assert all(f.stat().st_mode&0o777==0o644 for f in scripts)
    for f in scripts:f.chmod(0o600)
    assert state()['updates'].get('sms')=='update'
    invoke('test-apply',command(sms='off',record='off',ocr='server'))
    after,client=cf.read_bytes(),rf.read_bytes()
    update=dict(command(record='update',sms='update',connect='update',diktat='update',befundwand='update'),connect=False,connectMode='update')
    assert 'Reparieren' in invoke('plan',update)
    invoke('test-apply',update)
    assert after==cf.read_bytes() and client==rf.read_bytes()
    assert not state()['config']['modules']['sms']['enabled']
    assert state()['config']['modules']['ocr']['mode']=='server'
    assert 'sms' not in state()['updates']
    assert all(f.stat().st_mode&0o777==0o644 for f in scripts)
    invoke('test-apply',update)
    assert after==cf.read_bytes() and client==rf.read_bytes()
    invoke('test-apply',command(record='local',sms='local'))
    old=cf.read_bytes()
    print('PASS same-version SMS repair and repeat update without changing roles')
    invoke('test-apply',command(record='local',sms='local',befundwand='local',diktat='local'))
    assert cf.read_bytes()==old
    invoke('plan',command(record='remove'),True)
    invoke('test-apply',command(befundwand='remove'))
    assert state()['config']['modules']['record']['enabled'] and not (apps/'KienzleDoku Befundwand.app').exists()
    print('PASS repeat, dependency block and selective removal')

    shutil.copytree(original,legacy,symlinks=True)
    shutil.copytree(original,personal,symlinks=True)
    profile,system=rf.read_bytes(),cf.read_bytes()
    before=[p.stat().st_ino for p in (current,legacy,personal)]
    req=command(record='local')
    plan=json.loads(invoke('plan',req))
    lines='\n'.join(plan['changes'])
    assert str(legacy) in lines and str(personal) in lines
    assert str(legacy) not in '\n'.join(json.loads(invoke('plan',command(record='keep')))['changes'])
    invoke('test-apply',command(record='keep'))
    env['KD_BREAK']='afterLegacy'
    msg=invoke('test-apply',dict(req,commander='http://127.0.0.1:8186'),True)
    del env['KD_BREAK']
    assert 'Abbruch nach Sicherung' in msg and 'Keine neuen Programme' in msg,msg
    assert [p.stat().st_ino for p in (current,legacy,personal)]==before
    assert rf.read_bytes()==profile and cf.read_bytes()==system
    print('PASS keep, late rollback of old app and profile')
    invoke('test-apply',req)
    assert not legacy.exists() and not personal.exists()
    assert current.stat().st_ino==before[0] and rf.read_bytes()==profile and cf.read_bytes()==system
    run('codesign','--verify','--strict','--deep',current)
    print('PASS simultaneous system and personal duplicates, unchanged new Record')

    shutil.copytree(original,personal,symlinks=True)
    legacy.symlink_to(personal)
    assert str(legacy) not in '\n'.join(line for line in json.loads(invoke('plan',req))['changes'] if 'entfernen' in line)
    legacy.unlink()
    shutil.copytree(original,legacy,symlinks=True)
    meta=legacy/'Contents/Info.plist'
    info=plistlib.loads(meta.read_bytes())
    for fields in (dict(CFBundleShortVersionString='99.0'),dict(CFBundleExecutable='other'),dict(CFBundleIdentifier='org.example.other')):
        meta.write_bytes(plistlib.dumps(dict(info,**fields)))
        changes=json.loads(invoke('plan',req))['changes']
        assert any(str(legacy) in line and 'Bleibt erhalten' in line for line in changes)
    invoke('test-apply',req)
    assert legacy.exists() and not personal.exists() and current.stat().st_ino==before[0]
    print('PASS links, foreign apps and newer versions protected')
    invoke('test-apply',command(record='remove',diktat='remove'))
    assert legacy.exists() and not current.exists() and rf.read_bytes()==profile
    shutil.copytree(original,personal,symlinks=True)
    assert state()['installed']['legacy']=='1.9.2'
    invoke('test-apply',command(record='remove'))
    assert not personal.exists() and legacy.exists() and rf.read_bytes()==profile
    print('PASS explicit removal of legacy-only Record, foreign app and profile preserved')


    req=command(sms='remove',ocr='remove')
    invoke('test-apply',dict(req,connectMode='remove'))
    assert not (apps/main.name).exists() and not (apps/'KienzleDoku SMS.app').exists()
    assert cf.exists() and rf.read_bytes()==profile
    assert not state()['config']['modules']['sms']['adapter']
    print('PASS explicit Connect removal with last roles, settings retained')
    oldmgr=apps/'KienzleDoku Module.app'
    only=dict(command(),connect=False,connectMode='keep',retireManager=True)
    invoke('plan',only,True)
    shutil.copytree(mgr,oldmgr,symlinks=True)
    invoke('plan',only,True)
    meta=oldmgr/'Contents/Info.plist'
    data=plistlib.loads(meta.read_bytes())
    data.update(CFBundleIdentifier='de.kienzledoku.modules',CFBundleShortVersionString='2.0')
    meta.write_bytes(plistlib.dumps(data))
    run('codesign','-fs','-',oldmgr)
    assert state()['installed']['priorManager']=='2.0'
    invoke('test-apply',only)
    assert not oldmgr.exists() and not (apps/main.name).exists() and cf.exists()
    print('PASS optional old manager removal without Connect reinstall')
