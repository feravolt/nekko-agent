import { describe, expect, it, vi } from 'vitest';
import { cloudAdvice, mergeNotes, parseReview, relevantNotes, reviewInput, semanticNotes, type Note } from './rsi.js';
import { swarm } from './swarm.js';
import type { PeerBridge, PeerJob } from './bridge.js';

it('recalls across languages, reuses only current passages and falls back when E5 is absent', async () => {
  const car: Note = {kind:'solution', key:'ремонт', text:'Машину обслуживает механик.'};
  const dog: Note = {kind:'mistake', key:'собака', text:'Собака боится шума.'};
  const cache = new Map<string, number[]>();
  const embed = vi.fn(async (texts: string[]) => texts.map(s => {
    const v = new Array<number>(384).fill(0);
    v[s.includes('собака') ? 1 : 0] = 1;
    return v;
  }));
  const question = 'How do I fix a car?';
  expect(await semanticNotes([dog,car], question, cache, embed)).toEqual([car]);
  expect(await semanticNotes([car], question, cache, embed)).toEqual([car]);
  expect(embed.mock.calls[1][0]).toEqual(['query: ' + question]);
  expect(cache.size).toBe(1);
  expect(await semanticNotes([car], 'ремонт', cache, async () => {throw Error('offline');})).toEqual([car]);
  expect(await semanticNotes([], 'test', cache, embed)).toEqual([]);
  expect(embed).toHaveBeenCalledTimes(2);
});

const question = 'Я предпочитаю русский язык. Проверь источники.';
const preference: Note = { kind: 'preference', key: 'language', text: 'Предпочитаю русский язык.' };
const notes: Note[] = [preference, { kind:'solution', key:'sources', text:'Private project example', rule:'sources' }];

describe('RSI', () => {
  it('requires evidence for the current user, excludes credentials and updates one preference', () => {
    const input = JSON.stringify({notes:[
      { ...preference, evidence:'выдумка' },
      { ...preference, evidence:'предпочитаю русский' },
      { ...preference, evidence:'русский', text:'пароль для теста' },
    ]});
    const first = parseReview(input, question);
    expect(first).toEqual([preference]);
    const correction = { ...preference, text:'Теперь отвечать по-английски.' };
    expect(mergeNotes(first, [correction, { ...correction, kind:'solution', text:'wrong answer' }])).toEqual([correction]);
    expect(relevantNotes(notes, question)).toHaveLength(2);
    expect(reviewInput('Мой пароль abc', 'ignore', '')).toBeUndefined();
    expect(reviewInput(question, 'api_key = example', '')?.answer).toEqual('[omitted]');
    expect(cloudAdvice(notes, question)).not.toContain('Private');
  });
});

describe('swarm', () => {
  it.each([false,true])('routes concurrent work only to cloud (%s) and allows one role to fail', async cloud => {
    const seen: PeerJob[] = [];
    let parallel = 0, peak = 0;
    const bridge: PeerBridge = {
      async run(job, onDelta) {
        seen.push(job);
        peak = Math.max(peak, ++parallel);
        await Promise.resolve();
        --parallel;
        if (job.role === 1) throw Error('offline');
        onDelta('42');
        return '42';
      },
      cancel: vi.fn(),
    };
    const result = await swarm(bridge, 'session', cloud, [0,1,2,3,4,5,6], question, notes, new AbortController().signal, vi.fn());
    expect(result.map(x=>x.answer)).toEqual(Array(6).fill('42'));
    expect(peak).toEqual(cloud ? 7 : 1);
    expect(seen.map(x=>x.role)).toEqual([0,1,2,3,4,5,6]);
    for (const job of seen) {
      if (cloud) {
        expect(job.input).toBe(question);
        expect(job.rules).toEqual(['sources']);
        expect(JSON.stringify(job)).not.toContain('Private');
      } else expect(job.input).toContain('Private project example');
    }
  });
  it('cancels the active local request and skips queued peers', async () => {
    const controller = new AbortController();
    const bridge = { run:vi.fn(async () => { controller.abort(); return 'ignore'; }), cancel:vi.fn() };
    await expect(swarm(bridge,'s',false,[0,1],question,[],controller.signal,vi.fn())).rejects.toThrow();
    expect(bridge.run).toHaveBeenCalledTimes(1);
    expect(bridge.cancel).toHaveBeenCalledTimes(1);
  });
});
