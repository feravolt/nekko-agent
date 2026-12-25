import { describe, expect, it } from 'vitest';
import type { Session } from '@nekko-agent/shared';
import { generatedPictures } from './artifactsIndex.js';
import { bilingualSkills, bilingualPrompts, skillLabel } from './russianShortcuts.js';
import { localStageLabel } from './components/agent-console/ImageLiveTurn.js';
import { localPicture } from './components/agent-console/localPicture.js';
import { wanTurn } from './components/agent-console/localMedia.js';

describe('local chat in Russian', () => {
  it('resolves the same skill by both names and preserves its behavior', () => {
    expect(bilingualSkills('план', [], true)[0].id).toBe('plan');
    const goal = bilingualSkills('goal', [], true)[0];
    expect(skillLabel(goal, true)).toBe('цель · /goal');
    expect(goal.template).toBe('/goal ');
    expect(bilingualSkills('проверка', [], true)[0].name).toBe('review');
    expect(bilingualSkills('причину', [], true)[0].name).toBe('fix');
  });
  it('only translates unmodified defaults', () => {
    const base = { id: 'test', name: 'test', body: 'Write tests for this code, covering the important edge cases.' };
    const edited = { ...base, body: 'my template' };
    const [translated, kept] = bilingualPrompts([base, edited], true);
    expect(translated.body).toContain('Напиши тесты');
    expect(kept).toEqual(edited);
    expect(bilingualPrompts([base], false)).toEqual([base]);
  });
  it('offers Wan for either video source and names the active stage', () => {
    expect(wanTurn(true)).toMatchObject({ localAction: 'animate', params: { modelId: 'studio/wan22' } });
    expect(wanTurn(false).localAction).toBe('film');
    expect(localStageLabel('Generating a 736×1104 image', true)).toBe('Создаю изображение 736×1104');
    expect(localPicture('создай фото кошки', false, false)?.params.upscale4x).toBe(true);
    expect(localPicture('создай фото кошки без увеличения', false, false)?.params.upscale4x).toBe(false);
  });
  it('indexes only generated stills, including a first photo turn', () => {
    const ref = 'nekko-blob:' + 'a'.repeat(64) + '.png';
    const chat = { id: 's', title: 'Test', messages: [
      { id: 'in', role: 'user', content: 'Кошка', images: [ref] },
      { id: 'photo', role: 'assistant', generated: {}, images: [ref, 'https://example.org/a.jpg'] },
      { id: 'video', role: 'assistant', generated: { video: true }, images: [ref] },
    ] } as unknown as Session;
    expect(generatedPictures(chat)).toMatchObject([{ title: 'Кошка', picture: ref, source: 'generated' }]);
    expect(generatedPictures({ ...chat, incognito: true })).toEqual([]);
    expect(generatedPictures({ ...chat, parentSessionId: 'root' })).toEqual([]);
  });
});
