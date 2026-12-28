import { app, ipcMain } from 'electron';
import { spawn, execFile, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { existsSync, globSync } from 'node:fs';
import { mkdtemp, writeFile, readFile, rm, lstat } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import { promisify } from 'node:util';

import { whisperWorker } from './whisperWorker.js';
import { setupMediaRoutes } from './mediaRoutes.js';
import { mediaMode } from '../mediaRoutes.js';

const run = promisify(execFile);

export function registerLocalVoice(trusted: (event: Electron.IpcMainInvokeEvent) => boolean, dataDir: string) {
  if (process.platform !== 'win32') return;
  const bin = !app.isPackaged && process.env.NEKKOD_PATH ? dirname(process.env.NEKKOD_PATH) : join(process.resourcesPath, 'bin');
  const home = join(bin, 'diffusion');
  const cli = join(home, 'whisper-cli.exe');
  const model = 'C:/AI/MODELS/audio/stt/ggml-large-v3-turbo-q8_0.bin';
  const speech = 'C:/AI/MODELS/audio/tts/kokoro-ru-v2';
  const python = join(speech, 'runtime/python.exe');
  const script = join(home, 'speech.py');
  const allow = (event: Electron.IpcMainInvokeEvent) => {
    if (!trusted(event) || !event.senderFrame || event.senderFrame !== event.sender.mainFrame) throw new Error('untrusted');
  };
  const routes = setupMediaRoutes(dataDir, bin, allow);
  const voices = ['masha', 'sveta', 'dima'];
  const speechFiles = [
    'audio.json', 'gateway.py', 'english/config.json', 'english/voices/af_heart.bin', 'english/voices/am_michael.bin',
    ...voices.map(id => 'voices/' + id + '.bin'),
    ...['onnx', 'english/onnx', 'dima/onnx'].flatMap(dir => ['encoder_fp32.onnx', 'decoder_fp32.onnx'].map(file => dir + '/' + file)),
  ].map(file => join(speech, file));
  ipcMain.handle('studio:ready', (event, scope?: string) => {
    allow(event);
    const stt = existsSync(cli) && existsSync(model);
    const tts = existsSync(script) && existsSync(python) && speechFiles.every(p => existsSync(p));
    if (scope === 'voice') return { stt, tts };
    const wan = [join(bin, 'atomic/python/python.exe'), join(home, 'studio.py'), join(home, 'sd-cli.exe'),
      join(home, 'media/rife/rife-ncnn-vulkan.exe'), join(process.env.SystemRoot ?? 'C:/Windows', 'ffmpeg.exe')].every(p => existsSync(p))
      && ['video/wan22-ti2v-5b-turbo-*.gguf', 'text/umt5-xxl-encoder-*.gguf',
        'loras/DR34ML4Y_TI2V_5B*.safetensors', 'vae/wan22-vae-*.safetensors',
        'vae/lightvae-pro-*/start.onnx', 'vae/lightvae-pro-*/step.onnx',
        'detailers/interpolation/rife-v4.6-*/flownet.param'].every(p => globSync(p, { cwd: 'C:/AI/MODELS' }).length > 0);
    return { wan, stt, tts };
  });

  // Only sealed identifiers produced by the local worker, never arbitrary file paths.
  ipcMain.handle('studio:film', async (event, id: string) => {
    allow(event);
    if (typeof id !== 'string' || !/^[0-9a-f]{64}$/.test(id)) throw new Error('Invalid film id');
    const dir = join(dataDir, 'studio-films');
    const path = join(dir, id + '.mp4');
    const info = await lstat(path);
    if (!(await lstat(dir)).isDirectory() || !info.isFile() || info.size > 384 * 1024 * 1024) throw new Error('Invalid film');
    return readFile(path);
  });

  const recognizer = whisperWorker(bin);
  app.on('before-quit', recognizer.stop);
  let recognizing = false;
  ipcMain.handle('studio:hear', async (event, input: Uint8Array, release = false) => {
    allow(event);
    if (recognizing || !(input instanceof Uint8Array) || input.length < 46 || input.length > 4_000_044) throw new Error('Проверьте длину записи.');
    const data = Buffer.from(input);
    if (data.toString('ascii', 0, 4) !== 'RIFF' || data.toString('ascii', 8, 16) !== 'WAVEfmt ' ||
        data.readUInt32LE(16) !== 16 || data.readUInt16LE(20) !== 1 || data.readUInt16LE(22) !== 1 ||
        data.readUInt32LE(24) !== 16000 || data.readUInt16LE(34) !== 16 || data.toString('ascii', 36, 40) !== 'data' ||
        data.length % 2 || data.readUInt32LE(40) !== data.length - 44) throw new Error('Нужна запись WAV 16 кГц.');
    recognizing = true;
    let dir: string | undefined;
    try {
      const fast = await recognizer.hear(data.subarray(40), release === true).catch(() => undefined);
      if (fast !== undefined) return fast;
      // Older installations and machines without Vulkan still have the HIP/CPU CLI.
      dir = await mkdtemp(join(app.getPath('temp'), 'nekko-hear-'));
      const wav = join(dir, 'sample.wav');
      const output = join(dir, 'transcript');
      await writeFile(wav, data);
      const args = ['-m', model, '-l', 'auto', '-t', '8', '-nt', '-np', '-otxt', '-of', output, '-f', wav];
      const options = { cwd: home, windowsHide: true, timeout: 90000 };
      // On a 12 GiB card Whisper needs its own working space alongside an active chat.
      const probe = join(bin, 'atomic/launch.py');
      const probePython = join(bin, 'atomic/python/python.exe');
      const used = existsSync(probe) && existsSync(probePython)
        ? await run(probePython, ['-I', '-B', probe, '--used-vram'], { ...options, timeout: 2500 })
          .then(result => Number(result.stdout.trim())).catch(() => 0)
        : 0;
      const cpuOnly = used >= 9728;
      try {
        await run(cli, cpuOnly ? [...args, '-ng'] : args, options);
      } catch (error) {
        if (cpuOnly) throw error;
        // The graphics card may be occupied by a long video or a pinned model.
        await run(cli, [...args, '-ng'], options);
      }
      return (await readFile(output + '.txt', 'utf8')).trim();
    } catch {
      throw new Error('Whisper не смог распознать речь.');
    } finally {
      recognizing = false;
      if (dir) await rm(dir, { recursive: true, force: true });
    }
  });

  let worker: ChildProcessWithoutNullStreams | undefined;
  let idle: ReturnType<typeof setTimeout> | undefined;
  let pending: { resolve: (data: string) => void; reject: (error: Error) => void } | undefined;
  const stop = () => {
    clearTimeout(idle);
    worker?.kill();
    worker = undefined;
    pending?.reject(new Error('Kokoro не смог прочитать сообщение.'));
    pending = undefined;
  };
  app.on('before-quit', stop);
  function start() {
    const proc = spawn(python, ['-I', '-B', '-X', 'utf8', '-u', script], { cwd: speech, windowsHide: true });
    proc.stderr.resume();
    const closed = () => { if (worker === proc) stop(); };
    proc.once('error', closed);
    proc.stdin.on('error', closed);
    proc.once('exit', closed);
    createInterface({ input: proc.stdout }).on('line', line => {
      if (proc !== worker || !pending || !line.startsWith('{')) return;
      try {
        const { wav } = JSON.parse(line);
        if (typeof wav !== 'string' || wav.length > 24_000_000 || !wav.startsWith('UklGR')) return stop();
        pending.resolve('data:audio/wav;base64,' + wav);
        pending = undefined;
        clearTimeout(idle);
        idle = setTimeout(stop, 900_000);
      } catch { stop(); }
    });
    return proc;
  }
  function warmSpeech() {
    if (worker || mediaMode(routes(), 'tts') === 'online' || !existsSync(script) ||
        !existsSync(python) || !speechFiles.every(p => existsSync(p))) return;
    const proc = worker = start();
    idle = setTimeout(stop, 900_000);
    // Keep the first voice responsive. Other acoustic models load between jobs.
    function prepare(voice: string, language: string) {
      if (worker !== proc || mediaMode(routes(), 'tts') === 'online') return;
      if (pending) {
        setTimeout(() => prepare(voice, language), 2000).unref();
        return;
      }
      proc.stdin.write(JSON.stringify({ warm: true, voice, language }) + '\n');
    }
    prepare('masha', 'ru');
    setTimeout(() => prepare('masha', 'en'), 9000).unref();
    setTimeout(() => prepare('dima', 'ru'), 15000).unref();
  }
  const preload = setTimeout(warmSpeech, 1500);
  app.on('before-quit', () => clearTimeout(preload));
  ipcMain.handle('studio:warm', (event, scope?: string) => {
    allow(event);
    if (scope !== 'stt') warmSpeech();
    if (scope === 'stt' && mediaMode(routes(), 'stt') !== 'online' && existsSync(model)) recognizer.warm();
  });
  ipcMain.handle('studio:say', (event, text: string, voice: string = 'masha') => {
    allow(event);
    if (!voices.includes(voice) || typeof text !== 'string' || !text.trim() || text.length > 2000) throw new Error('Некорректная реплика.');
    if (pending) stop();
    worker ??= start();
    clearTimeout(idle);
    idle = setTimeout(stop, 90_000);
    return new Promise<string>((resolve, reject) => {
      pending = { resolve, reject };
      worker!.stdin.write(JSON.stringify({ text, voice }) + '\n');
    });
  });
}
