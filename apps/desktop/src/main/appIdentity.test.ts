import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'fs';
import { join } from 'path';
import { tmpdir } from 'os';
import { personalArt } from './personal.js';
import { describe, expect, it } from 'vitest';
import { windowsAppDetails, windowsAppId } from './appIdentity.js';

describe('the Windows taskbar identity', () => {
  it('is the ID the installer writes on its shortcuts', () => {
    const builder = readFileSync(new URL('../../electron-builder.yml', import.meta.url), 'utf8');
    expect(windowsAppId(true)).toBe(builder.match(/^appId: (\S+)/m)?.[1]);
  });

  it('keeps a dev run apart from the installed app', () => {
    expect(windowsAppId(false)).not.toBe(windowsAppId(true));
  });

  it('takes the icon from the executable and quotes a path with spaces', () => {
    const exe = 'C:\\Apps\\Nekko Agent.exe';
    expect(windowsAppDetails(true, exe)).toMatchObject({ appId: windowsAppId(true), appIconPath: exe, appIconIndex: 0, relaunchCommand: `"${exe}"` });
  });

  it('keeps the local artwork outside the install directory and rejects invalid overrides', () => {
    const root = mkdtempSync(join(tmpdir(), 'nekko-art-'));
    try {
      const path = join(root, 'FeraVolt AIO', 'personal-v1');
      mkdirSync(path, { recursive: true });
      const json = join(path, 'art.json');
      const icon = join(path, 'icon.ico');
      const art = { face: 'M0 0H1V1Z', mark: 'M1 1L2 2Z' };
      writeFileSync(json, JSON.stringify(art));
      expect(personalArt(root)).toBeUndefined();
      writeFileSync(icon, 'ico');
      writeFileSync(join(path, 'icon.png'), 'png');
      expect(personalArt(root)).toMatchObject({ art, icon });
      expect(windowsAppDetails(true, 'NekkoAgent.exe', icon)).toMatchObject({ appIconPath: icon, relaunchDisplayName: 'Nekko Agent' });
      expect(windowsAppDetails(true, 'NekkoAgent.exe').relaunchDisplayName).toBe('FeraVolt AIO');
      for (const face of ['<svg/>', 'M' + '1'.repeat(4096) + 'Z', null]) {
        writeFileSync(json, JSON.stringify({ ...art, face }));
        expect(personalArt(root)).toBeUndefined();
      }
    } finally { rmSync(root, { recursive: true, force: true }); }
  });

  it('is set before anything can open a window or a notification', () => {
    const main = readFileSync(new URL('./index.ts', import.meta.url), 'utf8');
    expect(main.indexOf('app.setAppUserModelId(')).toBeGreaterThan(0);
    expect(main.indexOf('app.setAppUserModelId(')).toBeLessThan(main.indexOf('app.whenReady('));
  });
});
