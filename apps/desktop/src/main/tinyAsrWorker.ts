import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

// One request at a time on a private pipe. No renderer paths or microphone access.
export function tinyAsrWorker(bin: string) {
  const exe = join(bin, 'nekko-tinyasr.exe');
  const home = 'C:/AI/MODELS/audio/stt/tinyasr';
  const files = [exe, ...['en-ru-uk.tzf', 'tinylid.bin', 'silero_vad.onnx'].map(name => join(home, name))];
  const available = () => files.every(file => existsSync(file));
  let child: ChildProcessWithoutNullStreams | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pending: { resolve: (text: string) => void; reject: (err: Error) => void } | undefined;
  let ready = false;

  function stop() {
    clearTimeout(timer);
    child?.kill();
    child = undefined;
    ready = false;
    pending?.reject(new Error('TinyASR не смог распознать речь.'));
    pending = undefined;
  }
  function warm() {
    if (child) return true;
    if (!available()) return false;
    const proc = child = spawn(exe, [], { cwd: home, windowsHide: true });
    const closed = () => { if (child === proc) stop(); };
    timer = setTimeout(closed, 30_000);
    proc.once('error', closed);
    proc.once('exit', closed);
    proc.stdin.on('error', closed);
    proc.stderr.resume();
    createInterface({ input: proc.stdout }).on('line', line => {
      if (child !== proc) return;
      try {
        const msg = JSON.parse(line);
        if (!ready && msg.ready === true) {
          ready = true;
          if (!pending) clearTimeout(timer);
          return;
        }
        if (!ready || !pending || typeof msg.text !== 'string') return stop();
        clearTimeout(timer);
        pending.resolve(msg.text.trim());
        pending = undefined;
      } catch { stop(); }
    });
    return true;
  }
  async function hear(frame: Buffer) {
    if (pending) throw Error('TinyASR занят.');
    if (!warm()) throw Error('Установите TinyASR для локальной диктовки.');
    clearTimeout(timer);
    timer = setTimeout(stop, 90_000);
    return new Promise<string>((resolve, reject) => {
      pending = { resolve, reject };
      child!.stdin.write(frame);
    });
  }
  return { available, warm, hear, stop };
}
