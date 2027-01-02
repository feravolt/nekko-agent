// @vitest-environment jsdom
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import type { ProviderConfig } from '@nekko-agent/shared';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let ModelPicker: typeof import('./ModelPicker.js').ModelPicker;
let root: Root | undefined;
let resident: string[] = [];

const providers: ProviderConfig[] = [
  { id: 'cloud', kind: 'anthropic', label: 'Claude API', enabled: true, baseUrl: '' },
  { id: 'nekko-engine', kind: 'llamacpp', label: 'Nekko Agent engine', enabled: true, baseUrl: '' },
];
const cloud = ['claude-opus-5-5', 'claude-opus-4-6'].map((id) => ({ id, providerId: 'cloud', name: id }));
const local = ['one', 'two', 'three'].map((id) => ({ id, providerId: 'nekko-engine', name: `Local ${id}` }));

beforeAll(async () => {
  vi.stubGlobal('nekkoChrome', { platform: 'win32' });
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  Object.assign(SVGElement.prototype, { pauseAnimations() {}, unpauseAnimations() {}, setCurrentTime() {} });
  Element.prototype.scrollIntoView ??= () => {};
  ({ ModelPicker } = await import('./ModelPicker.js'));
});

beforeEach(() => {
  resident = [];
  localStorage.clear();
  vi.stubGlobal('nekko', new Proxy({
    listModels: async (id: string) => (id === 'cloud' ? cloud : local),
    engineStatus: async () => ({ running: true, engines: [], settings: {}, resident: resident.map((id) => ({ id, name: id })), loading: [] }),
    engineModels: async () => local.map((m) => ({ id: m.id, name: m.name, path: `${m.id}.gguf`, format: 'gguf' })),
    runtimeLoad: async (_p: string, id: string) => { resident.push(id); return { ok: true }; },
    unloadModel: async (_p: string, id: string) => { resident = resident.filter((x) => x !== id); return { ok: true }; },
  } as Record<string, unknown>, { get: (t, k: string) => t[k] ?? (async () => null) }));
});

afterEach(() => { act(() => root?.unmount()); root = undefined; document.body.innerHTML = ''; });

const settle = () => act(async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 0)); });
async function show(props: Partial<React.ComponentProps<typeof ModelPicker>> = {}) {
  const box = document.body.appendChild(document.createElement('div'));
  root = createRoot(box);
  act(() => root!.render(<ModelPicker open providers={providers} providerId="cloud" modelId="claude-opus-5-5" models={cloud} onOpenChange={() => {}} onProvider={() => {}} onModel={() => {}} {...props} />));
  await settle();
  return document.querySelector<HTMLElement>('[data-model-picker]')!;
}
const names = (box: Element) => [...box.querySelectorAll('[data-provider-group] [data-model-name]')].map((n) => n.textContent);

it('lists this computer first, and a loaded model first in its own group', async () => {
  const box = await show();
  expect(names(box).slice(0, 3)).toEqual(['Local one', 'Local two', 'Local three']);
  const row = [...box.querySelectorAll<HTMLElement>('[data-row-key]')].find((r) => r.textContent?.includes('Local three'))!;
  const load = row.querySelector<HTMLButtonElement>('[data-row-control="load"]')!;
  load.focus();
  act(() => load.click());
  await settle();
  expect(resident).toEqual(['three']);
  expect(names(box).slice(0, 3)).toEqual(['Local three', 'Local one', 'Local two']);
  // Focus went with the row, on the button that now unloads it.
  expect(document.activeElement?.closest('[data-row-key]')?.textContent).toContain('Local three');
});

it('gives Automatic the first row, and its settings every model, older releases too', async () => {
  const fusion = vi.fn(() => <div data-test-fusion />);
  const onAutomatic = vi.fn();
  const box = await show({ fusion, onAutomatic });
  const row = box.querySelector('[data-automatic-row]')!;
  expect(row.compareDocumentPosition(box.querySelector('[data-provider-group]')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  act(() => row.querySelector<HTMLElement>('[role="switch"]')!.click());
  expect(onAutomatic).toHaveBeenCalledWith(true, expect.arrayContaining([expect.objectContaining({ models: cloud })]));
});

it('keeps the picker open while a question asked from it is answered', async () => {
  const onOpenChange = vi.fn();
  await show({ onOpenChange });
  const dialog = document.body.appendChild(document.createElement('div'));
  dialog.setAttribute('aria-modal', 'true');
  const press = (target: Element) => act(() => {
    target.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }));
    target.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    target.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
  });
  press(dialog);
  expect(onOpenChange).not.toHaveBeenCalled();
  dialog.remove();
  press(document.body);
  expect(onOpenChange).toHaveBeenCalledWith(false);
});

const rowOf = (box: Element, name: string) => [...box.querySelectorAll<HTMLElement>('[data-row-key]')].find((r) => r.textContent?.includes(name))!;
const wait = (ms: number) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });

it('confirms a picked model on its row, then closes', async () => {
  const onOpenChange = vi.fn();
  const onModel = vi.fn();
  const box = await show({ onOpenChange, onModel });
  const row = rowOf(box, 'Local two');
  act(() => row.querySelector<HTMLElement>('[role="option"]')!.click());
  expect(onModel).toHaveBeenCalledWith('nekko-engine', 'two');
  // Shown before the chat has saved it, and only there.
  expect(row.dataset.picked).toBe('true');
  expect([...box.querySelectorAll('[role="option"][aria-selected="true"]')].map((o) => o.closest('[data-row-key]'))).toEqual([row]);
  expect(onOpenChange).not.toHaveBeenCalled();
  await wait(450);
  expect(onOpenChange).toHaveBeenCalledWith(false);
});

it('stays open for a model\'s settings, and when one is reached for right after a pick', async () => {
  const onOpenChange = vi.fn();
  const box = await show({ onOpenChange });
  const row = rowOf(box, 'Local two');
  const details = row.querySelector<HTMLElement>('[data-row-control="details"]')!;
  act(() => details.click());
  act(() => row.querySelector<HTMLElement>('[data-row-control="load"]')!.click());
  act(() => row.querySelector<HTMLElement>('[aria-label^="Star"]')!.click());
  await wait(450);
  expect(onOpenChange).not.toHaveBeenCalled();
  act(() => rowOf(box, 'Local one').querySelector<HTMLElement>('[role="option"]')!.click());
  act(() => { details.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })); details.click(); });
  await wait(450);
  expect(onOpenChange).not.toHaveBeenCalled();
});

it('stays open when the keyboard moves on after a pick, and gives focus back when it closes', async () => {
  const onOpenChange = vi.fn();
  const box = await show({ onOpenChange });
  const option = rowOf(box, 'Local two').querySelector<HTMLElement>('[role="option"]')!;
  option.focus();
  act(() => option.click());
  act(() => { option.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true })); });
  await wait(450);
  expect(onOpenChange).not.toHaveBeenCalled();
  act(() => option.click());
  await wait(450);
  expect(onOpenChange).toHaveBeenCalledWith(false);
  expect(document.activeElement?.hasAttribute('data-model-trigger')).toBe(true);
});

it('confirms in the details too, which are all a narrow window shows', async () => {
  vi.stubGlobal('innerWidth', 390);
  const box = await show();
  act(() => box.querySelector<HTMLElement>('[data-row-key="list|nekko-engine::two"] [data-row-control="details"]')!.click());
  await vi.waitFor(async () => { await settle(); expect(box.querySelector('[data-pane-use]')).not.toBeNull(); });
  expect(box.querySelector('[data-model-list]')).toBeNull();
  act(() => box.querySelector<HTMLElement>('[data-pane-use]')!.click());
  expect(box.querySelector('[data-pane-in-use]')).not.toBeNull();
  vi.stubGlobal('innerWidth', 1200);
});

it('folds Local and Cloud, says what is inside, and stays folded', async () => {
  resident = ['two'];
  const box = await show();
  const parts = [...box.querySelectorAll<HTMLElement>('[data-model-part]')];
  expect(parts.map((p) => p.dataset.modelPart)).toEqual(['local', 'cloud']);
  const toggle = parts[0].querySelector<HTMLButtonElement>('[data-model-part-toggle]')!;
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  act(() => toggle.click());
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
  expect(toggle.textContent).toContain('3 models · 1 loaded');
  expect(names(box)).not.toContain('Local one');
  act(() => root!.unmount());
  document.body.innerHTML = '';
  expect(names(await show())).not.toContain('Local one');
});

it('jumps between Local and Cloud, opening a folded one, and says which is in view', async () => {
  localStorage.setItem('nekko.modelPicker.folded', JSON.stringify(['cloud']));
  const box = await show();
  const list = box.querySelector<HTMLElement>('[data-model-scroll]')!;
  const scrollTo = vi.fn();
  list.scrollTo = scrollTo as never;
  const [toLocal, toCloud] = box.querySelectorAll<HTMLButtonElement>('[data-model-jump] button');
  expect(toLocal.getAttribute('aria-current')).toBe('true');
  act(() => toCloud.click());
  expect(box.querySelector('[data-model-part="cloud"] [data-model-part-toggle]')!.getAttribute('aria-expanded')).toBe('true');
  expect(scrollTo).toHaveBeenCalledOnce();
  expect(toCloud.getAttribute('aria-current')).toBe('true');
  expect(toLocal.hasAttribute('aria-current')).toBe(false);
  // Tab goes on from Cloud's heading, not from the row above the list.
  expect(document.activeElement).toBe(box.querySelector('[data-model-part="cloud"] [data-model-part-toggle]'));
});

it('keeps the requested jump current when neither heading can reach the top', async () => {
  const box = await show();
  const list = box.querySelector<HTMLElement>('[data-model-scroll]')!;
  const local = list.querySelector<HTMLElement>('[data-model-part="local"]')!;
  const cloud = list.querySelector<HTMLElement>('[data-model-part="cloud"]')!;
  // What is pinned on top puts both headings below the top at the 20px scroll limit.
  Object.defineProperties(list, { clientHeight: { value: 400 }, scrollHeight: { value: 420 } });
  local.getBoundingClientRect = () => new DOMRect(0, 80 - list.scrollTop);
  cloud.getBoundingClientRect = () => new DOMRect(0, 280 - list.scrollTop);
  const scroll = (top: number) => {
    list.scrollTop = top;
    list.dispatchEvent(new Event('scroll'));
  };
  list.scrollTo = (options?: ScrollToOptions | number, y: number = 0) => {
    scroll(Math.min(typeof options === 'number' ? y : options?.top ?? 0, 20));
  };

  const [toLocal, toCloud] = box.querySelectorAll<HTMLButtonElement>('[data-model-jump] button');
  act(() => toLocal.click());
  expect(list.scrollTop).toBe(20);
  expect(document.activeElement).toBe(local.querySelector('[data-model-part-toggle]'));
  expect(toLocal.getAttribute('aria-current')).toBe('true');
  expect(toCloud.hasAttribute('aria-current')).toBe(false);

  act(() => toCloud.click());
  expect(list.scrollTop).toBe(20);
  expect(document.activeElement).toBe(cloud.querySelector('[data-model-part-toggle]'));
  expect(toCloud.getAttribute('aria-current')).toBe('true');
  act(() => toLocal.click());
  expect(toLocal.getAttribute('aria-current')).toBe('true');

  act(() => scroll(0));
  act(() => scroll(20));
  expect(toCloud.getAttribute('aria-current')).toBe('true');
});

it('has no jump row with only one kind of model', async () => {
  expect((await show({ providers: [providers[0]] })).querySelector('[data-model-jump]')).toBeNull();
  act(() => root!.unmount());
  document.body.innerHTML = '';
  // Both kinds, but one lists nothing: no button that goes nowhere.
  const list = window.nekko.listModels;
  vi.stubGlobal('nekko', new Proxy({ listModels: async (id: string) => (id === 'cloud' ? [] : list(id)) } as Record<string, unknown>, { get: (t, k: string) => t[k] ?? (async () => null) }));
  const box = await show({ models: [], modelId: '' });
  expect(!!box.querySelector('[data-model-jump]')).toBe(box.querySelectorAll('[data-model-part]').length === 2);
});

it('moves a group only among its own kind, and remembers it', async () => {
  const box = await show({ providers: [...providers, { id: 'oai', kind: 'openai', label: 'OpenAI', enabled: true, baseUrl: '' }] });
  const heads = () => [...box.querySelectorAll('[data-provider-heading]')].map((h) => h.textContent);
  expect(heads()).toEqual(['This computer', 'Claude', 'OpenAI']);
  // The only local group has nowhere to go.
  expect(box.querySelector('[data-model-part="local"] [data-row-control="down"]')).toBeNull();
  const up = box.querySelector<HTMLElement>('[data-model-part="cloud"] [data-row-control="up"]')!;
  expect(up.getAttribute('aria-disabled')).toBe('true');
  act(() => up.click());
  expect(heads()).toEqual(['This computer', 'Claude', 'OpenAI']);
  act(() => box.querySelector<HTMLElement>('[data-model-part="cloud"] [data-row-control="down"]')!.click());
  expect(heads()).toEqual(['This computer', 'OpenAI', 'Claude']);
  expect(JSON.parse(localStorage.getItem('nekko.modelPicker.order')!)).toHaveLength(3);
});
