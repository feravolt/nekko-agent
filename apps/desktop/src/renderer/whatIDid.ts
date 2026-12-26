/**
 * What I did: summaries of a period's work, written by system automations on
 * this computer (`spec/agents/next-up-panel.md`). Each period is one recurring
 * task with `system: 'whatIDid.<period>'` and `digestMs`, so the engine
 * appends the period's chats to its prompt and writes each summary in a
 * fresh chat (`crates/nekko-automation/src/digest.rs`).
 */
import { russian } from './russian.js';
import ruPrompt from '../../../../crates/nekko-automation/src/digest-ru.txt?raw';
import enPrompt from '../../../../crates/nekko-automation/src/digest-en.txt?raw';
import type { AutomationTask, NewTask, Session } from '@nekko-agent/shared';

export type WhatIDidPeriod = 'day' | 'week' | 'month' | 'year';

const DAY = 86_400_000;

export const WHAT_I_DID_PERIODS: ReadonlyArray<{ id: WhatIDidPeriod; label: string; title: string; span: string; every: string; ms: number }> = russian ? [
  { id: 'day', label: 'День', title: 'Итоги дня', span: 'последние сутки', every: 'Каждый день', ms: DAY },
  { id: 'week', label: 'Неделя', title: 'Итоги недели', span: 'последние 7 дней', every: 'Каждую неделю', ms: 7 * DAY },
  { id: 'month', label: 'Месяц', title: 'Итоги месяца', span: 'последние 30 дней', every: 'Каждые 30 дней', ms: 30 * DAY },
  { id: 'year', label: 'Год', title: 'Итоги года', span: 'последние 365 дней', every: 'Каждый год', ms: 365 * DAY },
] : [
  { id: 'day', label: 'Today', title: 'What I did today', span: 'the last 24 hours', every: 'every day', ms: DAY },
  { id: 'week', label: 'Week', title: 'What I did this week', span: 'the last 7 days', every: 'every week', ms: 7 * DAY },
  { id: 'month', label: 'Month', title: 'What I did this month', span: 'the last 30 days', every: 'every 30 days', ms: 30 * DAY },
  { id: 'year', label: 'Year', title: 'What I did this year', span: 'the last 365 days', every: 'every year', ms: 365 * DAY },
];

const SYSTEM_PREFIX = 'whatIDid.';

export const whatIDidSystem = (p: WhatIDidPeriod) => `${SYSTEM_PREFIX}${p}`;

export function periodOf(task: Pick<AutomationTask, 'system'>): WhatIDidPeriod | undefined {
  const id = task.system?.startsWith(SYSTEM_PREFIX) ? task.system.slice(SYSTEM_PREFIX.length) : undefined;
  return WHAT_I_DID_PERIODS.find((p) => p.id === id)?.id;
}

/** The prompt a period's automation runs; the engine appends the period's activity after it. */
export function whatIDidPrompt(p: WhatIDidPeriod): string {
  const period = WHAT_I_DID_PERIODS.find((x) => x.id === p)!;
  return (russian ? ruPrompt : enPrompt).trim().replace('{period}', period.span);
}

export function whatIDidTask(p: WhatIDidPeriod): NewTask {
  const period = WHAT_I_DID_PERIODS.find((x) => x.id === p)!;
  return { title: period.title, kind: 'recurring', prompt: whatIDidPrompt(p), intervalMs: period.ms, digestMs: period.ms, system: whatIDidSystem(p) };
}

/** The period's automation, if it is set up (the newest, should there be two). */
export function findWhatIDid(tasks: AutomationTask[], p: WhatIDidPeriod): AutomationTask | undefined {
  return tasks.filter((t) => t.system === whatIDidSystem(p)).sort((a, b) => b.createdAt - a.createdAt)[0];
}

/** The newest summary in a chat: its last assistant reply with text. */
export function latestSummary(session: Pick<Session, 'messages'> | null | undefined): { text: string; at: number } | undefined {
  const messages = session?.messages ?? [];
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role === 'assistant' && m.content.trim()) return { text: m.content.trim(), at: m.createdAt };
  }
}

/** What a system automation does, in a line, for the System automations list. */
export function systemPurpose(task: Pick<AutomationTask, 'system'>): string {
  const p = periodOf(task);
  if (p) {
    const period = WHAT_I_DID_PERIODS.find((x) => x.id === p)!;
    if (russian) return `${period.every} готовит сводку по чатам за ${period.span}. Читайте её в разделе «Итоги».`;
    return `Writes What I did for ${period.span} from your chats, ${period.every}. Shown in Next up.`;
  }
  return russian ? 'Системное задание Неко.' : 'Set up by Nekko Agent.';
}

/** A file name for a saved summary: `what-i-did-today-2026-12-19.md`. */
export function summaryFileName(p: WhatIDidPeriod, at: number): string {
  const d = new Date(at);
  const day = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const title = WHAT_I_DID_PERIODS.find((x) => x.id === p)!.title.toLowerCase().replace(/\s+/g, '-');
  return `${title}-${day}.md`;
}

const previousTitles: Record<string, string> = {
  'What I did today': 'Итоги дня', 'То, что я сделал сегодня': 'Итоги дня',
  'What I did this week': 'Итоги недели', 'Что я сделал на этой неделе': 'Итоги недели',
  'What I did this month': 'Итоги месяца', 'То, что я сделал в этом месяце': 'Итоги месяца',
  'What I did this year': 'Итоги года', 'То, что я сделал в этом году': 'Итоги года',
};
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Keep the stored automation and its history intact, including custom titles. */
export function summaryTitle(title: string): string {
  if (!russian) return title;
  const [name, stamp, ...more] = title.split(' · ');
  if (more.length || !Object.hasOwn(previousTitles, name)) return title;
  if (stamp === undefined) return previousTitles[name]!;
  const date = /^([A-Z][a-z]{2}) (\d{1,2})$/.exec(stamp);
  if (!date || !months.includes(date[1])) return title;
  return `${previousTitles[name]} · ${date[2].padStart(2, '0')}.${String(months.indexOf(date[1]) + 1).padStart(2, '0')}`;
}

const englishSpans = ['the last 24 hours', 'the last 7 days', 'the last 30 days', 'the last 365 days'];
const legacyHeader = /^Activity from (\w+ \w+ \d+ \d\d:\d\d) to (\w+ \w+ \d+ \d\d:\d\d) \(local time\): (\d+) chats? you worked in, (\d+) automation runs?\.$/;
const localDate = (stamp: string) => {
  const [, month, day, time] = stamp.split(' ');
  return day.padStart(2, '0') + '.' + String(months.indexOf(month) + 1).padStart(2, '0') + ' ' + time;
};

/** A display copy only. Never replace the prompt in storage, copy, edit, or resend. */
export function summaryForDisplay(text: string) {
  if (!russian || !(text.startsWith('Подведи итоги за ') || text.startsWith('Write a short summary of what I did in '))) return;
  const split = text.indexOf('\n\n');
  if (split < 0) return;
  const prompt = text.slice(0, split);
  const index = WHAT_I_DID_PERIODS.findIndex((p, i) => whatIDidPrompt(p.id) === prompt ||
    enPrompt.trim().replace('{period}', englishSpans[i]) === prompt);
  if (index < 0) return;
  const period = WHAT_I_DID_PERIODS[index];
  const lines = text.slice(split + 2).split('\n');
  if (prompt.startsWith('Write')) {
    const header = legacyHeader.exec(lines[0]);
    if (lines[0] === '(No activity in this period.)') lines[0] = 'За этот период записей нет.';
    else if (header) lines[0] = 'Период с ' + localDate(header[1]) + ' по ' + localDate(header[2]) +
      ' (местное время). Чатов — ' + header[3] + ', запусков автоматизаций — ' + header[4] + '.';
    else return;
    for (let i = 1; i < lines.length; i++) {
      lines[i] = lines[i]
        .replace(/^## Chats you worked in$/, '## Ваши чаты')
        .replace(/^## Automations and workflows that ran$/, '## Запуски автоматизаций и сценариев')
        .replace(/^### (?:New chat|Untitled chat) \(/, '### Новый чат (')
        .replace(/^### (.*) \(new\)$/, '### $1 (новый)')
        .replace(/^### (.*) \(continued\)$/, '### $1 (продолжение)')
        .replace(/^Asked: /, 'Запрос: ').replace(/^Latest reply: /, 'Последний ответ: ')
        .replace(/^Pull requests: /, 'Запросы на слияние: ').replace(/^Sub-agents: /, 'Субагенты: ')
        .replace(/^\((\d+) more not shown, to keep this short\.\)$/, 'Пропущено записей из-за ограничения длины — $1.');
    }
  } else if (!lines[0].startsWith('Период с ') && lines[0] !== 'За этот период записей нет.') return;
  const details = lines.map(line => line === '### Новый чат (новый)' ? '### Новый чат' : line).join('\n');
  return { label: 'Подведи итоги за ' + period.span, text: whatIDidPrompt(period.id) + '\n\n' + details };
}
