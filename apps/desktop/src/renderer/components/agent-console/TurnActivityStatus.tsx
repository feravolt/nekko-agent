import { russian } from '../../russian.js';
import { shortLiveStatus } from '@nekko-agent/shared';
import type { LiveRun } from '../../liveRuns.js';
import { isRunningTool } from './toolProgress.js';
import { fmtElapsed } from './ActivityGroup.js';
import { NEKKO_WORKER, workingLine, type Worker } from './workingVerbs.js';

/** Report observed state, not a guess that a quiet provider is hung. */
export function turnActivityLabel(run: LiveRun, pendingCallId?: string, backgroundTasks = 0, who: Worker = { worker: NEKKO_WORKER, verb: 'working' }): string {
  if (pendingCallId) return russian ? 'Жду Вашего подтверждения' : 'Waiting for your approval';
  if (shortLiveStatus(run.activity) === 'Paused') return russian ? 'Жду, когда компьютер освободится' : 'Paused until this computer is free';
  if (run.retrying) return russian ? 'Ожидание повторного запроса к модели' : 'Waiting to retry the model';
  const items = run.blocks.flatMap(block => block.kind === 'activity' ? block.items : []);
  const running = items.filter(item => isRunningTool(item));
  if (running.length) return russian ? `Активных инструментов — ${running.length}` : `Running ${running.length} tool${running.length === 1 ? '' : 's'}`;
  if (run.reasoningStartedAt || run.phase === 'thinking') return russian ? 'Обдумываю ответ' : 'Thinking';
  if (run.generation) return russian ? `${who.worker} отвечает` : `${who.worker} is responding`;
  // Claude Code holds its turn open, saying nothing, while work it started runs on.
  // After a tool the model still owes an answer, so that wait stays a model wait.
  if (backgroundTasks > 0 && run.blocks[run.blocks.length - 1]?.kind !== 'activity') return russian ? `Ожидание фоновых задач — ${backgroundTasks}` : `Waiting on ${backgroundTasks} background ${backgroundTasks === 1 ? 'task' : 'tasks'}`;
  if (run.phase === 'launching') return russian ? 'Запускаю Claude Code' : 'Starting Claude Code';
  if (run.phase === 'hooks') return russian ? 'Выполняю обработчики сеанса' : 'Running session hooks';
  // The answer is written; Claude Code reports the turn done a second or more later.
  if (run.phase === 'finishing') return russian ? 'Завершаю работу' : 'Finishing up';
  return run.tools.length ? russian ? `Инструменты завершили работу · ${workingLine(who)}` : `Tools finished · ${workingLine(who)}` : workingLine(who);
}

/** "Last activity 4m ago" once a wait has been silent for a minute; a running tool or a thought has its own clock. */
export function quietFor(label: string, heardAt: number | undefined, now: number): string {
  const quiet = now - (heardAt ?? now);
  if (russian) return quiet < 60_000 || /^(Активных инструментов|Обдумываю|Жду)/.test(label) ? '' : `Последнее действие — ${fmtElapsed(quiet)} назад`;
  return quiet < 60_000 || /^(Running \d|Thinking|Paused|Waiting for your)/.test(label) ? '' : `Last activity ${fmtElapsed(quiet)} ago`;
}
