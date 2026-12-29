import { ipcMain } from 'electron';
import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { readFileSync } from 'node:fs';
import { rename, writeFile } from 'node:fs/promises';
import { mediaMode, mediaSettings } from '../mediaRoutes.js';

export function setupMediaRoutes(dataDir: string, bin: string, allow: (event: Electron.IpcMainInvokeEvent) => void, onChange?: () => void) {
  const file = join(dataDir, 'media-routing.json');
  function current() {
    try { return mediaSettings(JSON.parse(readFileSync(file, 'utf8'))); }
    catch { return mediaSettings(); }
  }
  ipcMain.handle('studio:routes', async (e, value?: unknown) => {
    allow(e);
    if (value !== undefined) {
      const settings = mediaSettings(value);
      await writeFile(file + '.tmp', JSON.stringify(settings), { flag: 'w', mode: 0o600 });
      await rename(file + '.tmp', file);
      onChange?.();
    }
    return current();
  });
  ipcMain.handle('studio:online-voice', async (e, kind: 'stt' | 'tts', input: Uint8Array | string, voice?: string) => {
    allow(e);
    if ((kind !== 'tts' && kind !== 'stt') || mediaMode(current(), kind) === 'local') throw Error('Онлайн-обработка отключена.');
    const valid = kind === 'stt' ? input instanceof Uint8Array && input.byteLength <= 4000044
      : typeof input === 'string' && input.length <= 2000 && !!voice && ['sveta','masha','dima'].includes(voice);
    if (!valid) throw Error('Проверьте длину реплики.');
    const payload = typeof input === 'string' ? {kind, text: input, voice} : {kind, wav: Buffer.from(input).toString('base64')};
    return new Promise<string>((resolve, reject) => {
      const proc = spawn(join(bin, 'atomic/python/python.exe'), ['-I', '-B', '-X', 'utf8', join(bin, 'online_media.py')],
        { windowsHide: true, timeout: 120000, stdio: ['pipe', 'pipe', 'ignore'] });
      let output = '';
      const fail = () => reject(Error('Голосовой сервис недоступен.'));
      proc.once('error', fail);
      proc.stdin.on('error', fail);
      proc.stdout.setEncoding('utf8').on('data', part => {
        output += part;
        if (output.length > 26000000) proc.kill();
      });
      proc.once('close', () => {
        try {
          const { error, data, text } = JSON.parse(output);
          if (error) return reject(Error(error));
          if (kind === 'stt' && typeof text === 'string') return resolve(text);
          if (kind === 'tts' && typeof data === 'string' && data.startsWith('data:audio/wav;base64,UklGR')) return resolve(data);
          fail();
        } catch { fail(); }
      });
      proc.stdin.end(JSON.stringify(payload));
    });
  });
  return current;
}
