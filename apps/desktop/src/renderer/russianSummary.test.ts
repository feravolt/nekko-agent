import { describe, expect, it, vi } from 'vitest';
import english from '../../../../crates/nekko-automation/src/digest-en.txt?raw';
import { WHAT_I_DID_PERIODS, summaryForDisplay, summaryTitle, whatIDidTask } from './whatIDid.js';
import { strategySubagent, strategySummary } from './components/agent-console/TurnStrategyRow.js';
import { fmtElapsed } from './components/agent-console/ActivityGroup.js';
import type { TurnStrategy } from '@nekko-agent/shared';

vi.mock('./russian.js', async (importOriginal) => ({
  ...await importOriginal<typeof import('./russian.js')>(), russian: true,
}));

describe('Russian summaries and live strategy', () => {
  it('uses Russian for all four schedules and preserves user-defined names', () => {
    expect(WHAT_I_DID_PERIODS).toHaveLength(4);
    for (const { id, span } of WHAT_I_DID_PERIODS) {
      const task = whatIDidTask(id);
      expect(task.title).toMatch(/^Итоги /);
      expect(task.prompt).toContain('Подведи итоги за ' + span);
      expect(task.prompt).not.toMatch(/[a-z]/i);
    }
    expect(summaryTitle('То, что я сделал сегодня · Dec 26')).toBe('Итоги дня · 26.12');
    expect(summaryTitle('My chat · Dec 26')).toBe('My chat · Dec 26');
  });
  it('recognises only complete stock summaries and keeps activity content intact', () => {
    const prompt = english.trim().replace('{period}', 'the last 24 hours');
    const data = '\n\nActivity from Fri Dec 25 12:40 to Sat Dec 26 12:40 (local time): 1 chat you worked in, 0 automation runs.\n\n## Chats you worked in\n\n### New chat (new)\nAsked: Read README';
    const view = summaryForDisplay(prompt + data);
    expect(view?.label).toBe('Подведи итоги за последние сутки');
    expect(view?.text).toContain('### Новый чат\nЗапрос: Read README');
    expect(view?.text).toContain('с 25.12 12:40 по 26.12 12:40');
    expect(summaryForDisplay(prompt + ' Custom.' + data)).toBeUndefined();
    expect(summaryForDisplay(prompt + '\n\nPersonal note')).toBeUndefined();
  });
  it('localizes the status without changing the selected model ID', () => {
    const s = { tools: 'list', orchestration: 'direct', modelId: 'neo/Model', subagentsDeferred: true } as TurnStrategy;
    expect(strategySummary(s)).toEqual(['Инструменты', 'neo/Model']);
    expect(strategySubagent(s)).toBe('Выбор при передаче задачи');
    expect(fmtElapsed(147000)).toBe('2 мин 27 с');
  });
});
