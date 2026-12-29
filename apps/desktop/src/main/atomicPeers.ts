import localRules from '../../../../crates/nekkod/src/local-assistant.txt?raw';
import type { AppSettings, Session } from '@nekko-agent/shared';
import { IpcChannels } from '@nekko-agent/shared';
import { ipcMain } from 'electron';
import type { EngineProcess } from './engine-process.js';
import { routingRequest, localPeer } from '../atomic/dispatch.js';
import { atomicChannel, type PeerJob } from '../atomic/bridge.js';
import { KILO, KILO_URL, kiloAgents, kiloSampling } from '../atomic/kilo.js';
import { cloudAdvice, isRule, reviewInstructions } from '../atomic/rsi.js';

export async function consult(service: EngineProcess, job: PeerJob, signal: AbortSignal, delta: (s: string) => void) {
  if (!['local','cloud','review','embed','route'].includes(job.kind) || !Number.isInteger(job.role) ||
      !kiloAgents[job.role] || typeof job.input !== 'string' || !job.input || job.input.length > 32000) {
    throw new Error('Invalid peer request');
  }
  const chat = await service.call<Session | null>(IpcChannels.sessionGet, job.sessionId, { pictures: 'refs' });
  const settings = await service.call<AppSettings>(IpcChannels.settingsGet);
  const cloud = job.kind === 'cloud';
  if (!chat || chat.incognito || chat.parentSessionId || chat.imported || chat.home?.deviceId ||
      (chat.privacy?.mode ?? settings.privacyMode ?? 'off') !== 'off' ||
      (cloud ? chat.offline : chat.cloudOnly) || (['review','embed'].includes(job.kind) && chat.memory === 'off')) {
    throw new Error('Режим приватности чата не разрешает этот запрос.');
  }
  if (job.kind === 'route') {
    signal.throwIfAborted();
    const request = routingRequest(job.input, job.candidates ?? []);
    const result = await service.call<{answers?: {lead?: {choice?: string; probabilities?: Record<string, number>}}}>('decide:run', request);
    signal.throwIfAborted();
    const answer = result?.answers?.lead;
    return JSON.stringify({ choice: answer?.choice, probabilities: answer?.probabilities });
  }
  if (job.kind === 'embed') {
    signal.throwIfAborted();
    const input: unknown = JSON.parse(job.input);
    if (!Array.isArray(input) || input.length > 32 || !input.every(s => typeof s === 'string')) throw new Error('Invalid E5 batch');
    // Direct daemon IPC. No HTTP port, provider fallback, output deltas or history.
    const result = await service.call<{data: {embedding: number[]}[]}>('decide:embed', {input});
    return JSON.stringify(result.data.map(row => row.embedding));
  }
  const peer = kiloAgents[job.role];
  const headers: Record<string,string> = { 'Content-Type':'application/json' };
  let url: string, model: string;
  if (cloud) {
    if (!settings.providers.some(p => p.enabled && p.id === KILO && p.baseUrl === KILO_URL)) throw new Error('Kilo Free отключён.');
    url = KILO_URL;
    model = peer.id;
  } else {
    const models = await service.call<Array<{id: string; path: string}>>(IpcChannels.engineModels);
    const local = localPeer(models, job.localModel ?? settings.defaultModelId);
    if (!local) throw new Error('Подключите Muse Glimmer в библиотеке моделей.');
    model = local.id;
    const server = await service.call<{running: boolean; settings: {port: number; apiKey?: string}}>(IpcChannels.engineStatus);
    if (!server.running) await service.call('engine:start');
    const port = server.settings?.port ?? 11500;
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid local port');
    url = 'http://127.0.0.1:' + port + '/v1';
    if (settings.engine?.apiKey) headers.Authorization = 'Bearer ' + settings.engine.apiKey;
  }
  const rules = (job.rules ?? []).filter(isRule).slice(0,3).map(rule => ({ kind: 'solution' as const, rule, key:'', text:'' }));
  const instruction = job.kind === 'review' ? reviewInstructions :
    [settings.promptProfiles?.coreInstructions?.trim() || localRules.trim(), peer.instruction, 'Ответьте кратко на языке вопроса без вызова инструментов.', cloud ? cloudAdvice(rules, job.input) : ''].join(' ');
  const res = await fetch(url + '/chat/completions', {
    method:'POST', headers, redirect:'error', signal,
    body: JSON.stringify({ model, messages:[{role:'system',content:instruction},{role:'user',content:job.input}],
      stream:true, max_tokens:job.kind === 'review' ? 768 : 1024,
      ...(cloud ? kiloSampling(model) : { temperature:1, top_p:0.95, top_k:64, reasoning_effort:'low' }) }),
  });
  if (!res.ok || !res.body) { await res.body?.cancel(); throw new Error('HTTP ' + res.status); }
  let pending = '', result = '';
  const decoder = new TextDecoder();
  for await (const bytes of res.body as unknown as AsyncIterable<Uint8Array>) {
    pending += decoder.decode(bytes, {stream:true});
    const lines = pending.split('\n');
    pending = lines.pop()!;
    for (const line of lines) {
      if (!line.startsWith('data:')) continue;
      const data = line.slice(5).trim();
      if (!data || data === '[DONE]') continue;
      const text = JSON.parse(data).choices?.[0]?.delta?.content;
      if (typeof text !== 'string' || !text) continue;
      result += text;
      if (result.length > 24000) throw new Error('Peer output too large');
      if (job.kind !== 'review') delta(text);
    }
  }
  result = result.replace(/<think>[\s\S]*?(?:<\/think>|$)/gi, '').trim();
  if (!result) throw new Error('Модель не вернула текст.');
  return result;
}

export function registerPeers(getService: () => EngineProcess | null, trusted: (e: Electron.IpcMainInvokeEvent | Electron.IpcMainEvent) => boolean) {
  const jobs = new Map<string, AbortController>();
  ipcMain.on(atomicChannel + ':cancel', (e, id) => {
    if (trusted(e)) jobs.get(e.sender.id + ':' + id)?.abort();
  });
  ipcMain.handle(atomicChannel, async (e, job: PeerJob) => {
    const service = getService();
    if (!trusted(e) || !service || e.senderFrame !== e.sender.mainFrame || !/^[a-z0-9-]{1,64}$/i.test(job.id)) throw new Error('Unavailable');
    const key = e.sender.id + ':' + job.id;
    if (jobs.has(key)) throw new Error('Already running');
    const controller = new AbortController();
    jobs.set(key, controller);
    const stop = () => controller.abort();
    e.sender.once('destroyed', stop);
    try {
      return await consult(service, job, AbortSignal.any([controller.signal, AbortSignal.timeout(180000)]),
        s => { if (!e.sender.isDestroyed()) e.sender.send(atomicChannel + ':delta:' + job.id, s); });
    } finally {
      jobs.delete(key);
      e.sender.off('destroyed', stop);
    }
  });
}
