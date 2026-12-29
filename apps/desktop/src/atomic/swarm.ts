import type { PeerBridge, PeerJob } from './bridge.js';
import { localModelName, assignedRoles } from './dispatch.js';
import { kiloAgents } from './kilo.js';
import { cloudRules, localAdvice, relevantNotes, type Note } from './rsi.js';

export type Worker = {
  role: number;
  label: string;
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled';
  answer: string;
  replaced?: string[];
};
export const roles = ['Аналитик', 'Исполнитель', 'Рецензент', 'Исследователь', 'Тестировщик'];

function failureMessage(error: unknown) {
  const detail = String(error);
  if (/HTTP 429\b/.test(detail)) return 'Слишком много запросов. Попробуйте позже.';
  if (/timeout|timed out/i.test(detail)) return 'Модель не успела ответить.';
  if (/HTTP 5\d\d\b/.test(detail)) return 'Сервис временно недоступен.';
  for (const message of [
    'Модель не вернула текст.', 'Сервис прервал ответ модели.', 'Слишком длинный ответ модели.',
    'Режим приватности чата не разрешает этот запрос.', 'Kilo Free отключён.',
    'Подключите Muse Glimmer в библиотеке моделей.',
  ]) if (detail.endsWith(message)) return message;
  return 'Не удалось получить ответ модели.';
}

export async function swarm(
  bridge: PeerBridge, sessionId: string, cloud: boolean, selected: number[], question: string,
  notes: Note[], signal: AbortSignal, report: (rows: Worker[]) => void,
  recalled?: Note[],
  options?: { auto: boolean; localModel?: string; onRoute: (automatic: boolean) => void },
) {
  let assigned = selected;
  let reserves: number[] = [];
  if (options?.auto && selected.length > 1) {
    signal.throwIfAborted();
    const id = crypto.randomUUID();
    const stop = () => bridge.cancel(id);
    signal.addEventListener('abort', stop, { once: true });
    try {
      const answer = await bridge.run({
        id, sessionId, role: 0, kind: 'route', candidates: selected, input: question.slice(0, 4096),
      }, () => {});
      signal.throwIfAborted();
      const ranked = assignedRoles(answer, selected, selected.length);
      if (ranked.length) {
        assigned = ranked.slice(0, 3);
        reserves = ranked.slice(3);
      }
    } catch {
      signal.throwIfAborted();
      // A missing decision model preserves the user's manual roster.
    } finally {
      signal.removeEventListener('abort', stop);
    }
    options.onRoute(assigned !== selected);
  }
  const participant = (role: number): Worker => ({
    role, label: roles[role] + ' · ' + (cloud ? kiloAgents[role].name : localModelName(options?.localModel ?? '') ?? 'На ПК'),
    status: 'queued', answer: '',
  });
  const workers = assigned.map(participant);
  const publish = () => report(workers.map(row => ({ ...row })));
  publish();
  async function run(worker: Worker) {
    if (signal.aborted) { worker.status = 'cancelled'; publish(); return; }
    const job: PeerJob = {
      id: crypto.randomUUID(), sessionId, role: worker.role, kind: cloud ? 'cloud' : 'local',
      ...(!cloud && options?.localModel ? {localModel: options.localModel} : {}),
      input: cloud ? question : [localAdvice(recalled ?? relevantNotes(notes, question)), question].filter(Boolean).join('\n\n'),
      rules: cloud ? cloudRules(notes, question) : [],
    };
    const cancel = () => bridge.cancel(job.id);
    signal.addEventListener('abort', cancel, { once:true });
    worker.status = 'running';
    publish();
    try {
      worker.answer = await bridge.run(job, token => {
        if (signal.aborted) return;
        worker.answer += token;
        publish();
      });
      if (!worker.answer.trim()) throw new Error('Модель не вернула текст.');
      worker.status = signal.aborted ? 'cancelled' : 'done';
    } catch (e) {
      worker.status = signal.aborted ? 'cancelled' : 'failed';
      worker.answer = signal.aborted ? '' : failureMessage(e);
    } finally {
      signal.removeEventListener('abort', cancel);
      publish();
    }
  }
  // Each failed slot can draw only from the remaining checked roles, in Laya's order.
  async function fill(worker: Worker) {
    await run(worker);
    while (worker.status === 'failed' && !signal.aborted) {
      const role = reserves.shift();
      if (role === undefined) return;
      const replaced = [...(worker.replaced ?? []), cloud ? kiloAgents[worker.role].name : roles[worker.role]];
      Object.assign(worker, participant(role), { replaced });
      await run(worker);
    }
  }
  if (cloud) await Promise.all(workers.map(fill));
  else for (const worker of workers) await fill(worker);
  signal.throwIfAborted();
  const answers = workers.filter(w => w.status === 'done').map(w => ({role:kiloAgents[w.role].role, answer:w.answer.slice(0,2600)}));
  if (!answers.length) throw new Error('Никто из участников Роя не ответил. Запрос сохранён в поле ввода.');
  return answers;
}
