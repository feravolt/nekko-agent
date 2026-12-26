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
        const model = { id:'swift/Swift-Qwen4-35B', providerId:local.id, name:'Swift', contextWindow:131072 };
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
    await click('[data-atomic-controls] button');
    await shot('swarm');
      if (!await run("!!document.querySelector('[data-atomic-panel] [data-primary-model]')")) throw Error('Missing swarm popup');
    await run(`(() => {
        const mode = document.querySelector('[data-atomic-panel] > label select');
        mode.value = 'cloud';
        mode.dispatchEvent(new Event('change', {bubbles:true}));
      })()`);
    await sleep(350);
      const rows = await run(`[...document.querySelectorAll('[data-atomic-panel] > label input[type=checkbox]')].map(x => x.parentElement.innerText.trim().slice(0,2))`);
      if (rows.join() !== '№1,№2,№3,№4,№5,№6,№7') throw Error('Incorrect Kilo order '+rows);
    await shot('kilo');
    if (win.isVisible()) throw Error('fixture became visible');
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  if (report.errors.length) console.error(report.errors);
  app.exit(report.errors.length ? 1 : 0);
});
