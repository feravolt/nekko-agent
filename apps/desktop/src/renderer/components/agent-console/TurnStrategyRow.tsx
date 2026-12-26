import { russian } from '../../russian.js';
import { useId, useState } from 'react';
import { FUSION_STRATEGIES, type TurnStrategy } from '@nekko-agent/shared';
import { BrainGearIcon, GfIcon } from '../../gentleface-icons.js';
import { useStore } from '../../store.js';

const tools: Record<TurnStrategy['tools'], string> = russian ? { code: 'Работа с кодом', list: 'Инструменты', none: 'Без инструментов', 'claude-code': 'Claude Code', 'acp-agent': 'Внешний агент' } : { code: 'Code mode', list: 'Tool list', none: 'No tools', 'claude-code': 'Claude Code', 'acp-agent': 'Agent app' };
const orchestra = russian ? { direct: 'Напрямую', coordinator: 'Координатор', worker: 'Исполнитель', external: 'Управляет Claude Code' } : { direct: 'Direct', coordinator: 'Orchestration', worker: 'Worker', external: 'Managed by Claude Code' };
const reasons = russian ? {
  'not-needed': 'не требуется', requested: 'по запросу', separable: 'независимые задачи', unavailable: 'недоступно', off: 'отключено',
} : {
  'not-needed': 'not needed',
  requested: 'requested',
  separable: 'independent work',
  unavailable: 'unavailable here',
  off: 'off',
};
const quality = russian ? { cheap: 'Экономия', normal: 'Баланс', quality: 'Качество' } : { cheap: 'Cheap', normal: 'Normal', quality: 'Quality' };
const effort: Record<string, string> = russian ? { low: 'Низкая', medium: 'Средняя', normal: 'Обычная', high: 'Высокая', xhigh: 'Очень высокая', max: 'Максимальная' } : { low: 'Low', medium: 'Medium', normal: 'Normal', high: 'High', xhigh: 'Extra high', max: 'Max' };
const execution = russian ? { sandbox: 'Песочница', worktree: 'Рабочее дерево', unified: 'Папка' } : { sandbox: 'Sandbox', worktree: 'Worktree', unified: 'Folder' };

/** The collapsed line: approach and model. The sub-agent model follows behind its glyph. */
export function strategySummary(s: TurnStrategy): string[] {
  const parts = [s.orchestration === 'external' || s.orchestration === 'direct' ? tools[s.tools] : `${tools[s.tools]} · ${orchestra[s.orchestration]}`];
  if (s.modelId) parts.push(`${s.route ? (s.route.fusion ? 'Fusion → ' : (russian ? 'Авто → ' : 'Auto → ')) : ''}${s.modelId}`);
  return parts;
}

/** The planned sub-agent model, or '' when the turn cannot delegate. */
export function strategySubagent(s: TurnStrategy): string {
  return s.subagentModelId || (s.subagentsDeferred ? (russian ? 'Выбор при передаче задачи' : 'at delegation') : '');
}

/** The expanded metrics, label then value, only those the turn recorded. */
export function strategyMetrics(s: TurnStrategy, providerLabel?: string): [string, string, string?][] {
  const rows: [string, string, string?][] = [];
  const count = s.toolCount === undefined ? '' : ` · ${s.toolCount}${s.codeTools ? russian ? ` + ${s.codeTools} в коде` : ` + ${s.codeTools} in code` : ''}`;
  rows.push(['Tools', tools[s.tools] + count]);
  rows.push(['Role', (s.orchestration === 'external' && s.tools === 'acp-agent' ? (russian ? 'Управляет внешний агент' : 'Managed by the agent app') : orchestra[s.orchestration]) + (s.reason ? ` · ${reasons[s.reason]}` : '')]);
  if (s.route) {
    const r = s.route;
    const fusion = r.fusion && FUSION_STRATEGIES.find((f) => f.id === r.fusion)?.label;
    const parts = [fusion ?? quality[r.quality], russian ? (r.complex ? 'сложный запрос' : 'простой запрос') : r.complex ? 'complex' : 'quick', ...(r.switched ? [russian ? 'провайдер сменился' : 'switched provider'] : [])];
    rows.push(['Fusion', parts.join(' · '), r.reason]);
  }
  if (s.modelId) rows.push(['Model', s.modelId]);
  if (providerLabel ?? s.providerId) rows.push(['Provider', (providerLabel ?? s.providerId)!]);
  if (s.subagentModelId || s.subagentsDeferred) rows.push(['Sub-agents', s.subagentModelId || (russian ? 'При передаче задачи' : 'At delegation')]);
  if (s.effort) rows.push(['Effort', effort[s.effort] ?? s.effort]);
  if (s.execution) rows.push(['Runs in', execution[s.execution]]);
  if (russian) {
    const labels: Record<string, string> = {
      Tools: 'Инструменты', Role: 'Роль', Model: 'Модель', Provider: 'Провайдер', 'Sub-agents': 'Субагенты',
      Effort: 'Глубина рассуждений', 'Runs in': 'Среда запуска',
    };
    for (const row of rows) row[0] = labels[row[0]] ?? row[0];
  }
  return rows;
}

/** The admitted strategy for a turn: one line, the metrics behind a tap. */
export function TurnStrategyRow({ strategy }: { strategy: TurnStrategy }) {
  const [open, setOpen] = useState(false);
  const detailId = useId();
  const providerLabel = useStore((s) => s.providers.find((p) => p.id === strategy.providerId)?.label);
  const summary = strategySummary(strategy).join(' · ');
  const sub = strategySubagent(strategy);
  return (
    <section aria-label="Strategy" data-turn-strategy className="py-1 text-2xs text-ink-faint">
      <button
        type="button"
        className="group flex w-full min-w-0 items-center gap-1.5 rounded-md py-0.5 text-left transition-colors duration-[var(--dur-fast)] hover:text-ink-soft focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={detailId}
        title={open ? undefined : sub ? russian ? `${summary} · Субагенты — ${sub}` : `${summary} · sub-agents: ${sub}` : summary}
      >
        <BrainGearIcon className="h-3.5 w-3.5 shrink-0 text-ink-soft" />
        <span className="min-w-0 truncate" data-strategy-summary>
          {summary}
          {sub && <> · <GfIcon name="bots" still className="inline-block h-3 w-3 align-[-2px]" /> {sub}</>}
        </span>
        <span aria-hidden className={`shrink-0 transition-transform duration-[var(--dur-med)] ${open ? 'rotate-90' : ''}`}>›</span>
      </button>
      <div id={detailId} hidden={!open}>
        {open && (
          <dl className="fade-in m-0 mt-1 grid grid-cols-[auto_1fr] gap-x-5 gap-y-0.5 pl-5 [overflow-wrap:anywhere]" data-strategy-metrics>
            {strategyMetrics(strategy, providerLabel).map(([label, value, tip]) => (
              <div key={label} className="contents">
                <dt className="text-ink-faint">{label}</dt>
                <dd className="m-0 tabular-nums text-ink-soft" title={tip}>{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </section>
  );
}
