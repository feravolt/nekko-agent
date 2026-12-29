import { EventEmitter } from 'node:events';
import { PassThrough } from 'node:stream';
import { afterEach, expect, it, vi } from 'vitest';
import { tinyAsrWorker } from './tinyAsrWorker.js';

const { spawn, files } = vi.hoisted(() => ({ spawn: vi.fn(), files: vi.fn(() => true) }));
vi.mock('node:child_process', () => ({ spawn }));
vi.mock('node:fs', () => ({ existsSync: files }));

function child() {
  const proc = Object.assign(new EventEmitter(), {
    stdout: new PassThrough(), stderr: new PassThrough(), stdin: new PassThrough(), kill: vi.fn(),
  });
  spawn.mockReturnValueOnce(proc);
  return proc;
}
afterEach(() => { vi.clearAllMocks(); vi.useRealTimers(); });

it('reuses the private stream for dictation and keeps CPU weights across chat turns', async () => {
  const worker = tinyAsrWorker('bin');
  const proc = child();
  worker.warm();
  expect(proc.stdin.readableLength).toBe(0);
  const frame = Buffer.from([2, 0, 0, 0, 1, 0]);
  const heard = worker.hear(frame);
  expect(proc.stdin.read()).toEqual(frame);
  proc.stdout.write('{"ready":true,"gpu":false}\n{"text":" Привет "}\n');
  await expect(heard).resolves.toBe('Привет');
  expect(proc.kill).not.toHaveBeenCalled();
  const turn = worker.hear(frame);
  proc.stdout.write('{"text":"Good morning"}\n');
  await turn;
  expect(spawn).toHaveBeenCalledOnce();
  expect(proc.kill).not.toHaveBeenCalled();
  worker.stop();
  expect(proc.kill).toHaveBeenCalledOnce();
});

it('retains CPU weights, times out a stuck reply and ignores the old process', async () => {
  vi.useFakeTimers();
  const worker = tinyAsrWorker('bin');
  const first = child();
  const ready = worker.hear(Buffer.alloc(6));
  first.stdout.write('{"ready":true,"gpu":false}\n{"text":"OK"}\n');
  await ready;
  expect(first.kill).not.toHaveBeenCalled();
  const stuck = worker.hear(Buffer.alloc(6));
  vi.advanceTimersByTime(90000);
  await expect(stuck).rejects.toThrow();
  const next = child();
  const pending = worker.hear(Buffer.alloc(6));
  first.emit('exit', 0);
  next.stdout.write('{"ready":true,"gpu":false}\n{"text":"New"}\n');
  await expect(pending).resolves.toBe('New');
  vi.advanceTimersByTime(300000);
  expect(next.kill).not.toHaveBeenCalled();
  worker.stop();
});

it('rejects a missing pack or broken startup without launching a second recognizer', async () => {
  const worker = tinyAsrWorker('bin');
  files.mockReturnValueOnce(false);
  await expect(worker.hear(Buffer.alloc(6))).rejects.toThrow(/TinyASR/);
  expect(spawn).not.toHaveBeenCalled();
  const first = child();
  const result = worker.hear(Buffer.alloc(6));
  first.emit('error', Error('unavailable'));
  await expect(result).rejects.toThrow();
});
