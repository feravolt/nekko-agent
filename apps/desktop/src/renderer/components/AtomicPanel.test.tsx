// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import type { Session } from '@nekko-agent/shared';
import { useAtomicPanel } from './AtomicPanel.js';

vi.mock('../store.js', () => ({useStore: Object.assign(() => 'off', {getState: () => ({settings:{privacyMode:'off'}})})}));

it('reopens a profile, recalls a saved preference without swarm, and keeps it out of private chats and Kilo', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  const question = 'Для отчётов я всегда предпочитаю таблицы';
  const note = {kind:'preference', key:'отчёты', text:'Оформлять отчёты в виде таблиц.', evidence:question};
  const brain = {providerId:'nekko-engine',modelId:'swift/test'};
  let api!: ReturnType<typeof useAtomicPanel>;
  let profile = 'sandbox';
  const run = vi.fn(async ({kind, input}) => kind === 'review' ? JSON.stringify({notes:[note]}) :
    JSON.stringify(JSON.parse(input).map(() => [1,0])));
  Object.assign(window, {
    nekkoChrome:{atomic:{run,cancel:vi.fn()}},
    nekko:{profilesList:async () => ({activeProfileId:profile}),getSession:async () => ({messages:[{id:'a',role:'assistant',content:'Запомнила.'}]})}
  });
  function Harness({chat}:{chat:Session}) { api = useAtomicPanel(chat.id, chat, false); return null; }
  async function open(id:string, incognito=false) {
    const root = createRoot(document.createElement('div'));
    await act(async () => root.render(<Harness chat={{id, incognito, messages:[]} as unknown as Session}/>));
    return async () => { await act(async () => root.unmount()); };
  }
  async function recall(providerId = brain.providerId) {
    let body: string | undefined;
    await act(async () => { body = (await api.prepare({...brain,providerId},'Как оформить отчёты?',true))?.context?.body; });
    return body;
  }
  try {
    let close = await open('one');
    expect(api.enabled).toBe(false);
    await act(async () => { await (await api.prepare(brain,question,true))!.review(); });
    await close();
    close = await open('two');
    expect(await recall()).toContain(note.text);
    expect(run.mock.calls.map(call => call[0].kind)).toEqual(['review','embed']);
    expect((await recall('kilo-free')) ?? '').not.toContain(note.text);
    await close();
    close = await open('three',true);
    expect(await recall()).toBeUndefined();
    await close();
    profile = 'other';
    close = await open('four');
    expect(await recall()).toBeUndefined();
    await close();
  } finally {
    localStorage.clear();
    vi.unstubAllGlobals();
  }
});
