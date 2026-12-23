import { app } from 'electron';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { defaultUserDataDir } from '@nekko-agent/profile/user-data';
import { resolveLang } from '../renderer/locale.js';

function initial() {
  let choice: string | undefined;
  try {
    choice = JSON.parse(readFileSync(join(defaultUserDataDir(), 'settings.json'), 'utf8')).language;
  } catch { /* First launch. */ }
  if (!choice) return true;
  try { return resolveLang(choice, app.getPreferredSystemLanguages()) === 'ru'; }
  catch { return resolveLang(choice, ['ru']) === 'ru'; }
}
export const russian = initial();
