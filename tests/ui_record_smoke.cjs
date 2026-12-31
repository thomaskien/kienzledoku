// Optional browser regression for the real session/UI with synthetic audio and FHIR.
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
let phase = 'startup';

(async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'record-live-test-'));
  const child = spawn(process.argv[2] || 'python3', ['-u', 'tests/fixtures/ui_record_session.py'], {
    cwd: root, env: { ...process.env, KIENZLEDOKU_CONFIG_DIR: directory, KIENZLEDOKU_TEST_COMMANDER_UI: "single" },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stderr.resume();
  const exited = new Promise(resolve => child.once('close', resolve));
  let browser;
  try {
    const url = await new Promise((resolve, reject) => {
      const lines = readline.createInterface({ input: child.stdout });
      const timer = setTimeout(() => reject(new Error('Startup timeout')), 10000);
      lines.once('line', value => { clearTimeout(timer); lines.close(); resolve(value); });
      child.once('exit', () => { clearTimeout(timer); reject(new Error('Server stopped')); });
      child.once('error', () => { clearTimeout(timer); reject(new Error('Server failed')); });
    });
    browser = await chromium.launch({ channel: process.argv[3] || 'chrome', headless: true });
    const page = await browser.newPage();
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on('pageerror', () => errors.push('script'));
    phase = 'automatic recording before patient response';
    await page.goto(url);
    await page.getByRole('heading', { name: 'Aufnahme läuft', exact: true }).waitFor();
    await page.waitForFunction(() => document.querySelector('#live-transcript').textContent.includes('Übelkeit'));
    assert.equal(await page.locator('#patient-name').innerText(), 'Patient wird geladen …');
    assert.equal(await page.locator('#live-transcript').textContent(), 'Ärztliche Äußerung: Öl, Füße, Übelkeit – α.');
    await page.getByText('Verarbeitung: Basis', { exact: true }).waitFor();
    assert.equal(await page.locator('#processing-quality').count(), 0);
    phase = 'live VAD and threshold, client persistence';
    assert.equal(await page.locator('#audio-settings').evaluate(el => el.open), false);
    assert.equal(await page.locator('#vad-enabled').isVisible(), false);
    assert.equal(await page.locator('#audio-settings').evaluate(el => el.nextElementSibling.classList.contains('technical')), true);
    assert.equal(await page.locator('.primary-screen #audio-settings').count(), 0);
    await page.getByText('Aufnahme-Einstellungen', { exact: true }).click();
    phase = 'threshold handle inside transparent live meter';
    let inputLevel = -36;
    await page.route('**/status', async route => {
      const response = await route.fetch(), data = await response.json();
      data.audio_dbfs = inputLevel;
      await route.fulfill({response,json:data});
    });
    await page.waitForFunction(() => document.querySelector('#input-meter').getAttribute('aria-valuenow') === '-36');
    for (const width of [1280,520]) {
      phase = 'integrated meter geometry at '+width;
      await page.setViewportSize({width,height:960});
      await page.locator('.level-meter').scrollIntoViewIfNeeded();
      const meter = await page.locator('#input-meter').boundingBox();
      const slider = await page.locator('#silence-threshold').boundingBox();
      assert.ok(slider.y <= meter.y && slider.y+slider.height >= meter.y+meter.height,'Slider must overlay meter');
      for (const threshold of [-80,-50,-20]) {
        phase = 'integrated meter click at '+width+' / '+threshold;
        // The native handle's centre and the live fill must use the same dBFS
        // coordinates, even though the slider has narrower permitted bounds.
        const x=meter.x+meter.width*(threshold+96)/96;
        await page.mouse.click(x,slider.y+slider.height/2);
        assert.equal(await page.locator('#silence-threshold').inputValue(),String(threshold));
      }
      const transparent=await page.locator('#silence-threshold').evaluate(el => [null,'::-webkit-slider-runnable-track','::-webkit-slider-thumb'].every(pseudo=>getComputedStyle(el,pseudo).backgroundColor==='rgba(0, 0, 0, 0)'));
      assert.ok(transparent,'Slider track, progress and thumb must not cover live level');
    }
    await page.setViewportSize({width:1280,height:960});
    await page.locator('#silence-threshold').fill('-50');
    inputLevel=-72;
    await page.waitForFunction(() => document.querySelector('#input-meter').getAttribute('aria-valuenow') === '-72');
    await page.waitForFunction(() => {const el=document.querySelector('.input-meter-fill');return Math.round(el.getBoundingClientRect().width/el.parentElement.getBoundingClientRect().width*100)===25;});
    inputLevel=-24;
    await page.waitForFunction(() => document.querySelector('#input-meter').getAttribute('aria-valuenow') === '-24');
    await page.waitForFunction(() => {const el=document.querySelector('.input-meter-fill');return Math.round(el.getBoundingClientRect().width/el.parentElement.getBoundingClientRect().width*100)===75;});
    assert.equal(await page.locator('#silence-threshold').inputValue(),'-50','Live level must not move the threshold');
    if(process.argv[4]) await page.locator('#audio-settings').screenshot({path:process.argv[4]});
    await page.unroute('**/status');
    phase = 'live VAD and threshold, client persistence';
    assert.equal(await page.locator('#multilingual').isChecked(), false);
    assert.equal(await page.locator('.topbar #multilingual').count(), 1);
    assert.equal(await page.locator('#vad-pause').inputValue(), '2000');
    await page.locator('#vad-pause').fill('1600');
    await page.locator('#vad-enabled').uncheck();
    await page.locator('#multilingual').check();
    await page.waitForFunction(() => document.querySelector('#vad-pause').value === '500');
    assert.equal(await page.locator('#vad-pause').isDisabled(), true);
    await page.locator('#silence-threshold').fill('-62');
    await page.waitForFunction(() => document.querySelector('#audio-controls-message').textContent.includes('Für diesen Client gespeichert'));
    let state = await (await page.request.get(new URL('/status', page.url()).href)).json();
    assert.equal(state.vad_enabled, false); assert.equal(state.silence_threshold_dbfs, -62);
    assert.equal(state.multilingual, true);
    assert.match(fs.readFileSync(path.join(directory, 'config.toml'), 'utf8'), /silence_threshold_dbfs = -62/);
    await page.locator('#silence-threshold').focus();
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => document.querySelector('#audio-controls-message').textContent.includes('Für diesen Client gespeichert'));
    assert.equal(await page.locator('#silence-threshold').inputValue(), '-61');
    await page.reload();
    assert.equal(await page.locator('#audio-settings').evaluate(el => el.open), false);
    await page.getByText('Aufnahme-Einstellungen', { exact: true }).click();
    assert.equal(await page.locator('#vad-enabled').isChecked(), false);
    assert.equal(await page.locator('#multilingual').isChecked(), true);
    assert.equal(await page.locator('#silence-threshold').inputValue(), '-61');
    await page.locator('#vad-enabled').check();
    await page.locator('#vad-pause').fill('700');
    await page.locator('#multilingual').uncheck();
    await page.waitForFunction(() => document.querySelector('#vad-pause').value === '1600');
    await page.waitForFunction(() => document.querySelector('#audio-controls-message').textContent.includes('Für diesen Client gespeichert'));
    const prefs = fs.readFileSync(path.join(directory, 'config.toml'), 'utf8');
    assert.match(prefs, /multilingual = false/);
    assert.match(prefs, /vad_pause_ms = 1600/);
    assert.match(prefs, /multilingual_pause_ms = 700/);
    phase = 'patient arrives while recording continues';
    await page.evaluate(() => { window.syntheticUnchangedPage = true; });
    fs.writeFileSync(path.join(directory, 'allow-patient'), 'synthetic');
    await page.waitForFunction(() => document.querySelector('#patient-name').textContent === 'Testperson, ÄÖÜ');
    assert.equal(await page.locator('#patient-birth').innerText(), '02.01.2000');
    assert.equal(await page.locator('#patient-error').isVisible(), false);
    assert.equal(await page.evaluate(() => window.syntheticUnchangedPage), true);
    phase = 'local suggestions in the recording text only';
    const panel = page.locator('#live-corrections');
    const live = page.locator('#live-transcript');
    const stop = page.getByRole('button', { name: 'Aufnahme stoppen', exact: true });
    const row = index => page.locator('.correction-row').nth(index);
    const block = id => fs.writeFileSync(path.join(directory, 'block-' + id), 'synthetic');
    const stopBefore = await stop.boundingBox();
    const areaBefore = await page.locator('.live-area').boundingBox();
    assert.equal(await panel.isVisible(), false);
    block(2);
    await page.waitForFunction(() => document.getElementById('live-transcript').textContent.endsWith('402'));
    assert.equal(await panel.isVisible(), false);
    block(3);
    await panel.getByText('3 offen').waitFor();
    assert.deepEqual(await stop.boundingBox(), stopBefore);
    assert.deepEqual(await page.locator('.live-area').boundingBox(), areaBefore);
    assert.equal(await live.locator('mark').first().textContent(), '402 mal täglich');
    if (process.env.RECORD_TEST_PREVIEW) await page.locator('.recording-workspace').screenshot({path:process.env.RECORD_TEST_PREVIEW});
    await row(0).getByText('✓ 400 zweimal täglich').click();
    await live.locator('mark.applied').waitFor();
    assert.match(await live.textContent(), /Ibuprofen 400 zweimal täglich\./);
    await row(0).getByText('Rückgängig').click();
    await panel.getByText('3 offen').waitFor();
    assert.match(await live.textContent(), /Ibuprofen 402 mal täglich\./);
    await row(1).getByText('Original lassen').click();
    await row(1).getByText('Original beibehalten').waitFor();
    await row(2).getByRole('button', {name:'Vorschlag bearbeiten'}).click();
    const editor = row(2).locator('input');
    await editor.press('Escape');
    await row(2).getByRole('button', {name:'Vorschlag bearbeiten'}).click();
    await editor.fill('eigene Angabe <Test>');
    block(4);
    await row(3).waitFor();
    assert.equal(await editor.inputValue(), 'eigene Angabe <Test>');
    assert.equal(await editor.evaluate(el => el === document.activeElement), true);
    await editor.press('Enter');
    await row(2).getByText('Rückgängig').waitFor();
    assert.equal(await live.locator('test').count(), 0);
    assert.match(await live.textContent(), /eigene Angabe <Test>/);
    await page.setViewportSize({width:520, height:850});
    assert.ok(await panel.evaluate(el => el.scrollWidth === el.clientWidth && el.scrollHeight > el.clientHeight));
    await page.setViewportSize({width:1280, height:960});
    await page.reload();
    await row(2).getByText('Rückgängig').waitFor();
    phase = 'immediate stop includes a pending local choice even if the click request hangs';
    await page.evaluate(() => {
      const original = window.fetch;
      window.fetch = (url, opts) => opts?.body?.get('do') === 'speech_correction'
        ? new Promise(() => {}) : original(url, opts);
    });
    const stopping = page.waitForRequest(req => req.method() === 'POST' &&
      new URLSearchParams(req.postData()).get('do') === 'speech_stop');
    await row(0).getByText('✓ 400 zweimal täglich').click();
    await stop.click();
    await page.getByRole('button', { name: 'Aufnahme fortsetzen', exact: true }).waitFor();
    const stopData = new URLSearchParams((await stopping).postData());
    assert.equal(stopData.get('pending_choice'), 'accept');
    assert.equal(stopData.has('suggestion'), false);
    assert.equal(await page.locator('#diarized-text').inputValue(),
      'Ärztliche Äußerung: Öl, Füße, Übelkeit – α. 🩺 Ibuprofen 400 zweimal täglich. ASS 101-mal täglich. Ramipril eigene Angabe <Test>. Gabapentin 303 mal am Tag.');
    assert.equal(await panel.count(), 0);
    assert.equal(await page.locator('#audio-settings').count(), 0);
    assert.equal(await page.locator('#silence-threshold').count(), 0);
    // Status polling must still work without the recording-only controls.
    await page.route('**/status', async route => {
      const response = await route.fetch(); const data = await response.json();
      data.services.asr.status = 'ready';
      await route.fulfill({ response, json: data });
    });
    await page.waitForFunction(() => document.querySelector('#asr-server').classList.contains('ready'));
    await page.unroute('**/status');
    assert.equal(await page.locator('#sozialanamnese').count(), 1);
    assert.equal(await page.locator('#sozialanamnese').getAttribute('name'), 'sozialanamnese');
    const review = page.getByRole('checkbox', {name: 'Ich habe die Dokumentation überprüft und ggf. korrigiert: Alles ist korrekt.'});
    const write = page.getByRole('button', {name: 'In T2med übernehmen'});
    assert.equal(await review.isChecked(), false);
    assert.equal(await write.isDisabled(), true);
    await review.check();
    assert.equal(await write.isEnabled(), true);
    await page.getByRole('button', { name: 'Aufnahme fortsetzen', exact: true }).click();
    await page.getByRole('heading', { name: 'Aufnahme läuft', exact: true }).waitFor();
    assert.equal(await page.locator('#audio-settings').evaluate(el => el.open), false);
    assert.equal(await page.locator('#silence-threshold').inputValue(), '-61');
    await page.getByRole('button', { name: 'Aufnahme stoppen', exact: true }).click();
    await page.getByRole('button', { name: 'Aufnahme fortsetzen', exact: true }).waitFor();
    assert.equal(await review.isChecked(), false);
    assert.equal(await write.isDisabled(), true);
    assert.equal(await page.locator('#audio-settings').count(), 0);
    await page.getByText('Technische Informationen', { exact: true }).click();
    await page.getByRole('button', { name: 'Patient neu laden', exact: true }).click();
    await page.getByRole('button', { name: 'Aufnahme fortsetzen', exact: true }).waitFor();
    assert.equal(errors.length, 0);
    phase = 'close';
    page.once('dialog', dialog => dialog.dismiss());
    await page.getByRole('button', { name: 'Fenster schließen und verwerfen', exact: true }).click();
    assert.equal(child.exitCode, null);
    assert.equal((await page.request.get(new URL('/status', page.url()).href)).status(), 200);
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Fenster schließen und verwerfen', exact: true }).click();
    const timeout = setTimeout(() => child.kill(), 10000);
    const exitCode = await exited;
    clearTimeout(timeout);
    assert.equal(exitCode, 0);
    console.log('Record UI: local suggestions, edit, keep, undo, pending choice at stop, transparent threshold handle inside live meter, matching scale at two widths, keyboard/client persistence, recording-only controls, stop/restart and close OK');
  } finally {
    if (browser) await browser.close();
    if (child.exitCode === null) { child.kill(); await exited; }
    fs.rmSync(directory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error('Record UI regression failed during ' + phase + ' (' + error.name + '). Private URLs omitted.');
  if (error.name === 'AssertionError') console.error(error.message);
  process.exitCode = 1;
});
