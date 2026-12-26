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
  const win = new BrowserWindow({ width: 1280, height: 900, useContentSize: true, show: false, focusable: false, skipTaskbar: true, webPreferences: { sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  win.on('focus', () => report.errors.push('took focus'));
  win.webContents.on('console-message', (e) => { if (e.level === 'error') report.errors.push(e.message.slice(0, 500)); });
  const run = (s) => win.webContents.executeJavaScript(s, true);
  // A hidden window can hand back its last paint: invalidate first so each shot is fresh.
  const shot = async (name) => { win.webContents.invalidate(); await sleep(600); const f = path.join(out, `${name}.png`); fs.writeFileSync(f, (await win.capturePage(undefined, { stayHidden: true })).toPNG()); report.captures.push(f); };
  try {
    await win.loadFile(path.join(out, 'index.html'));
    for (let i = 0; i < 100 && !(await run('!!window.layoutFixture')); i++) await sleep(100);
    await run(`(() => {
      const f = layoutFixture;
      Object.assign(f.bridge, {
        cloudStatus: async () => (${js(signedOut)}), cloudRefresh: async () => (${js(signedOut)}),
        onCloudStatus: () => () => {}, connectionsStatus: async () => ({ connections: [] }),
        voicePacks: async () => ({ packs: [], ffmpeg: { source: 'system', path: 'C:/WINDOWS/ffmpeg.exe' } }),
        voiceStatus: async () => ({ installed: false }), listInstalledSkills: async () => [],
        listExternalSkills: async () => [], engineModels: async () => [],
      });
      window.nekkoStudio = { ready: async () => ({ stt: true, tts: true, wan: true }) };
      window.launchPassword = { enabled: async () => false };
      f.store.setState({ settings: { ...f.settings, language: 'ru' }, view: 'chat' });
    })()`);
    await sleep(300);
    await run("layoutFixture.store.setState({ view: 'settings' })");
    await sleep(1500);
    const pages = await run("[...document.querySelectorAll('.settings-nav-item')].map(e => e.innerText)");
    if (!pages.includes('Безопасность')) throw Error('Russian settings missing');
    for (let n = 0; n < pages.length; n++) {
      await run(`document.querySelectorAll('.settings-nav-item')[${n}].click()`);
      await sleep(400);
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
            words: section.innerText,
          };
        })()`);
        report.checks.push(check);
        if (!check.open || check.clipped.length) report.errors.push({ id, clipped: check.clipped });
        if (['instructions', 'security', 'voice', 'agents-page'].includes(id)) await shot('ru-' + id);
        if (id === 'voice') {
          await run("document.querySelector('[data-local-speech]').scrollIntoView({block:'center'})");
          await shot('voice-select');
        }
      }
    }
    if (win.isVisible()) throw Error('fixture became visible');
    if (report.checks.length < 45) throw Error('Missing settings panels');
    console.log('Panels', report.checks.length, 'controls and labels', report.checks.reduce((sum, c) => sum + c.count, 0));
  } catch (e) { report.errors.push(String(e.stack || e)); }
  fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
  if (report.errors.length) console.error(report.errors);
  app.exit(report.errors.length ? 1 : 0);
});
