import { expect, it } from 'vitest';
import { kiloAgents, kiloSampling } from './kilo.js';

it('keeps sampling attached to model ids, independent of the leaderboard order', () => {
  expect(kiloAgents).toHaveLength(5);
  expect(kiloAgents.every(m => m.score != null || m.hle != null)).toBe(true);
  expect(new Set(kiloAgents.map(m => m.slug)).size).toBe(5);
  for (const peer of kiloAgents) {
    expect(kiloSampling(peer.id)).toHaveProperty('temperature');
    expect(kiloSampling(peer.id)).not.toHaveProperty('visionTemperature');
  }
  expect(kiloSampling('upstage/solar-mini-4-5-free')).toEqual({ temperature: 1 });
  expect(kiloSampling('nvidia/nemotron-3.5-super-vl:free')).toEqual({ temperature: 1, top_p: 0.95 });
  expect(kiloSampling('nvidia/nemotron-3.5-super-vl:free', true)).toEqual({ temperature: 0.6, top_p: 0.95 });
  expect(kiloSampling('liquid/lfm-3-1.7b:free')).toEqual({ temperature: 0.1, top_k: 50, repetition_penalty: 1.1 });
  expect(kiloSampling('unknown')).toEqual({});
});
