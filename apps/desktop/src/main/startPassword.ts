import { randomBytes, scrypt, timingSafeEqual } from 'node:crypto';
import { readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// A desktop launch gate. The verifier is independent of the installation,
// cloud settings and credentials used by clients of the model server.
export function startPassword(dir: string) {
  const file = join(dir, 'launch-password-v1.json');
  let busy = false;
  let failures = 0;
  let nextTry = 0;

  function read(): { salt: string; hash: string } | null {
    try {
      const state = JSON.parse(readFileSync(file, 'utf8'));
      if (typeof state?.salt !== 'string' || !/^[a-f0-9]{32}$/.test(state.salt) ||
          typeof state.hash !== 'string' || !/^[a-f0-9]{64}$/.test(state.hash)) throw new Error('Ошибка файла пароля');
      return state;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === 'ENOENT') return null;
      throw error;
    }
  }

  function derive(input: string, salt: string): Promise<Buffer> {
    return new Promise((resolve, reject) => {
      scrypt(input, Buffer.from(salt, 'hex'), 32, { N: 131072, r: 8, p: 1, maxmem: 192 * 1024 * 1024 },
        (error, result) => error ? reject(error) : resolve(result));
    });
  }

  async function check(current: string, replacement?: string | null) {
    if (busy || Date.now() < nextTry) throw new Error('Подождите несколько секунд и повторите попытку.');
    if (typeof current !== 'string' || current.length > 512) throw new Error('Проверьте пароль.');
    busy = true;
    try {
      const saved = read();
      if (saved && !timingSafeEqual(await derive(current, saved.salt), Buffer.from(saved.hash, 'hex'))) {
        failures++;
        nextTry = Date.now() + Math.min(30000, 500 * 2 ** Math.min(6, failures - 1));
        throw new Error('Неверный пароль.');
      }
      if (!saved && replacement === undefined) throw new Error('Пароль изменён. Запустите приложение заново.');
      failures = nextTry = 0;
      if (replacement === null) {
        rmSync(file, { force: true });
      } else if (replacement !== undefined) {
        if (typeof replacement !== 'string' || replacement.trim().length < 10 || replacement.length > 512) {
          throw new Error('Используйте от 10 до 512 символов.');
        }
        const salt = randomBytes(16).toString('hex');
        const hash = (await derive(replacement, salt)).toString('hex');
        const tmp = file + '.' + randomBytes(8).toString('hex');
        try {
          writeFileSync(tmp, JSON.stringify({ salt, hash }), { mode: 0o600, flag: 'wx' });
          renameSync(tmp, file);
        } finally { rmSync(tmp, { force: true }); }
      }
    } finally { busy = false; }
  }
  return { enabled: () => !!read(), check };
}
