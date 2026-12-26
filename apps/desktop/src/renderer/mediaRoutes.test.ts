import { it, expect, vi } from 'vitest';
import { mediaKinds, mediaSettings, mediaMode, runMedia } from '../mediaRoutes.js';

it('denies uploads before opt-in and isolates the 8 routes from text', () => {
  const defaults = mediaSettings();
  for (const k of mediaKinds) expect(mediaMode(defaults, k)).toBe('local');
  const config = mediaSettings({enabled:true, routes:{tts:'online',stt:'auto',text:'online',music:'random'}});
  expect(mediaMode(config,'tts')).toBe('online');
  expect(mediaMode(config,'stt')).toBe('auto');
  expect(mediaMode(config,'music')).toBe('local');
  expect(mediaSettings({alternatives:{ edit:'filters', video:'filters' }}).alternatives)
    .toEqual({ music:false, edit:'filters', video:false });
  expect(config.routes).not.toHaveProperty('text');
});

it('only accepts explicit service choices for supported routes', () => {
  const config = mediaSettings({ alternatives: { edit: 'true', music: true, video: false, tts: true } });
  expect(config.alternatives).toEqual({edit: false, music: true, video: false});
  expect(mediaMode(config, 'music')).toBe('local');
});

it('never invokes the local model in online mode, even on quota or privacy errors', async () => {
  const local = vi.fn(async () => 'speech');
  const quota = vi.fn(async () => { throw Error('quota'); });
  await expect(runMedia('online', () => true, local, quota)).rejects.toThrow('quota');
  await expect(runMedia('online', () => false, local, quota)).rejects.toThrow('приватности');
  expect(local).not.toHaveBeenCalled();
  expect(quota).toHaveBeenCalledTimes(1);
});

it('tries online only after a failure while auto remains allowed', async () => {
  const online = vi.fn(async () => 'audio');
  const missing = async () => { throw Error('missing'); };
  await expect(runMedia('local', () => true, missing, online)).rejects.toThrow('missing');
  await expect(runMedia('auto', () => false, missing, online)).rejects.toThrow('missing');
  expect(await runMedia('auto', () => true, async () => 'local', online)).toBe('local');
  expect(online).not.toHaveBeenCalled();
  expect(await runMedia('auto', () => true, missing, online)).toBe('audio');
  expect(online).toHaveBeenCalledTimes(1);
});
