import { afterEach, expect, it, vi } from 'vitest';
import { mediaSettings, setMediaMode, type MediaMode } from '../mediaRoutes.js';
import { localRecognizer } from './localVoice.js';

vi.mock('./store.js', () => ({
  useStore: { getState: () => ({ settings: {}, pushToast: vi.fn() }) },
}));
afterEach(() => vi.unstubAllGlobals());

function setup(mode: MediaMode, offline = false, installed = true) {
  const hear = vi.fn(async (): Promise<string> => { throw Error('TinyASR failed'); });
  const onlineVoice = vi.fn(async () => 'online transcript');
  const voiceTranscribe = vi.fn();
  vi.stubGlobal('window', {
    nekko: { voiceTranscribe, getSession: async () => ({ offline }) },
    nekkoStudio: { routes: async () => setMediaMode(mediaSettings(), mode),
      hear, onlineVoice, ready: async () => ({ stt: installed }) },
  });
  return { hear, onlineVoice, voiceTranscribe };
}

it('uses only the permitted online fallback on local failure', async () => {
  const { hear, onlineVoice, voiceTranscribe } = setup('auto');
  const recognizer = await localRecognizer('chat');
  await expect(recognizer!.hear([1])).resolves.toBe('online transcript');
  expect(hear).toHaveBeenCalledOnce();
  expect(onlineVoice).toHaveBeenCalledWith('stt', [1]);
  expect(voiceTranscribe).not.toHaveBeenCalled();
});

it('keeps silence local and skips local inference in online-only mode', async () => {
  const local = setup('auto');
  local.hear.mockResolvedValueOnce('');
  await expect((await localRecognizer('chat'))!.hear([1])).resolves.toBe('');
  expect(local.onlineVoice).not.toHaveBeenCalled();
  const network = setup('online');
  await expect((await localRecognizer('chat'))!.hear([1])).resolves.toBe('online transcript');
  expect(network.hear).not.toHaveBeenCalled();
});

it('never sends local-only or offline audio and never starts another local recognizer', async () => {
  for (const mode of ['local', 'auto'] as const) {
    const state = setup(mode, mode === 'auto');
    await expect((await localRecognizer('chat'))!.hear([1])).rejects.toThrow();
    expect(state.onlineVoice).not.toHaveBeenCalled();
    expect(state.voiceTranscribe).not.toHaveBeenCalled();
  }
  const absent = setup('local', false, false);
  await expect(localRecognizer('chat')).rejects.toThrow(/TinyASR/);
  expect(absent.onlineVoice).not.toHaveBeenCalled();
  expect(absent.voiceTranscribe).not.toHaveBeenCalled();
});
