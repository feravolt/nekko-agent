import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  Object.assign(globalThis, { window: { nekkoChrome: { systemLanguages: ['ru-RU'] } }, localStorage: { getItem: () => null } });
});
import { ContextGauge, effortRungs } from './ChatMetrics.js';
import { firstChatGreeting, startersFor } from '../firstPromptIntroGate.js';
import { greetingForChat } from './CleanStartGreeting.js';
import { engineText } from '../russian.js';

describe('Russian desktop', () => {
  it('localizes the model picker, offline restriction and permission options', () => {
    expect(engineText('Nekko Agent engine')).toBe('Локальный движок Неко');
    expect(engineText('Free')).toBe('Бесплатно');
    expect(engineText('Offline chats stay on this computer')).toContain('Только локально');
    expect(engineText('Quality first')).toBe('Качество');
    expect(engineText('Always ask')).toBe('Всегда спрашивать');
    expect(engineText('This PC')).toBe('Этот ПК');
  });
  it('localizes built-in prompts and preserves the name verbatim', () => {
    expect(firstChatGreeting('New chat $&')).toBe('Над чем поработаем, New chat $&?');
    expect(startersFor({})[0]).toBe('Что ты умеешь делать на моём компьютере?');
    for (const kind of ['agent', 'photo'] as const) {
      expect(greetingForChat('test', undefined, kind)).toMatch(/[А-ЯЁ]/);
    }
  });
  it('localizes model controls and keeps the exact context counts', () => {
    expect(effortRungs('normal', 'swift').shown).toBe('Недоступно');
    const html = renderToStaticMarkup(<ContextGauge bundle={null} draftTokens={177000} contextWindow={1000000} windowReported />);
    expect(html).toContain(`Использовано токенов — ${(177000).toLocaleString()} из ${(1000000).toLocaleString()}`);
  });
});
