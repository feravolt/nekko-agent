import { describe, expect, it } from 'vitest';
import { localMedia } from './localMedia.js';

describe('local video and audio routing', () => {
  it.each([
    ['Создай видео с музыкой и шумом моря', 'film'], ['Видео: рассвет', 'film'],
    ['Create a short music video', 'film'], ['Сделай вертикальный ролик на 5 секунд', 'film'],
    ['Напиши песню на русском', 'music'], ['Generate an instrumental track', 'music'],
    ['Сделай минутное видео', 'film'], ['Compose a 5-minute song', 'music'],
    ['Создай пятиминутную песню', 'music'], ['Generate a 60-second video', 'film'],
    ['Сочини музыку', 'music'], ['Сгенерируй звук дождя', 'sfx'], ['Make a sound effect', 'sfx'],
  ])('selects the engine for %s', (text, action) => {
    expect(localMedia(text, false)?.localAction).toBe(action);
  });
  it.each(['Как создать видео?', 'Напиши текст песни', 'Сделай анализ музыки', 'Explain how to generate a video', 'Оживи'])('leaves %s as text', text => {
    expect(localMedia(text, false)).toBeNull();
  });
  it('animates a supplied frame', () => {
    expect(localMedia('Оживи фото', true)?.params.modelId).toBe('studio/wan22');
    for (const text of ['Оживи фото из чата', 'Сделай видео из этого фото', 'Видео по фото, камера отъезжает', 'Animate this image']) {
      expect(localMedia(text, false)?.localAction).toBe('animate');
    }
    expect(localMedia('Сделай видео', true)?.localAction).toBe('animate');
  });
});
