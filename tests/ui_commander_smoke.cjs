// Commander selection/result UI with synthetic audio and patient context only.
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');

(async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'record-commander-test-'));
  fs.writeFileSync(path.join(directory, 'allow-patient'), 'synthetic');
  const child = spawn(process.argv[2] || 'python3', ['-u', 'tests/fixtures/ui_record_session.py'], {
    cwd: root,
    env: { ...process.env, KIENZLEDOKU_CONFIG_DIR: directory, KIENZLEDOKU_TEST_COMMANDER_UI: process.env.KIENZLEDOKU_TEST_COMMANDER_UI || '1' },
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
      child.once('error', reject);
    });
    browser = await chromium.launch({ channel: process.argv[3] || 'chrome', headless: true });
    const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on('pageerror', () => errors.push('script'));
    await page.goto(url);
    await page.getByRole('heading', { name: 'Aufnahme läuft', exact: true }).waitFor();
    const quality = page.getByLabel('Verarbeitungsqualität');
    const modern = process.env.KIENZLEDOKU_TEST_COMMANDER_UI === 'models';
    const chosen = modern ? '@qwen' : 'gruendlich';
    const labels = modern ? ['Sehr gründlich · Qwen', 'Sehr gründlich · Bonsai'] : ['Standard (Basis)', 'Basis', 'Gründlich', 'Sehr gründlich'];
    if (modern) assert.equal(await quality.inputValue(), '@bonsai');
    assert.equal(await page.getByText('Wird erst nach dem Ende der Aufnahme angewendet.', { exact: true }).count(), 0);
    assert.deepEqual(await quality.locator('option').allTextContents(), labels);
    await quality.selectOption(chosen);
    await page.getByRole('heading', { name: 'Aufnahme läuft', exact: true }).click();
    // At least one status refresh must preserve the user's local selection.
    await page.waitForFunction(() => document.querySelector('#processing-quality').dataset.profiles);
    assert.equal(await quality.inputValue(), chosen);
    assert.deepEqual(await quality.locator('option').allTextContents(), labels);
    await page.getByRole('button', { name: 'Aufnahme stoppen', exact: true }).click();
    await page.getByRole('button', { name: 'Aufnahme fortsetzen', exact: true }).waitFor();
    assert.equal(await page.getByLabel('Verarbeitungsqualität').inputValue(), chosen);
    assert.equal(await page.locator('#audio-settings').count(), 0);
    await page.waitForFunction(() => document.querySelector('#processing-quality').dataset.profiles);
    assert.deepEqual(await page.getByLabel('Verarbeitungsqualität').locator('option').allTextContents(), labels);
    const expected = modern ? 'Angefordert: Sehr gründlich · Qwen · Erstellt mit: Sehr gründlich · Qwen' : 'Angefordert: Gründlich · Erstellt mit: Basis';
    await page.getByText(expected, { exact: true }).waitFor();
    if (!modern) await page.getByRole('status').filter({ hasText: 'Die Dokumentation wurde mit „Basis“ erstellt.' }).waitFor();
    assert.deepEqual(await page.locator('.doc-field textarea').evaluateAll(nodes => nodes.map(n => n.name)), ['anamnese','sozialanamnese','befund','ekg','sonografie','therapie','prozedere','notiz']);
    await page.getByText('Technische Informationen', { exact: true }).click();
    assert.match(await page.locator('.prompt-tooltip summary').getAttribute('title'), /Synthetischer aktiver Prompt/);
    assert.match(await page.locator('#asr-server').getAttribute('class'), /loading/);
    assert.match(await page.locator('#llm-server').getAttribute('class'), /standby/);
    assert.equal(errors.length, 0);
    if (process.argv[4]) {
      fs.mkdirSync(path.dirname(path.resolve(process.argv[4])), { recursive: true });
      await page.screenshot({ path: process.argv[4], fullPage: true });
    }
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Fenster schließen und verwerfen', exact: true }).click();
    const timeout = setTimeout(() => child.kill(), 10000);
    const exitCode = await exited;
    clearTimeout(timeout);
    assert.equal(exitCode, 0);
    console.log(modern ? 'Record: resident model and same-grade comparison across polling and stop OK' : 'Record: legacy selection and fallback notice OK');
  } finally {
    if (browser) await browser.close();
    if (child.exitCode === null) { child.kill(); await exited; }
    fs.rmSync(directory, { recursive: true, force: true });
  }
})().catch(error => {
  console.error('Commander UI regression failed (' + error.name + '). Private URLs omitted.');
  process.exitCode = 1;
});
