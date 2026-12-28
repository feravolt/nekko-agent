// Run with NEKKO_LAYOUT_SANDBOX=agents-sandbox.cjs and layout-evidence-integration.cjs.
const { app, BrowserWindow, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { outputDir, useProfile, isolate, sleep } = require('./evidence-runtime.cjs');
const out = outputDir();
useProfile(app, out);
const unsafe = new RegExp('[<>/' + String.fromCharCode(0x2028, 0x2029) + ']', 'g');
const js = (v) => JSON.stringify(v).replace(unsafe, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
const report = { captures: [], checks: [], errors: [] };

app.whenReady().then(async () => {
  isolate(session, { devtools: true });
  const win = new BrowserWindow({ width: Number(process.env.NEKKO_SETTINGS_WIDTH) || 1280, height: 900, useContentSize: true, show: false, focusable: false, skipTaskbar: true, webPreferences: { sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  win.on('focus', () => report.errors.push('took focus'));
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message.slice(0, 500)); });
  const run = (s) => win.webContents.executeJavaScript(s, true);
  // A hidden window can hand back its last paint: invalidate first so each shot is fresh.
  const shot = async (name) => { win.webContents.invalidate(); await sleep(600); const f = path.join(out, `${name}.png`); fs.writeFileSync(f, (await win.capturePage(undefined, { stayHidden: true })).toPNG()); report.captures.push(f); };
  try {
    await win.loadFile(path.join(out, 'index.html'));
    for (let i = 0; i < 100 && !(await run('!!window.layoutFixture')); i++) await sleep(100);
    const click = async selector => { await run('document.querySelector('+js(selector)+').click()'); await sleep(350); };
    await run(`(async () => {
        window.addEventListener('error',e=>console.error(e.message));
        const f = layoutFixture;
        window.nekkoChrome.atomic = {run: async () => 'ok', cancel() {}};
        f.bridge.profilesList = async () => ({activeProfileId:'sample'});
        const kilo = { id:'kilo-free', kind:'openai-compat', label:'Kilo Free', enabled:true, baseUrl:'https://ai-gateway.kilo.ai/api/v1' };
        const local = { id:'nekko-engine', enabled:true, kind:'llamacpp', label:'Nekko' };
        const model = { id:'muse/Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3', providerId:local.id, name:'Muse Glimmer 1.5 · R3', contextWindow:131072 };
        Object.assign(f.settings,{ language:'ru', providers:[local,kilo], defaultProviderId:local.id, defaultModelId:model.id });
        f.bridge.listProviders = async () => [local,kilo];
        f.bridge.engineModels = async () => [model];
        f.bridge.listModels = async () => [];

        f.bridge.listModelsStatus = async () => ({ models:[model] });
        f.composerSeed = record => Object.assign(record,{providerId:local.id, modelId:model.id, offline:false, autoModel:false});
      await f.showFolderComposer(true, true, 'full', '');
        f.store.setState({ providers:[local,kilo], providersLoaded:true, activeProviderId:local.id, activeModelId:model.id });
      })()`);
    await sleep(1000);
    for (const [width, height] of [[720, 560], [900, 620], [1120, 700]]) {
      win.setContentSize(width, height);
      await sleep(450);
      const visible = await run(`[document.querySelector('[data-atomic-controls] button'),
          document.querySelector('[data-model-chip-name]')].every(el => {
        const box = el?.getBoundingClientRect();
        return box?.width > 0 && box.height > 0 && box.left >= 0 && box.top >= 0
          && box.right <= innerWidth + 1 && box.bottom <= innerHeight + 1;
      })`);
      if (!visible) throw Error('Chat controls out of view at ' + width + 'x' + height);
      report.checks.push('chat ' + width + 'x' + height);
    }
    win.setContentSize(1280, 900);
    await sleep(450);
    await click('[data-atomic-controls] button');
    await shot('swarm');
      if (!await run("!!document.querySelector('[data-atomic-panel] [data-primary-model]')")) throw Error('Missing swarm popup');
    await click('[data-atomic-panel] button[data-swarm-mode="cloud"]');
    if (!await run(`!!document.querySelector('[data-swarm-mode="cloud"][aria-pressed="true"]')`)) throw Error('Kilo mode did not open');
    const expected = require('../src/atomic/kilo-models.json').map((model, index) => `№${index + 1} ${model.name}`);
    const rows = await run(`[...document.querySelectorAll('[data-atomic-panel] details[open] label input[type=checkbox]')]
      .map(input => input.nextElementSibling?.innerText.trim())`);
    if (expected.length !== 7 || JSON.stringify(rows) !== JSON.stringify(expected)) throw Error('Incorrect Kilo order ' + rows);
    report.checks.push('Kilo models ' + rows.join(', '));
    await shot('kilo');
    await click('[data-atomic-controls] button');
    for (const surface of ['window', 'composer', 'full']) {
      await run(`(async () => {
        const f = layoutFixture, { providers, activeProviderId, activeModelId } = f.store.getState();
        await f.showFolderComposer(false, true, ${js(surface)}, '');
        f.store.setState({ providers, activeProviderId, activeModelId });
      })()`);
      for (const [width, height] of [[720, 560], [900, 620], [1120, 700]]) {
        win.setContentSize(width, height);
        await sleep(520);
        const layout = await run(`(() => {
          const bar = document.querySelector('.composer-bar');
          const row = document.querySelector('[data-composer-mode-row]');
          const editor = document.querySelector('.composer-editor-wrap > [contenteditable]');
          const box = row.getBoundingClientRect();
          return { inside: bar.contains(row), overflow: bar.scrollWidth - bar.clientWidth,
            visible: box.width > 0 && box.left >= 0 && box.right <= innerWidth + 1,
            editor: editor?.getBoundingClientRect().height };
        })()`);
        if (width !== 900) await shot(surface + '-' + width);
        report.checks.push({ surface, width, ...layout });
        if (!layout.inside || !layout.visible || layout.overflow > 1 || !(layout.editor >= 76)) report.errors.push(surface + ' toolbar at ' + width);
      }
    }
    if (win.isVisible()) throw Error('fixture became visible');
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  if (report.errors.length) console.error(report.errors);
  app.exit(report.errors.length ? 1 : 0);
});
