// NEKKO_LAYOUT_SANDBOX=library-exit-sandbox.cjs node apps/desktop/scripts/layout-evidence-integration.cjs
// Hidden full App with a synthetic Cloud bridge and no network or personal files.
const { app, BrowserWindow, session } = require('electron');
const path = require('node:path');
const { outputDir, useProfile, isolate, sleep } = require('./evidence-runtime.cjs');
const out = outputDir();
useProfile(app, out);
app.whenReady().then(async () => {
  isolate(session, { devtools: true });
  const win = new BrowserWindow({ show: false, focusable: false, skipTaskbar: true, width: 1280, height: 800, useContentSize: true, webPreferences: { offscreen: true, sandbox: true, contextIsolation: true, backgroundThrottling: false } });
  const run = s => win.webContents.executeJavaScript(s);
  win.webContents.on('console-message', e => { if (e.level === 'error') console.error(e.message.slice(0, 150)); });
  await win.loadFile(path.join(out, 'index.html'));
  for (let i = 0; i < 80 && !await run('!!window.layoutFixture'); i++) await sleep(100);
  await sleep(500);
  await run(`(() => {
    document.querySelector('.zones-intro button[aria-label="Close"]')?.click();
    localStorage.setItem('nekko.libraryIntroSeen', '1');
    const { bridge, store, records, putCachedSession } = layoutFixture, now = Date.now();
    const folder = '/data/cloud/library/0123456789abcdef0123456789abcdef/';
    const remote = Array.from({length:1087},(_,i)=>({id:'file'+i,deviceId:'2',device:'Laptop',path:folder+i+'.html',originalPath:'/other/'+i+'.html',title:'Page '+i,kind:'design',chat:'Travel',modifiedAt:now-i,size:1024}));
    const status = {signedIn:true,sync:{enabled:true,phase:'idle'},library:{on:true,files:{},remote}};
    bridge.cloudStatus = async () => status;
    bridge.librarySync = async () => status;
    bridge.libraryThumbGet = async () => null;
    bridge.serveHtmlPreview = async id => ({id,url:'http://127.0.0.1:3000/'});
    bridge.releaseHtmlPreview = async () => {};
    window.jobs = 0;
    bridge.libraryThumbCapture = async () => { jobs++; await new Promise(r=>setTimeout(r,2000)); return null; };
    store.getState().setView('artifacts');
  })()`);
  for(let i=0;i<80 && !await run('jobs');i++) await sleep(100);
  await run("layoutFixture.store.getState().setView('command')");
  await sleep(500);
  const count = await run('jobs');
  const result = await run("(() => { const ed=document.querySelector('.composer [contenteditable], .composer textarea'); if(!ed) return 'missing composer'; ed.focus(); document.execCommand('insertText',false,'Library exit test'); return ed.value || ed.textContent; })()");
  await sleep(2100);
  const after = await run('jobs');
  console.log({count,after,result});
  if(count !== 1 || after !== 1 || !result.includes('Library exit test')) throw Error('Check Library exit');
  app.exit(0);
}).catch(e => { console.error(e); app.exit(1); });
