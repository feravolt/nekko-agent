// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import type { Session } from '@nekko-agent/shared';
import { kiloAgents } from '../../atomic/kilo.js';
import { composerMenuAnchor } from './composerMenu.js';
import { pickerPlacement } from './agent-console/pickerPlacement.js';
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
    expect(api.reports.get('a')?.added).toEqual([note.text]);
    await close();
    close = await open('one');
    expect(api.reports.get('a')?.added).toEqual([note.text]);
    await close();
    close = await open('two');
    expect(api.reports.size).toBe(0);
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

it('names local and cloud participants and never offers cloud to an offline chat', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  const run = vi.fn();
  vi.stubGlobal('nekkoChrome', {atomic:{run, cancel:vi.fn()}});
  vi.stubGlobal('nekko', {profilesList:async () => ({activeProfileId:'sample'})});
  function Harness({id, offline = false}:{id:string;offline?:boolean}) {
    const chat = {id,offline,messages:[]} as unknown as Session;
    return useAtomicPanel(id, chat, false, 'muse/Muse-Glimmer-1.5-30B-Uncensored-GSQ-RCO-IQ2_S').control;
  }
  const container = document.createElement('div');
  document.body.append(container);
  const root = createRoot(container);
  const click = async (selector:string) => {
    await act(async () => document.querySelector<HTMLElement>(selector)!.click());
  };
  const panel = () => document.querySelector('[data-atomic-panel]')!;
  try {
    await act(async () => root.render(<Harness id="one"/>));
    await click('[data-atomic-controls] button');
    await click('[data-swarm-mode=local]');
    expect(panel().textContent).toContain('Muse Glimmer 1.5');
    expect(panel().textContent).not.toContain(kiloAgents[0].name);
    expect(container.textContent).toContain('авто');
    await click('[data-swarm-mode=cloud]');
    for (const a of kiloAgents) expect(panel().textContent).toContain(a.name.replace(/^№\d+ /, ''));
    expect(panel().textContent).not.toContain('RSI');
    expect(panel().textContent).toContain('Laya выберет троих');
    expect(panel().querySelectorAll('input')).toHaveLength(6);
    expect(panel().textContent).toContain('HLE');
    expect(panel().textContent).toContain('AA');
    expect(run).not.toHaveBeenCalled();
    await act(async () => root.render(<Harness id="two" offline/>));
    await click('[data-atomic-controls] button');
    expect(panel().querySelector('[data-swarm-mode=cloud]')).toBeNull();
    expect(panel().querySelector('[data-swarm-mode=off]')?.getAttribute('aria-pressed')).toBe('true');
  } finally {
    await act(async () => root.unmount());
    container.remove();
    vi.unstubAllGlobals();
  }
});

it('keeps a menu outside the whole input, including on a centred new chat', () => {
  const card = document.createElement('div');
  const trigger = document.createElement('button');
  card.append(trigger);
  trigger.getBoundingClientRect = () => new DOMRect(204, 508, 64, 28);
  expect(composerMenuAnchor(trigger).top).toBe(508);
  card.dataset.unifiedComposer = 'true';
  for (const y of [185, 426]) {
    card.getBoundingClientRect = () => new DOMRect(20, y, 680, 114);
    const pos = pickerPlacement(composerMenuAnchor(trigger), 720, 560, 376, 112);
    expect(pos.left).toBe(204);
    expect(pos.maxHeight).toBeGreaterThan(180);
    if (y === 185) expect(pos).toMatchObject({top: y + 114 + 8});
    else expect(pos).toMatchObject({bottom: 560 - y + 8});
  }
});
