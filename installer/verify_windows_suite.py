"""Verify the assembled setup, including the actual nested module archives."""
from pathlib import Path
import tempfile,sys,hashlib,tarfile,zipfile,subprocess,json,struct
from unittest.mock import patch
ROOT=Path.cwd()
sys.dont_write_bytecode=True

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def machine(p):
    data=p.read_bytes()
    if data[:2]!=b'MZ':raise ValueError(p)
    pos=struct.unpack_from('<I',data,60)[0]
    assert data[pos:pos+4]==b'PE\0\0'
    return struct.unpack_from('<H',data,pos+4)[0]

def verify_bridge(pkg, suite, request):
    """Run the shipped bridge twice, stopping at the privileged service boundary."""
    import importlib.util
    import os
    from installer import linux_suite as actions, linux_system as system
    spec=importlib.util.spec_from_file_location('bridge',pkg/'server/windows/suite_wsl.py')
    bridge=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    seen=set()
    def intercept(command,**kwargs):
        assert '-I' in command and '-B' in command and kwargs['check']
        message=json.loads(kwargs['input'])
        assert {r['module'] for r in message['plan']['roles']}==set(request['server'])
        assert b'synthetic-only' not in kwargs['input']
        def preview():
            assert not system.tty_confirm('Vorhandenes Connect sichern und durch 2.2.0 ersetzen?')
            assert system.tty_confirm('Diesen Modulplan ausführen?')
            assert system.hidden_value('SumUp • sumup.api_key (verborgen) ')=='synthetic-only'
            assert 'KD_SUMUP_INPUT' not in os.environ
            seen.add(message['id'])
        with patch.object(system,'main',preview), patch.object(system,'hidden_value'), patch.object(system,'tty_confirm'), patch.object(sys,'argv',['-c',str(suite)]), patch.dict(os.environ,kwargs['env']):
            exec(command[command.index('-c')+1],{})
    manifest=actions.verify(suite)
    with patch.object(bridge,'LEGACY_SITE',suite/'nonexistent'),patch.object(actions,'inventory',return_value={}),patch.object(actions,'read_inventory',return_value={}),patch.object(actions,'stage',return_value=suite),patch.object(actions,'CONFIG',suite/'nonexistent'),patch.object(subprocess,'run',side_effect=intercept):
        for _ in range(2):
            bridge.apply(suite,dict(install=request,changes={}),{'sumup.api_key':'synthetic-only'})
            assert actions.verify(suite)==manifest and not list(suite.rglob('__pycache__'))
    assert len(seen)==2


def check():
    manifest=json.loads((ROOT/'dist/desktop-2.2.3.json').read_text())
    assert manifest['manufacturer_key']=='production' and manifest['plaintext_key_scan']
    for meta in manifest['artifacts']:
        p=ROOT/'dist'/meta['file']
        assert sha(p)==meta['sha256']==p.with_suffix(p.suffix+'.sha256').read_text().split()[0]
    exe=ROOT/'dist'/manifest['artifacts'][0]['file']
    with zipfile.ZipFile(ROOT/'dist'/manifest['artifacts'][1]['file']) as z:
        assert not z.testzip() and z.read(exe.name)==exe.read_bytes()
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        subprocess.run(['7z','x','-y','-o'+d,exe],stdout=subprocess.DEVNULL,check=True)
        pkg=next(folder.rglob('Setup.ps1')).parent
        for name,entry in json.loads((ROOT/'windows/suite-lock.json').read_text()).items():
            assert sha(pkg/('server' if name=='suite.tar.gz' else 'modules')/name)==entry['sha256']
        for target in ['client/kienzleconnect.exe','server/KienzleDokuService.exe','client/runtime/python.exe','client/kienzledoku_window.exe']:
            assert machine(pkg/target)==0x8664
        assert b'.rsrc' in (pkg/'client/kienzleconnect.exe').read_bytes()[:2048]
        assert (pkg/'client/assets/kienzledoku-connect.ico').is_file()
        assert (pkg/'docs/universal.md').read_bytes()==(ROOT/'docs/universal.md').read_bytes()
        for code in (pkg/'client').glob('kienzledoku*.py'):
            assert code.stem.isidentifier()
            assert code.read_bytes()==(ROOT/code.name).read_bytes()
        bench=next((pkg/'KienzleBench').glob('*.exe'))
        assert machine(bench)==0x8664
        for mod,files in [('php',['php.exe','ext/php_curl.dll','ext/php_mbstring.dll','ext/php_pdo_sqlite.dll','ext/php_openssl.dll']),('python',['python.exe','python312.zip']),('sms',['bin/module-installer.exe','payload/kienzledoku-sms.exe','payload/desktop.py','payload/browser_setup.py','payload/settings.html']),('diktat',['KienzleDoku Diktat.exe','record_bridge.py'])]:
            with zipfile.ZipFile(pkg/'modules'/(mod+'.zip')) as z:
                assert not z.testzip()
                assert set(files)<=set(z.namelist())
                assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist())
        assert (pkg/'client/installer/windows_suite.py').is_file()
        for filename in ('windows_diagnostics.py', 'windows_logs.py'):
            assert (pkg/'client/installer'/filename).read_bytes() == (ROOT/'installer'/filename).read_bytes()
        assert (pkg/'client/installer/LogRules.json').read_bytes() == (ROOT/'server-windows/windows/LogRules.json').read_bytes()
        assert (pkg/'server/windows/Service.ps1').is_file()
        fw=(pkg/'server/windows/ModuleFirewall.ps1').read_text(encoding='utf-8-sig')
        assert fw==(ROOT/'server-windows/windows/ModuleFirewall.ps1').read_text(encoding='utf-8-sig')
        admin=(pkg/'Admin.ps1').read_text(encoding='utf-8-sig')
        remove=(pkg/'server/windows/RemoveService.ps1').read_text(encoding='utf-8-sig')
        assert 'ModuleFirewall.ps1' in admin and 'ModuleFirewall.ps1' in remove
        # Verify the two separate paths. Resume rechecks an already-running service.
        # Limit order checks to the transaction itself. Save-KdLocalRetry also checks service health.
        service=admin.split('function Install-Service {',1)[1]
        resume, fresh = service.split('$backup="$base\\Backup-$Id"',1)
        assert resume.index('Test-KdCompleted')<resume.index('New-KdFirewallPlan')<resume.index("(Get-Service $svc).Status")<resume.index('Set-KdModuleFirewall')<resume.index('Assert-KdModuleFirewall')<resume.rindex('Finish-KdNetwork')
        assert 'Stop-Service $svc' not in resume and 'Undo-KdModuleFirewall' in resume
        assert fresh.index('New-KdFirewallPlan')<fresh.index('Set-KdModuleFirewall')<fresh.index('Start-Service $svc')<fresh.index('Assert-KdModuleFirewall')<fresh.index('Complete-KdService')<fresh.index('Undo-KdModuleFirewall')<fresh.index('Save-KdLocalRetry')<fresh.index('Stop-Service $svc -ErrorAction SilentlyContinue')<fresh.index('Finish-KdNetwork')
        assert resume.index('Assert-KdModuleFirewall')<resume.rindex('Complete-KdService')<resume.rindex('Finish-KdNetwork')
        assert 'Test-KdEnforcement' in fw and 'Test-KdRestoredFirewall' in fw
        assert 'firewall_checks' in admin and 'firewall_checks' in (pkg/'WizardBridge.ps1').read_text(encoding='utf-8-sig')
        assert 'Firewall.json' in (pkg/'client/installer/windows_diagnostics.py').read_text()
        assert 'Undo-KdModuleFirewall' in admin and 'Set-KdModuleFirewall $plan -Retire' in remove
        assert 'Remove-NetFirewallHyperVRule' not in admin+remove
        assert 'ActiveStore' in fw and 'PersistentStore' in fw
        assert 'firewall_warning' in (pkg/'WizardBridge.ps1').read_text(encoding='utf-8-sig')
        assert 'status.firewall_warning' in (pkg/'client/installer/ui.html').read_text()
        with tarfile.open(pkg/'server/linux-payload.tar') as tf:
            assert tf.extractfile('VERSION').read().strip()==b'2.2.3'
            for name in ['api','scheduler','runtime','universal']:
                code='runtime/kienzledoku_commander/'+name+'.py'
                assert tf.extractfile(code).read()==(ROOT/'server-windows/linux'/code).read_bytes()
            assert b'multilingual' in tf.extractfile('runtime/turbo_asr.py').read()
            assert len(json.load(tf.extractfile('models.json')))==13
            assert b'check_llama_builds' in tf.extractfile('control.py').read()
            for code in ('verify.py','runtime/serial_server.py','control.py','install_server.py'):
                assert tf.extractfile(code).read()==(ROOT/'server-windows/linux'/code).read_bytes()
            assert b'KIENZLEDOKU_WSL_LAN' in tf.extractfile('runtime/serial_server.py').read()
            assert b'--wsl-lan' in tf.extractfile('control.py').read()
        assert 'DirectCommanderAddress' in (pkg/'WizardConfig.psm1').read_text(encoding='utf-8-sig')
        assert fresh.index('Remove-KdLegacyBinding')<fresh.index('Start-Service $svc')<fresh.index('Restore-KdLegacyBinding')
        assert 'Get-KdFirewallPorts $config' in remove and 'Get-KdFirewallPorts $cfg' in resume
        with tarfile.open(pkg/'server/suite.tar.gz') as tf:
            tf.extractall(folder/'linux',filter='data')
        suite=next((folder/'linux').iterdir())
        for name,(expected,executable) in json.loads((suite/'files.json').read_text()).items():
            assert sha(suite/name)==expected
        for key in list(sys.modules):
            if key=='installer' or key.startswith('installer.'): del sys.modules[key]
        sys.path.insert(0,str(pkg/'client'))
        from installer.windows_suite import prepare, additional, PORTS
        assert Path(sys.modules['installer.windows_suite'].__file__).is_relative_to(pkg/'client')
        sample=json.loads((suite/'examples/praxisserver.json').read_text())
        hw=dict(info=dict(hardware=dict(Build=26100)), lan_addresses=['10.1.1.3'])
        cfg=additional({},hw)
        cfg.update(mode='server',commander=False,services=list(PORTS),module_urls={k:v['publicUrl'] for k,v in sample['server'].items()},listen_host=hw['lan_addresses'][0],module_settings=json.dumps({'server':sample['server']}),t2med_url=sample['t2med']['target'])
        prepared=prepare(cfg,hw)
        req=prepared['modules']
        prepare_ports=prepared['ports']
        reviews=[]
        for value, expected in (('10.1.1.99/24','10.1.1.0/24'), ('127.0.0.1/32','127.0.0.1/32'), ('','')):
            selection=json.loads(cfg['module_settings'])
            selection['server']['datenpflege']['allowedNetworks']=value
            update=prepare(dict(cfg,module_settings=json.dumps(selection)),hw)['modules']
            assert update['server']['datenpflege']['allowedNetworks']==expected
            reviews.append((update,expected))
        sys.path.insert(0,str(suite))
        # Use the modules actually bundled in the EXE, independent of the development tree.
        for key in list(sys.modules):
            if key=='installer' or key.startswith('installer.'): del sys.modules[key]
        from installer.linux_plan import plan
        from installer.linux_package import read_catalog,package
        cat=read_catalog(suite)
        verify_bridge(pkg,suite,req)
        p=plan(req,{})
        assert p['connect'] and not p['commander'] and not p['desktop']
        assert {r['module'] for r in p['roles']}==set(PORTS)
        for key in PORTS:
            entry=cat[key+'.server']
            package(suite/'modules'/entry['file'],entry)
        assert manifest['version']==manifest['windows_server_version']=='2.2.3'
        assert manifest['connect']=='2.2.0'
        assert cat['datenpflege.server']['version']=='1.1.1'
        assert p['version']=='2.2.0'
        assert cat['ocr.server']['version']=='4.1.2'
        assert sha(suite/'modules'/cat['ocr.server']['file'])=='1a5c8dfce0df49953d6385f75930c59ceb7213c2e96ce2c4281159697ee26498'
        assert sha(suite/'modules'/cat['datenpflege.server']['file'])=='e2e3550936e9fb2e32c0b1f484b3f1a688f2d0979e1cba27fc290a6b529e5608'
        assert req['server']['datenpflege']['allowedNetworks']==''
        assert 'id="dp-restrict"' in (pkg/'client/installer/ui.html').read_text()
        for request, expected in reviews:
            previous={'datenpflege.server': {'allowedNetworks':'127.0.0.1/32'}}
            planned=plan(request,previous)
            action=next(a for a in planned['actions'] if a['key']=='datenpflege.server')
            assert action['settings']['allowedNetworks']==expected
        for name in ('SafeLog.ps1','LogRules.json','Engine.ps1','CommanderNetwork.ps1','Migration.ps1','MigrationDisk.cs','Service.ps1','ServerReset.ps1','Core.psm1','transfer_model.py','storage_probe.py','suite_wsl.py'):
            assert (pkg/'server/windows'/name).read_text(encoding='utf-8-sig')==(ROOT/'server-windows/windows'/name).read_text(encoding='utf-8-sig')
        assert admin==(ROOT/'windows/Admin.ps1').read_text(encoding='utf-8-sig')
        for extra in ('server/windows/SetupProgress.ps1','server/windows/CommanderNetwork.ps1','client/installer/windows_diagnostics.py'):
            assert (pkg/extra).is_file()
        assert (pkg/'server/VERSION').read_text().strip()=='2.2.3'
        assert 'Befundwand 1.6.4' in (pkg/'client/installer/ui.html').read_text()
        assert 'Assert-BefundwandServices' in (pkg/'server/windows/Service.ps1').read_text()
        assert 8445 in prepare_ports and not {80,443,18765}.intersection(prepare_ports)
        for role, expected in {
            'server': 'adbb4283308ed5bb8ba35ddd8d5b590bf9a4c47ed66fec733eb8e615572b7772',
            'workstation': '4083c9d66eeddcd02a32ea8d63dd1c5c022a62af57141170696ff7704b50b1d1',
        }.items():
            entry=cat['befundwand.'+role]
            archive=suite/'modules'/entry['file']
            assert entry['version']=='1.6.4' and sha(archive)==expected
            module=package(archive,entry)
            if role=='server':
                assert 'apache2-bin' in module['runtime'] and 'apache2' not in module['runtime']
                assert {'kienzledoku-befundwand.service','kienzledoku-befundwand-apache.service'} <= set(module['services'])
                from installer import linux_system as system
                for version, expected_action in [('1.6.3','update'),('1.6.4','configure')]:
                    detect=dict(status='present',managed=True,installedVersion=version)
                    task=next(a for a in p['actions'] if a['key']=='befundwand.server')
                    with patch.object(system,'invoke',side_effect=[detect,dict(status='unchanged')]) as invoke:
                        system.run_adapter(suite,entry,task,'install',None)
                        assert invoke.call_args.args[1]=='plan'
                        assert invoke.call_args.args[2]['intent']==expected_action
        for intent in ('disable','remove'):
            maintenance=plan({'intent':intent,'server':{'ocr':{}}},{'ocr.server':{}})
            assert maintenance['roles'][0]['enabled'] is False
            assert ('account' in maintenance['roles'][0])==(intent=='remove')
        print('OK',sha(exe),{k:cat[k+'.server']['version'] for k in PORTS})
if __name__=='__main__':check()
