import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { createInterface } from 'node:readline';

// One private pipe. A frame contains the little-endian data length and PCM from
// a validated 16 kHz WAV. The worker never receives paths from the renderer.
export function whisperWorker(bin: string) {
  const python = join(bin, 'atomic/python/python.exe');
  const home = join(bin, 'diffusion');
  const script = join(home, 'listen.py');
  let child: ChildProcessWithoutNullStreams | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pending: { resolve: (text: string) => void; reject: (err: Error) => void; release: boolean } | undefined;
  let gpu = false;
  let ready = false;
  function stop() {
    clearTimeout(timer);
    child?.kill();
    child = undefined;
    ready = false;
    pending?.reject(new Error('Whisper недоступен.'));
    pending = undefined;
  }
  function expire(ms: number) {
    clearTimeout(timer);
    timer = setTimeout(stop, ms);
  }
  function warm() {
    if (child) {
      if (!pending) expire(150_000);
      return true;
    }
    if (![python, script, join(home, 'whisper-vulkan/whisper.dll')].every(p => existsSync(p))) return false;
    const proc = child = spawn(python, ['-I', '-B', '-X', 'utf8', '-u', script], { cwd: home, windowsHide: true });
    expire(150_000);
    const closed = () => { if (child === proc) stop(); };
    proc.once('error', closed);
    proc.once('exit', closed);
    proc.stdin.on('error', closed);
    proc.stderr.resume();
    createInterface({ input: proc.stdout }).on('line', line => {
      if (child !== proc || !line.startsWith('{')) return;
      try {
        const msg = JSON.parse(line);
        if (!ready && msg.ready === true) {
          ready = true;
          gpu = msg.gpu;
          return;
        }
        if (!ready || !pending || typeof msg.text !== 'string') return stop();
        const job = pending;
        pending = undefined;
        job.resolve(msg.text.trim());
        if (gpu && job.release) stop();
        else expire(gpu ? 15_000 : 300_000);
      } catch { stop(); }
    });
    return true;
  }
  async function hear(frame: Buffer, release: boolean) {
    if (pending) throw Error('Whisper занят.');
    if (!warm()) return;
    expire(90_000);
    return new Promise<string>((resolve, reject) => {
      pending = { resolve, reject, release };
      child!.stdin.write(frame);
    });
  }
  return { warm, hear, stop };
}
