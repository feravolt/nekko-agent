// Set NEKKO_LAYOUT_SANDBOX=russian-settings-sandbox.cjs and run layout-evidence-integration.cjs.
// Exercise the real navigation and panels with synthetic local services in a hidden profile.
const { app, BrowserWindow, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { outputDir, useProfile, isolate, sleep } = require('./evidence-runtime.cjs');
const out = outputDir();
useProfile(app, out);
const unsafe = new RegExp('[<>/' + String.fromCharCode(0x2028, 0x2029) + ']', 'g');
const js = (v) => JSON.stringify(v).replace(unsafe, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
const report = { captures: [], checks: [], errors: [] };

const sync = { enabled: false, recoveryConfirmed: true, keyEpoch: null, lastSyncAt: null, error: null, progress: null, chats: 0, pushed: 0, pulled: 0, skipped: {}, fingerprint: null, joinCode: null, devices: [], usage: null };
const signedOut = { signedIn: false, account: null, oauthPending: false, keysStoredIn: 'Windows Credential Manager', sync: { ...sync, phase: 'signed-out' } };
app.whenReady().then(async () => {
  isolate(session, { devtools: true });
  const win = new BrowserWindow({ width: Number(process.env.NEKKO_SETTINGS_WIDTH) || 1280, height: 900, useContentSize: true, show: false, focusable: false, skipTaskbar: true, webPreferences: { sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  win.on('focus', () => report.errors.push('took focus'));
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message.slice(0, 500)); });
  const run = (s) => win.webContents.executeJavaScript(s, true);
  // A hidden window can hand back its last paint: invalidate first so each shot is fresh.
  const shot = async (name) => {
    const capture = async () => {
      win.webContents.invalidate();
      await sleep(400);
      return win.capturePage(undefined, { stayHidden: true });
    };
    await capture();
    const file = path.join(out, `${name}.png`);
    fs.writeFileSync(file, (await capture()).toPNG());
    report.captures.push(file);
  };
  try {
    await win.loadFile(path.join(out, 'index.html'));
    for (let i = 0; i < 100 && !(await run('!!window.layoutFixture')); i++) await sleep(100);
    await run(`(() => {
      const f = layoutFixture;
      const muse = 'muse/Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3';
      Object.assign(f.bridge, {
        cloudStatus: async () => (${js(signedOut)}), cloudRefresh: async () => (${js(signedOut)}),
        onCloudStatus: () => () => {}, connectionsStatus: async () => ({ connections: [] }),
        getUsageSummary: async () => ({ spending: {
          month: '2026-12', reportedUsd: 2.5, estimatedUsd: 0, unpricedRecords: 0,
          cacheNetUsd: 0.3, codeModeNetUsd: 0, codeModeNetTokens: 0,
          providers: [], credentials: [],
        } }),
        voicePacks: async () => ({ packs: [], ffmpeg: { source: 'system', path: 'C:/WINDOWS/ffmpeg.exe' } }),
        voiceStatus: async () => ({ installed: false }), listInstalledSkills: async () => [],
        listExternalSkills: async () => [], engineModels: async () => [{id:muse}, {id:'moss/MOSS-Qizhen-V4'}],
        updateSettings: async patch => ({ ...f.store.getState().settings, ...patch }),
      });
      let routes = { enabled:true, routes:Object.fromEntries(['tts','stt','sfx','music','image','edit','enhance','video'].map(k => [k,'auto'])) };
      window.nekkoStudio = { routes: async value => routes = value || routes, ready: async () => ({ stt: true, tts: true, wan: true }) };
      window.launchPassword = { enabled: async () => false };
      Object.assign(f.settings, { language: 'ru', defaultProviderId: 'nekko-engine', defaultModelId: muse,
        providers: [{id:'kilo-free',enabled:true,kind:'openai-compat',baseUrl:'https://ai-gateway.kilo.ai/api/v1',label:'Kilo Free'},
                    {id:'nekko-engine',enabled:true,kind:'llamacpp',label:'Muse'}] });
      f.bridge.listProviders = async () => f.settings.providers;
      f.store.setState({ settings: { ...f.settings }, providers: f.settings.providers, view: 'chat' });
    })()`);
    await sleep(300);
    await run("layoutFixture.store.setState({ view: 'settings' })");
    await sleep(1500);
    const pages = await run("[...document.querySelectorAll('.settings-nav-item')].map(e => e.innerText)");
    if (!pages.includes('Безопасность')) throw Error('Russian settings missing');
    for (let n = 0; n < pages.length; n++) {
      await run(`document.querySelectorAll('.settings-nav-item')[${n}].click()`);
      await sleep(400);
      if (pages[n] === 'Расходы и лимиты') {
        const words = await run("document.body.innerText");
        if (!words.includes('Расходы на API за месяц') || /Monthly API spending|Not counted|Reported charges/.test(words)) {
          report.errors.push('Missing Russian usage page');
        }
        await shot('ru-usage');
      }
      const panels = await run(`[...document.querySelectorAll('[data-settings-panel]')]
        .filter(e => e.clientWidth).map(e => e.dataset.settingsPanel)`);
      for (const id of panels) {
        const panel = "document.getElementById(" + js('settings-' + id) + ")";
        await run(`(() => {
          const section = ${panel};
          const button = section.querySelector('button[aria-expanded]');
          if (button?.getAttribute('aria-expanded') === 'false') button.click();
          section.scrollIntoView({ block: 'start' });
        })()`);
        await sleep(250);
        const check = await run(`(() => {
          const section = ${panel};
          const controls = [...section.querySelectorAll('button,label,h2,h3,p,summary')].filter(e => e.clientWidth);
          return {
            id: ${js(id)}, count: controls.length,
            open: section.querySelector('button')?.getAttribute('aria-expanded') === 'true',
            clipped: controls.filter(e => e.scrollWidth > e.clientWidth + 3 && e.innerText).map(e => e.innerText.slice(0, 48)),
            placeholders: [...section.querySelectorAll('input[placeholder],textarea[placeholder]')].filter(e => {
              if (!e.clientWidth || !e.placeholder) return false;
              const style = getComputedStyle(e);
              const ctx = document.createElement('canvas').getContext('2d');
              ctx.font = style.font;
              return ctx.measureText(e.placeholder).width > e.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
            }).map(e => e.placeholder),
            words: section.innerText,
          };
        })()`);
        report.checks.push(check);
        if (!check.open || check.clipped.length) report.errors.push({ id, clipped: check.clipped });
        if (['instructions', 'security', 'voice', 'agents-page'].includes(id)) await shot('ru-' + id);
        if (id === 'instructions') {
          await run(`(async () => {
            const core = () => document.querySelector('[data-local-instructions] textarea');
            const original = core().value;
            if (!original.includes('Неко') || original.length > 1000) throw Error('Missing compact rules');
            // A non-focusable evidence window needs the bubbling focusout that React handles.
            core().value = 'Проверка правил';
            core().dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
            await new Promise(done => setTimeout(done, 130));
            if (layoutFixture.store.getState().settings.promptProfiles?.coreInstructions !== 'Проверка правил') throw Error('Rules were not saved');
            document.querySelector('[data-local-instructions] button').click();
            await new Promise(done => setTimeout(done, 130));
            if (core().value !== original) throw Error('Rules were not restored');
          })()`);
        }
        if (id === 'aio-model') {
          await run(`(async () => {
            const selector = document.querySelector('[data-primary-model] select');
            const muse = layoutFixture.settings.defaultModelId;
            const roster = ${js(require('../src/atomic/kilo-models.json').map(m => m.id))};
            if (roster.length !== 5 || selector?.value !== muse ||
                JSON.stringify([...selector.options].map(o => o.value)) !== JSON.stringify([muse,...roster]))
              throw Error('Expected Muse and the five ranked Kilo models');
            for (const option of [...selector.options].slice(1)) {
              selector.value = option.value;
              selector.dispatchEvent(new Event('change', {bubbles:true}));
              await new Promise(done => setTimeout(done, 60));
              const s = layoutFixture.store.getState().settings;
              if (s.defaultProviderId !== 'kilo-free' || s.defaultModelId !== option.value || s.defaultSessionOptions?.autoModel !== false)
                throw Error('Failed to set primary model');
              if (selector.options[0].value !== muse) throw Error('Local model disappeared');
            }
            selector.value = muse;
            selector.dispatchEvent(new Event('change', {bubbles:true}));
            await new Promise(done => setTimeout(done, 60));
            const restored = layoutFixture.store.getState().settings;
            if (restored.defaultProviderId !== 'nekko-engine' || restored.defaultModelId !== muse)
              throw Error('Failed to restore Muse');
            selector.scrollIntoView({block:'center'});
          })()`);
          await shot('ru-primary');
        }
        if (id === 'media-routing') {
          await run("document.querySelector('[data-media-routes]').scrollIntoView({block:'center'})");
          await shot('ru-media');
          const total = await run(`(async () => {
            const list = [...document.querySelectorAll('[data-media-mode]')];
            const select = list[0];
            for (const mode of ['online','local','auto']) {
              select.value = mode;
              select.dispatchEvent(new Event('change',{bubbles:true}));
              await new Promise(done => setTimeout(done,60));
              const cfg = await window.nekkoStudio.routes();
              if (cfg.enabled !== (mode !== 'local') || Object.keys(cfg.routes).length !== 8 ||
                  Object.values(cfg.routes).some(m => m !== mode)) throw Error('Wrong global mode '+mode);
            }
            document.querySelector('[data-media-routes] details').open = true;
            const services = [...document.querySelectorAll('[data-alternative]')];
            if (services.length !== 3) throw Error('Missing alternate providers');
            for (const opt of services) {
              if (opt.dataset.alternative === 'edit') {
                opt.value = 'filters';
                opt.dispatchEvent(new Event('change', {bubbles:true}));
                await new Promise(done => setTimeout(done, 40));
                if ((await window.nekkoStudio.routes()).alternatives.edit !== 'filters') throw Error('Failed to choose filters');
              }
              opt.value = 'alt';
              opt.dispatchEvent(new Event('change', {bubbles:true}));
              await new Promise(done => setTimeout(done, 40));
              if (!(await window.nekkoStudio.routes()).alternatives[opt.dataset.alternative]) throw Error('Failed to select alternative');
            }
            return list.length;
          })()`);
          await shot('ru-alternatives');
          if (total !== 1) report.errors.push('Expected one global media selection');
        }
        if (id === 'voice') {
          await run("document.querySelector('[data-local-speech]').scrollIntoView({block:'center'})");
          await shot('voice-select');
        }
      }
    }
    if (!pages.includes('Расходы и лимиты')) throw Error('Missing usage navigation');
    if (win.isVisible()) throw Error('fixture became visible');
    if (!report.checks.some(c => c.id === 'aio-model')) throw Error('Missing primary model panel');
    if (report.checks.length < 45) throw Error('Missing settings panels');
    console.log('Panels', report.checks.length, 'controls and labels', report.checks.reduce((sum, c) => sum + c.count, 0));
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  if (report.errors.length) console.error(report.errors);
  app.exit(report.errors.length ? 1 : 0);
});
