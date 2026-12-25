import { describe, expect, it } from 'vitest';
import { localPicture } from './localPicture.js';

describe('local pictures from the composer', () => {
  it('makes an ordinary chat request local without changing the chat', () => {
    expect(localPicture('Нарисуй фото кошки', false, false)).toMatchObject({
      localAction: 'generate', params: { width: 736, height: 1104, enable_hr: true, upscale4x: false },
    });
    expect(localPicture('Сгенерируй фото лисы в 4 раза больше', false, false)?.params.upscale4x).toBe(true);
    expect(localPicture('Нарисуй ёжика', false, true)).toBeNull();
  });
  it('restores an attachment or the last image and respects the scale', () => {
    for (const prompt of ['Улучши качество фото', 'Улучши фото и увеличь в 4 раза', 'Сделай апскейл', 'Enhance photo 4x']) {
      expect(localPicture(prompt, true, true)).toMatchObject({ localAction: 'enhance', params: { upscale4x: true } });
    }
    for (const prompt of ['Улучши фото без увеличения', 'Улучши качество фото 1x', 'Enhance photo at original size']) {
      expect(localPicture(prompt, false, false)).toMatchObject({ localAction: 'enhance', params: { upscale4x: false } });
    }
  });
  it('edits the last picture or uses attached references', () => {
    expect(localPicture('Подправь фон на снимке', false, false)?.localAction).toBe('edit');
    for (const text of ['Замени шарф на красный', 'Сделай фон белым', 'Edit this image', 'Img2img: forest']) {
      expect(localPicture(text, true, false)?.localAction).toBe('edit');
    }
    for (const text of ['Объедини эти фото', 'Combine the images']) {
      expect(localPicture(text, true, false)?.localAction).toBe('combine');
    }
    expect(localPicture('Измени фото', true, true)).toBeNull();
  });
  it('leaves normal discussion and coding to the chat', () => {
    for (const text of ['Как улучшить фото?', 'Нарисуй график', 'Улучши качество кода', 'Что на фотографии?', 'Измени код', 'Объедини файлы']) {
      expect(localPicture(text, false, false)).toBeNull();
    }
  });
});
