// Run with NEKKO_SWARM_TEST_DAEMON set to an absolute staged nekkod.exe.
// Only the explicit NEKKO_SWARM_TEST_MUSE=1 run allocates the GPU.
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { expect, it, vi } from 'vitest';
import type { EngineProcess } from './engine-process.js';
import type { PeerBridge } from '../atomic/bridge.js';
import { swarm } from '../atomic/swarm.js';
import { routingRequest } from '../atomic/dispatch.js';
import { consult } from './atomicPeers.js';

vi.mock('electron', () => ({ ipcMain: {} }));
const daemon = process.env.NEKKO_SWARM_TEST_DAEMON;

it.runIf(!!daemon)('uses Laya on CPU and dispatches only to the selected team', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'nekko-routing-'));
  const token = randomBytes(32).toString('hex');
  const apiKey = randomBytes(32).toString('hex');
  const {createServer} = await import('node:net');
  const server = createServer();
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw Error('port');
  const port = address.port;
  await new Promise<void>(resolve => server.close(() => resolve()));
  await writeFile(join(dir, 'settings.json'), JSON.stringify({engine:{port,autoStart:true,apiKey,jitLoad:true}}));
  const proc = spawn(daemon!, ['--config-stdin'], { windowsHide:true, cwd:dir, stdio:'pipe',
    env:{...process.env,USERPROFILE:dir,HOME:dir,NEKKO_DATA_DIR:dir,NEKKO_FILE_VAULT:'1',LOCALAPPDATA:join(dir,'AppData')} });
  const exit = new Promise<void>(resolve => proc.once('exit', () => resolve()));
  proc.stderr.resume();
  const lines = createInterface({input:proc.stdout});
  try {
    const ready = new Promise<number>((resolve, reject) => {
      proc.once('exit', () => reject(Error('daemon exited')));
      lines.on('line', line => {
        if (line.startsWith('NEKKOD_READY ')) resolve(JSON.parse(line.slice(13)).port);
      });
    });
    proc.stdin.write(JSON.stringify({token, dataDir:dir,edition:'desktop',autoStartEngine:true})+'\n');
    const endpoint = await ready;
    async function call(ch: string, ...args: unknown[]) {
      const res = await fetch('http://127.0.0.1:'+endpoint+'/api/'+ch, {method:'POST',
        headers:{'Content-Type':'application/json', Authorization:'Bearer '+token},body:JSON.stringify({args})});
      if (!res.ok) throw Error(ch+' '+res.status);
      return res.json();
    }
    const settings = await call('settings:get');
    const models = await call('engine:models');
    console.log('selected', settings.defaultModelId, 'Swift', models.some((m:{id:string})=>m.id.includes('/Swift-Qwen4-')));
    await vi.waitFor(async () => expect((await call('decide:status')).loaded).toBe(true), {timeout:45000,interval:300});
    const examples = [
      'Разработай архитектуру системы микросервисов и сравни варианты разбиения.',
      'Design a test suite with edge cases and reproduce the crash.',
      'Напиши код на Python для сортировки списка.',
      'Review this code for bugs and security risks.',
      'Оптимизируй функцию чтения JSON на Rust.',
      'Проверь этот код на ошибки и риски.',
      'Придумай тесты для пустой строки и пустого файла.',
      'Write a function to save JSON in Python.',
      'Сравни источники и найди подтверждение в документации.',
      'Переведи на русский слово winter.',
      'Посчитай среднее для чисел 3, 5 и 7.',
      'Design the architecture of a new database server.',
    ];
    const choices = [];
    for (const q of examples) {
      const a = await call('decide:run', routingRequest(q, [0,1,2,3,4]));
      choices.push(a.answers.lead.choice);
    }
    console.log('Laya RU/EN', choices);
    expect(new Set(choices).size).toBeGreaterThan(1);
    const wanted = ['writing','testing','writing','review','writing','review',
      'testing','writing','research','writing','analysis','writing'];
    const score = choices.filter((c,i) => c === wanted[i]).length;
    console.log('routing score', score, '/', wanted.length);
    expect(score).toBeGreaterThanOrEqual(9);
    const session = await call('session:create');
    const roles: number[] = [];
    const controller = new AbortController();
    const gpu = process.env.NEKKO_SWARM_TEST_MUSE === '1';
    const kilo = process.env.NEKKO_SWARM_TEST_KILO === '1';
    const bridge: PeerBridge = {cancel: () => {}, run: async (job,delta) => {
      if (job.kind === 'local' || job.kind === 'cloud') roles.push(job.role);
      if (!kilo && job.kind === 'cloud') throw Error('unexpected network request');
      if (job.kind === 'route' || gpu || kilo) return consult({call} as EngineProcess, job, controller.signal, delta);
      return 'test';
    }};
    const routed = vi.fn();
    const replies = await swarm(bridge,session.id,kilo,[0,1,2,3,4],
      'Вычисли 17 + 25. Верни только число без объяснений.',[],controller.signal,()=>{},undefined,
      {auto:true,localModel:settings.defaultModelId,onRoute:routed});
    console.log('Assigned', roles, 'answers',replies.map(r=>r.answer.slice(0,60)));
    expect(routed).toHaveBeenCalledWith(true);
    expect(new Set(roles).size).toBe(3);
    expect(replies).toHaveLength(3);
    if (kilo) expect(replies.every(r => r.answer.includes('42'))).toBe(true);
    if (gpu) {
      expect(settings.defaultModelId).toContain('Muse-Glimmer');
      expect(replies.every(r => r.answer.includes('42'))).toBe(true);
    }
  } finally {
    proc.stdin.end();
    const timer = setTimeout(() => proc.kill(), 15000);
    await exit;
    clearTimeout(timer);
    await rm(dir, {recursive:true,force:true,maxRetries:3});
  }
}, 300000);
