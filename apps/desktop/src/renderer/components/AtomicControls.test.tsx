// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { LocalModel, ModelInfo, ProviderConfig, Session } from '@nekko-agent/shared';
import { ModelPicker } from './agent-console/ModelPicker.js';
import { MuseLoadDrawer, museParams } from './engine/MuseLoadDrawer.js';
import { ContextWarning } from './ContextWarning.js';

const refreshSessions = vi.fn(async () => {});
vi.mock('../store.js', () => {
  const state = { settings: {}, computers: [], refreshSessions: () => refreshSessions(), pushToast: vi.fn() };
  return {useStore:Object.assign((select: (s: typeof state) => unknown) => select(state), { getState: () => state })};
});
vi.mock('../useLimits.js', () => ({ useProviderLimitsPortfolio: () => ({byToken:{}, answered:new Set()}) }));
vi.mock('../accountEmails.js',async orig => ({...await orig<object>(), useAccountEmails: () => ({byToken:{}})}));
let root: Root;
let host: HTMLDivElement;
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

it('keeps the slower local catalog alive when a cloud default answers first', async () => {
  const cloud = {id:'kilo-free',label:'Kilo Free',enabled:true,kind:'openai-compat',baseUrl:'https://ai-gateway.kilo.ai/api/v1'} as ProviderConfig;
  const local = {id:'nekko-engine',label:'Atomic',enabled:true,kind:'llamacpp',baseUrl:'http://127.0.0.1:11500/v1'} as ProviderConfig;
  const solar = {id:'solar',providerId:cloud.id,name:'Solar'};
  const muse = {id:'muse/r3',providerId:local.id,name:'Muse Glimmer'};
  let release!: (value:ModelInfo[]) => void;
  const pending = new Promise<ModelInfo[]>(resolve => { release = resolve; });
  const listModels = vi.fn((id:string) => id === local.id ? pending : Promise.resolve([solar]));
  vi.stubGlobal('nekko',{listModels});
  const pick = vi.fn();
  const render = () => root.render(<ModelPicker expanded open providers={[cloud,local]} providerId={cloud.id}
    models={[solar]} modelId={solar.id} onModel={pick} onProvider={vi.fn()} onOpenChange={vi.fn()}/>);
  await act(async () => render());
  await act(async () => render());
  await act(async () => release([muse]));
  expect(listModels).toHaveBeenCalledTimes(2);
  const row=host.querySelector<HTMLElement>('[data-model-column="local"] [data-model-name]');
  expect(row?.textContent).toContain('Muse Glimmer');
  await act(async () => row!.click());
  expect(pick).toHaveBeenCalled();
});

it('uses Atomic groups, discards a stale generic split and actually reloads with the selected KV', async () => {
  const engineSaveModelPreset = vi.fn(async () => {});
  const runtimeLoad = vi.fn(async () => ({ok:true}));
  vi.stubGlobal('nekko',{engineSaveModelPreset,runtimeLoad});
  const model = {id:'muse/r3',preset:{gpuLayers:26},loaded:true} as LocalModel & {loaded:boolean};
  expect(museParams(model.preset).museCpuFfn).toBeUndefined();
  await act(async () => root.render(<MuseLoadDrawer providerId="nekko-engine" model={model} onDone={vi.fn()} onClose={vi.fn()} />));
  const change = async (i:number,value:string) => act(async () => {
    const select = host.querySelectorAll('select')[i];
    select.value=value;
    select.dispatchEvent(new Event('change',{bubbles:true}));
  });
  await change(1,'hybrid');
  await change(2,'q4_0');
  await act(async () => host.querySelector<HTMLButtonElement>('[data-load]')!.click());
  const params=expect.objectContaining({contextTokens:131072,museCpuFfn:2,kvCacheDtype:'q4_0',parallelSlots:1});
  expect(engineSaveModelPreset).toHaveBeenLastCalledWith(model.id,params);
  expect(runtimeLoad).toHaveBeenCalledWith('nekko-engine',model.id,params);
  await change(1,'gpu');
  expect(engineSaveModelPreset).toHaveBeenLastCalledWith(model.id,expect.objectContaining({museCpuFfn:0}));
});

it('compacts at 95% only after a reply, once per crossing, never in private or queued chats', async () => {
  const compactSession = vi.fn(async () => ({id:'chat'}));
  vi.stubGlobal('nekko',{compactSession});
  const onCompacted = vi.fn();
  const paint = (used:number,streaming=false,extra={}) => act(async () => {
    const session = {id:'chat',messages:[{role:'user',content:'test'}],...extra} as Session;
    root.render(<ContextWarning sessionId="chat" used={used} windowTokens={131072}
      session={session} streaming={streaming} onCompacted={onCompacted}/>);
  });
  await paint(124518);
  await paint(124519,true);
  await paint(124519,false,{incognito:true});
  await paint(124519,false,{queue:[{}]});
  expect(compactSession).not.toHaveBeenCalled();
  await paint(124519);
  await paint(129000);
  expect(onCompacted).toHaveBeenCalledTimes(1);
  await paint(4000);
  await paint(124519);
  expect(compactSession).toHaveBeenCalledTimes(2);
});
