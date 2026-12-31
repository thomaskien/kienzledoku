// Check the packaged Commander with its own Mac bootstrap and validation. No installation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const payload = path.resolve(process.argv[2]);
const evidence = path.resolve(process.argv[3]);
const backend = String.raw`
import json,sys,tempfile,tomllib
from pathlib import Path
from unittest.mock import patch
from installer import core
hw=dict(ram_gib=32,server_supported=True,arch='arm64',platform='darwin',lan_addresses=[])
action,data=json.load(sys.stdin)
assert core.SEPARATE_CLIENT
with tempfile.TemporaryDirectory() as name, patch.object(core,'huggingface_token',return_value=''):
    home=Path(name)
    if action=='bootstrap':
        if data:
            (home/'commander').mkdir()
            (home/'commander/config.toml').write_text('[policy]\nasr_lead_ms = 6000\nenabled_fields = ["anamnese", "sonografie"]')
            (home/'commander/prompt.txt').write_bytes(b'Praxis Deutsch\r\n')
            (home/'commander/prompt_multilingual.txt').write_bytes(b'Praxis mehrsprachig\r\n')
            values=core.defaults(hw,home)
            values['asr_lead_ms']=8000
            (home/core.RESUME_FILE).write_text(json.dumps({k:values[k] for k in core.RESUME_FIELDS}))
        result=core.bootstrap(hw,home)
    elif action=='validate':
        core.validate(data,hw)
        result=core.plan(data,hw)
        result['policy']=tomllib.loads(core.commander_toml(data,home/'version',home))['policy']
    else:
        assert action=='mac-memory'
        result=core.mac_memory.recommendation(data,32,core.CATALOG)
    print(json.dumps(result))
`;
function call(action, input) {
  return JSON.parse(execFileSync('python3.12',['-B','-c',backend],{
    cwd:payload, input:JSON.stringify([action,input]),encoding:'utf8'}));
}
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try {
    for(const mode of ['new','saved','resume','llm']) {
      const page=await browser.newPage({viewport:{width:1080,height:780}});
      page.setDefaultTimeout(5000);
      const failures=[];
      page.on('pageerror',err=>failures.push(err.message));
      let sent,review;
      await page.route('**/*',async route=>{
        const url=new URL(route.request().url());
        if(url.pathname==='/') return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(payload,'installer/ui.html'))});
        if(url.pathname.startsWith('/assets/'))return route.fulfill({status:204,body:''});
        const action=url.pathname.split('/').pop();
        assert.ok(['bootstrap','validate','mac-memory'].includes(action),action);
        const input=action==='bootstrap'?['resume','saved'].includes(mode):route.request().postDataJSON();
        const json=call(action,input);
        if(action==='validate'){sent=input;review=json;}
        await route.fulfill({json});
      });
      await page.goto('http://127.0.0.1:18773/');
      await page.locator('#loading').waitFor({state:'detached'});
      if(mode==='resume')await page.locator('#mac-recover').click();
      if(mode==='llm')await page.locator('input[name="server_role"][value="llm"]').check();
      const next=()=>page.locator('#next').click();
      await next(); await next();
      const lead=page.locator('#asr_lead_ms');
      assert.equal(await lead.isVisible(),mode!=='llm');
      if(mode==='llm'){assert.deepEqual(failures,[]);await page.close();continue;}
      const expected={new:4000,saved:6000,resume:8000}[mode];
      assert.equal(await lead.inputValue(),String(expected));
      assert.deepEqual(await lead.locator('option').evaluateAll(nodes=>nodes.map(n=>Number(n.value))),[700,2000,4000,6000,8000]);
      if(mode==='new'){
        await lead.scrollIntoViewIfNeeded();
        await page.locator('#asr-lead-field').screenshot({path:path.join(evidence,'Commander-Vorlauf.png')});
      }
      await next();
      const social=page.locator('#field-list input[value="sozialanamnese"]');
      assert.equal(await social.isChecked(),false);
      if(mode==='new'){
        await social.check();
        await page.locator('#field-list').screenshot({path:path.join(evidence,'Commander-Felder.png')});
      }
      await next();
      await page.waitForFunction(()=>document.body.innerText.includes('Whisper-Vorlauf für Deutsch'));
      assert.equal(review.policy.asr_lead_ms,expected);
      if(mode==='new')assert.ok(review.policy.enabled_fields.includes('sozialanamnese'));
      else {
        assert.deepEqual(review.policy.enabled_fields,['anamnese','sonografie']);
        assert.equal(sent.prompt,'Praxis Deutsch\r\n');
        assert.equal(sent.multilingual_prompt,'Praxis mehrsprachig\r\n');
      }
      assert.deepEqual(failures,[]);
      console.log('PASS',mode,expected,review.policy.enabled_fields);
      await page.close();
    }
    console.log('PASS LLM only hides lead selection');
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
