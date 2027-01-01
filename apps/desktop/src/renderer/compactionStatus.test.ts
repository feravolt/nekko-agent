import { afterEach, expect, it, vi } from 'vitest';
import { startCompactionStatus } from './compactionStatus.js';
vi.mock('./texts.js', () => ({tx:(t:string)=>t}));
afterEach(() => vi.unstubAllGlobals());

it('consolidates only a successful compaction of the source chat with RSI enabled', async () => {
  let emit: (event: unknown) => void = () => {};
  const experience = vi.fn(async () => []);
  const chat = { id:'a', memory:'project', workspaceId:'one', incognito:false };
  const getSession = vi.fn(async () => chat);
  vi.stubGlobal('window', {nekkoChrome:{atomic:{experience}}, nekko:{
    getSession, profilesList: async () => ({activeProfileId:'p'}),
    onAgentEvent(fn:typeof emit) { emit=fn; return () => {}; },
  }});
  let disabled=false;
  vi.stubGlobal('localStorage', { getItem: () => disabled ? 'false' : null });
  const stop = startCompactionStatus();
  const event = (state:string) => emit({type:'compaction',sessionId:'a',progress:{state,newSessionId:'b'}});
  for (const state of ['running','failed','cancelled']) event(state);
  expect(getSession).not.toHaveBeenCalled();
  event('done');
  await vi.waitFor(() => expect(experience).toHaveBeenCalledWith({action:'compact',scope:'nekko.atomic.rsi.v1.p.project.one',sessionId:'a'}));
  disabled=true;
  event('done');
  await new Promise(resolve => setTimeout(resolve,0));
  disabled=false;
  chat.incognito=true;
  event('done');
  await new Promise(resolve => setTimeout(resolve,0));
  expect(experience).toHaveBeenCalledTimes(1);
  stop();
});
