import { app, BrowserWindow } from 'electron';
import type { startPassword } from './startPassword.js';

// The only window before unlock. No application preload, links or network.
const page = `<!doctype html><html lang="ru"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<style>:root{color-scheme:light dark;font:15px system-ui}body{margin:24px}input,button{font:inherit;padding:8px 12px;border-radius:8px;border:1px solid GrayText}input{box-sizing:border-box;width:100%;margin:10px 0}button{cursor:pointer}p{min-height:2.6em;margin:0 0 6px;font-size:13px}</style>
<label for="pass">Пароль для запуска</label>
<input type="password" id="pass" maxlength="512" autocomplete="off" autofocus>
<p role="alert"></p><button type="button">Открыть</button></html>`;

export async function unlock(password: ReturnType<typeof startPassword>, icon?: string) {
  if (!password.enabled()) return true;
  const win = new BrowserWindow({
    width: 420, height: 242, useContentSize: true, show: false, title: app.getName(), icon,
    autoHideMenuBar: true, resizable: false,
    webPreferences: { sandbox: true, nodeIntegration: false, contextIsolation: true, devTools: false, partition: 'unlock' },
  });
  const closed = new Promise<null>(resolve => win.once('closed', () => resolve(null)));
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  win.webContents.on('will-navigate', e => e.preventDefault());
  try {
    await win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(page));
    if (win.isDestroyed()) return false;
    win.show();
    let message = '';
    for (;;) {
      const entry: unknown = await Promise.race([closed, win.webContents.executeJavaScript(`new Promise(resolve => {
        const input = document.querySelector('input'), button = document.querySelector('button');
        document.querySelector('p').textContent = ${JSON.stringify(message)};
        input.disabled = button.disabled = false;
        input.focus();
        button.onclick = () => {
          const value = input.value;
          input.value = '';
          input.disabled = button.disabled = true;
          resolve(value);
        };
        input.onkeydown = e => { if (e.key === 'Enter') button.click(); };
      })`).catch(() => null)]);
      if (typeof entry !== 'string' || win.isDestroyed()) return false;
      try { await password.check(entry); return !win.isDestroyed(); }
      catch { message = 'Не удалось войти. Проверьте пароль и повторите попытку через несколько секунд.'; }
      if (win.isDestroyed()) return false;
    }
  } finally { if (!win.isDestroyed()) win.destroy(); }
}
