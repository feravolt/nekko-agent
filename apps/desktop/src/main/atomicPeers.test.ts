import { afterEach, expect, it, vi } from 'vitest';
import { IpcChannels } from '@nekko-agent/shared';
import { KILO, KILO_URL, kiloAgents } from '../atomic/kilo.js';
import type { EngineProcess } from './engine-process.js';
import { consult } from './atomicPeers.js';
import { peerText } from './peerText.js';

vi.mock('electron', () => ({ ipcMain: {} }));
afterEach(() => vi.unstubAllGlobals());

const job = { kind: 'cloud', id: 'test', sessionId: 'chat', role: 1, input: 'Дважды два?' } as const;
const service = (offline = () => false) => ({
  call: async (channel: string) => channel === IpcChannels.sessionGet ? { offline: offline() } :
    { providers: [{ enabled: true, id: KILO, baseUrl: KILO_URL }] },
}) as EngineProcess;
const chunk = (content: string) => 'data: ' + JSON.stringify({choices: [{delta: {content}}]});
const empty = () => new Response('data: {"choices":[{"delta":{"reasoning":"private"},"finish_reason":"length"}]}\n\ndata: [DONE]');

it('retries an empty Beam stream once within the same job, preserving sampling', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(empty()).mockResolvedValueOnce(new Response(chunk('Четыре')));
  vi.stubGlobal('fetch', fetch);
  const emit = vi.fn();
  const {signal} = new AbortController();
  expect(await consult(service(), job, signal, emit)).toBe('Четыре');
  expect(emit.mock.calls).toEqual([['Четыре']]);
  expect(fetch).toHaveBeenCalledTimes(2);
  for (const [i, [url, options]] of fetch.mock.calls.entries()) {
    expect(url).toBe(KILO_URL + '/chat/completions');
    expect(options.signal).toBe(signal);
    expect(JSON.parse(options.body)).toMatchObject({
      model: kiloAgents[1].id, temperature: 0.7, max_tokens: i ? 4096 : 2048, reasoning: {effort:'low'},
    });
  }
});

it('stops after two empty results and never retries a provider rejection', async () => {
  const fetch = vi.fn(async () => empty());
  vi.stubGlobal('fetch', fetch);
  const send = () => consult(service(), job, new AbortController().signal, vi.fn());
  await expect(send()).rejects.toThrow('Модель не вернула текст.');
  expect(fetch).toHaveBeenCalledTimes(2);
  fetch.mockResolvedValueOnce(new Response(null, {status:429}));
  await expect(send()).rejects.toThrow('HTTP 429');
  fetch.mockResolvedValueOnce(new Response('data: {"error":{"message":"private"}}'));
  await expect(send()).rejects.toThrow('Сервис прервал ответ модели.');
  expect(fetch).toHaveBeenCalledTimes(4);
});

it.each(['abort','offline'])('checks %s again before sending a retry', async mode => {
  const ctrl = new AbortController();
  let offline = false;
  const fetch = vi.fn(async () => {
    if (mode === 'abort') ctrl.abort();
    else offline = true;
    return empty();
  });
  vi.stubGlobal('fetch', fetch);
  await expect(consult(service(() => offline), job, ctrl.signal, vi.fn())).rejects.toThrow();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('never streams private blocks and accepts a final SSE event without a newline', async () => {
  const emit = vi.fn();
  const stream = ['<thi','nk>hidden','</thin','k>Да',' < 3','<think>secret'].map(chunk).join('\r\n\r\n');
  const bytes = new TextEncoder().encode(stream);
  const response = new Response(new ReadableStream({ start(c) {
    for (const b of bytes) c.enqueue(Uint8Array.of(b));
    c.close();
  } }));
  expect(await peerText(response,emit)).toBe('Да < 3');
  expect(emit.mock.calls.flat().join('')).toBe('Да < 3');
});

it('reads text parts in a non-streamed reply without using reasoning as the answer', async () => {
  const response = Response.json({choices:[{message:{content:[
    {type:'reasoning',text:'hidden'}, {type:'text',text:'Ответ'},
  ]}}]});
  expect(await peerText(response)).toBe('Ответ');
});
