import { assignedRoles, localModelName, localPeer, routingRequest } from './dispatch.js';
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
    const result = await swarm(bridge, 'session', cloud, [0,1,2,3,4], question, notes, new AbortController().signal, vi.fn());
    expect(result.map(x=>x.answer)).toEqual(Array(4).fill('42'));
    expect(peak).toEqual(cloud ? 5 : 1);
    expect(seen.map(x=>x.role)).toEqual([0,1,2,3,4]);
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

describe('automatic assignment', () => {
  const ranking = JSON.stringify({choice:'writing',probabilities:{testing:.3,review:.2,research:.1,analysis:.01}});
  it('fills just the empty slot from the next ranked role and preserves both successes', async () => {
    const seen: number[] = [];
    const bridge: PeerBridge = { run: async job => {
      if (job.kind === 'route') return ranking;
      seen.push(job.role);
      if (job.role === 1) throw Error("Error invoking remote method 'nekko:atomic-peer': Error: Модель не вернула текст.");
      return 'answer-' + job.role;
    }, cancel:vi.fn() };
    const report = vi.fn();
    const results = await swarm(bridge,'s',true,[0,1,2,3,4],question,[],new AbortController().signal,report,
      undefined,{auto:true,onRoute:vi.fn()});
    expect(seen).toEqual([1,4,2,3]);
    expect(results.map(x=>x.answer)).toEqual(['answer-3','answer-4','answer-2']);
    const final = report.mock.lastCall![0];
    expect(final).toHaveLength(3);
    expect(final[0]).toMatchObject({role:3,status:'done',replaced:[expect.stringMatching(/^№2 /)]});
    expect(JSON.stringify(report.mock.calls)).not.toContain('nekko:atomic-peer');
  });
  it('uses each checked reserve once and reports an actual shortfall after exhaustion', async () => {
    const seen: number[] = [];
    const report = vi.fn();
    const bridge: PeerBridge = { run: async job => {
      if (job.kind === 'route') return ranking;
      seen.push(job.role);
      return job.role === 3 ? 'ok' : ' ';
    }, cancel:vi.fn() };
    const replies = await swarm(bridge,'s',true,[1,2,3,4],question,[],new AbortController().signal,report,
      undefined,{auto:true,onRoute:vi.fn()});
    expect(replies).toHaveLength(1);
    expect(seen).toEqual([1,4,2,3]);
    expect(report.mock.lastCall![0].map((w: {status:string})=>w.status)).toEqual(['done','failed','failed']);
  });
  it('does not start a reserve after cancellation', async () => {
    const ctrl = new AbortController();
    const seen: number[] = [];
    const bridge: PeerBridge = {run: async job => {
      if (job.kind === 'route') return ranking;
      seen.push(job.role);
      ctrl.abort();
      throw Error('cancel');
    }, cancel:vi.fn()};
    await expect(swarm(bridge,'s',true,[0,1,2,3,4],question,[],ctrl.signal,vi.fn(),
      undefined,{auto:true,onRoute:vi.fn()})).rejects.toThrow();
    expect(seen).toEqual([1]);
  });
  it('bounds the local choice to active roles and never sends instructions or notes to the classifier', async () => {
    const jobs: PeerJob[] = [];
    const bridge: PeerBridge = {run: async job => {
      jobs.push(job);
      return job.kind === 'route' ? 'testing' : 'ok';
    }, cancel: vi.fn()};
    const routed = vi.fn();
    const results = await swarm(bridge,'session',true,[2,3,4],question,notes,new AbortController().signal,vi.fn(),
      undefined,{auto:true,onRoute:routed});
    expect(jobs.map(j => [j.kind,j.role])).toEqual([['route',0],['cloud',4],['cloud',2],['cloud',3]]);
    expect(jobs[0].input).toBe(question);
    expect(jobs[0].rules).toBeUndefined();
    expect(results.map(r => r.answer)).toEqual(['ok','ok','ok']);
    const ranking = JSON.stringify({choice:'testing', probabilities:{analysis:1, writing:0.02, review:0.07, research:0.09, testing:0.82}});
    expect(assignedRoles(ranking,[1,2,3,4,4])).toEqual([4,3,2]);
    expect(assignedRoles(ranking,[1,4])).toEqual([4,1]);
    expect(routed).toHaveBeenCalledWith(true);
    expect(assignedRoles('architecture',[0,2])).toEqual([]);
    expect(() => routingRequest('test',[1,5])).toThrow();
    expect(Object.keys(routingRequest('test',[2,3]).questions.lead.criteria)).toEqual(['review','research']);
  });
  it('keeps manual participants on Laya failure and never escalates local work to cloud', async () => {
    const jobs: PeerJob[] = [];
    const bridge: PeerBridge = {run: async job => {
      jobs.push(job);
      if (job.kind === 'route') throw Error('offline');
      return 'ok';
    }, cancel: vi.fn()};
    await swarm(bridge,'s',false,[1,3,4],question,[],new AbortController().signal,vi.fn(),undefined,
      {auto:true,localModel:'muse/test',onRoute:vi.fn()});
    expect(jobs.slice(1).map(job => [job.kind,job.localModel,job.role])).toEqual([1,3,4].map(n=>['local','muse/test',n]));
  });
  it('selects only Muse even with a stale Swift entry', () => {
    const swift = {id:'sw', path:'Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00001-of-00002.gguf'};
    const muse = {id:'mu', path:'Muse-Glimmer-1.5-30B-Uncensored-GSQ-RCO-IQ2_S.gguf'};
    const rows = [{id:'other', path:'mmproj-' + muse.path}, swift, muse];
    expect(localPeer(rows)).toEqual(muse);
    const ru = {id:'ru', path:'Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2.gguf'};
    expect(localPeer([...rows,ru],'ru')).toEqual(ru);
    const r3 = {id:'r3', path:ru.path.replace('.gguf', '-R3.gguf')};
    expect(localPeer([...rows,ru,r3], 'r3')).toEqual(r3);
    expect(localModelName(r3.path)).toBe('Muse Glimmer 1.5 · RU RDNA2 R3');
    expect(localModelName(ru.path)).toBe('Muse Glimmer 1.5 · RU RDNA2');
    expect(localModelName('mmproj-' + r3.path)).toBeUndefined();
    expect(localPeer(rows, 'sw')).toEqual(muse);
    expect(localPeer(rows.slice(0,1))).toBeUndefined();
  });
  it('stops before dispatch when cancelled during routing', async () => {
    const controller = new AbortController();
    const bridge = {run:vi.fn(async () => {controller.abort(); return 'writing'}),cancel:vi.fn()};
    await expect(swarm(bridge,'s',true,[0,1],question,[],controller.signal,vi.fn(),undefined,
      {auto:true,onRoute:vi.fn()})).rejects.toThrow();
    expect(bridge.run).toHaveBeenCalledTimes(1);
  });
});
