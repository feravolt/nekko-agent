// Run with NEKKO_LAYOUT_SANDBOX=library-removal-sandbox.cjs and layout-evidence-integration.cjs.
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
    await run(`(async () => {
      const f = layoutFixture;
      localStorage.setItem('nekko.libraryIntroSeen','1');
      localStorage.setItem('nekko.libraryLayout','list');
      localStorage.setItem('nekko.ui.locale','ru');
      f.bridge.listDir = async root => root.endsWith('nekko-designs') ?
        ['Календарь','Карта','Расписание'].map(stem => ({name:stem+'.html',path:root+'/'+stem+'.html',dir:false})) : [];
      window.nekkoChrome.removeLibraryFile = async () => 'hide';
      f.store.setState({settings:{ ...f.settings, language:'ru', workspaces:[{id:'sample',name:'Проект',path:'C:/Demo'}] }, sessions:[], refreshSessions:async () => {}, loadSharedCopies:async () => {}});
      await f.showLibrary();
    })()`);
    await sleep(1400);
    const count = () => run('document.querySelectorAll("[data-artifact-row]").length');
    if (await count() !== 3) throw Error(await run('document.body.innerText.slice(0,400)'));
    await shot('library');
    if (!process.env.NEKKO_TEST_LABEL.endsWith('before')) {
      const click = async selector => { await run('document.querySelector('+js(selector)+').click()'); await sleep(350); };
      await click('[data-library-remove]');
      if (await count() !== 2) throw Error('item still visible');
      await click('[data-library-hidden]');
      await shot('hidden');
      if (await count() !== 1) throw Error('expected one hidden file');
      await click('[data-library-restore]');
      if (await count() !== 3) throw Error('restore failed');
      await run(`(async () => {
        const f = layoutFixture;
        const local = { id:'nekko-engine', enabled:true, kind:'llamacpp', label:'Nekko' };
        const model = { id:'swift/Swift-Qwen4', providerId:local.id, name:'Swift', contextWindow:131072 };
        Object.assign(f.settings,{ language:'ru', providers:[local], defaultProviderId:local.id, defaultModelId:model.id });
        f.bridge.listProviders = async () => [local];
        f.bridge.listModels = async () => [];
        f.catalogRequests = 0;
        f.bridge.listModelsStatus = async () => ++f.catalogRequests === 1
          ? { models:[], error:'401 Invalid API key' } : { models:[model] };
        f.composerSeed = record => Object.assign(record,{providerId:local.id, modelId:model.id, offline:true, autoModel:false});
        await f.showFolderComposer(true, true, 'full', '');
        f.store.setState({ providers:[local], providersLoaded:true, activeProviderId:local.id, activeModelId:model.id });
      })()`);
      await sleep(1900);
      const result = await run(`[layoutFixture.catalogRequests, document.querySelector('[data-model-trigger]')?.innerText, !!document.querySelector('[data-model-unavailable]')]`);
      await shot('swift');
      if (result[0] < 2 || !result[1]?.includes('Swift') || result[2]) throw Error('Swift picker ' + JSON.stringify(result));
    }
    if (win.isVisible()) throw Error('fixture became visible');
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  if (report.errors.length) console.error(report.errors);
  app.exit(report.errors.length ? 1 : 0);
});
