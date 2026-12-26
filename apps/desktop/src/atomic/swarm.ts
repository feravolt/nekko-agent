import type { PeerBridge, PeerJob } from './bridge.js';
import { kiloAgents } from './kilo.js';
import { cloudRules, localAdvice, relevantNotes, type Note } from './rsi.js';

export type Worker = {
  role: number;
  label: string;
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled';
  answer: string;
};
export const roles = ['Аналитик', 'Исполнитель', 'Рецензент', 'Исследователь', 'Тестировщик', 'Архитектор', 'Инженер'];

export async function swarm(
  bridge: PeerBridge, sessionId: string, cloud: boolean, selected: number[], question: string,
  notes: Note[], signal: AbortSignal, report: (rows: Worker[]) => void,
  recalled?: Note[],
) {
  const workers: Worker[] = selected.map(role => ({
    role, label: roles[role] + ' · ' + (cloud ? kiloAgents[role].name : 'Swift-Qwen4'),
    status: 'queued', answer: '',
  }));
  const publish = () => report(workers.map(row => ({ ...row })));
  publish();
  async function run(worker: Worker) {
    if (signal.aborted) { worker.status = 'cancelled'; publish(); return; }
    const job: PeerJob = {
      id: crypto.randomUUID(), sessionId, role: worker.role, kind: cloud ? 'cloud' : 'local',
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
      worker.status = signal.aborted ? 'cancelled' : 'done';
    } catch (e) {
      worker.status = signal.aborted ? 'cancelled' : 'failed';
      worker.answer = signal.aborted ? '' : String(e);
    } finally {
      signal.removeEventListener('abort', cancel);
      publish();
    }
  }
  if (cloud) await Promise.all(workers.map(run));
  else for (const worker of workers) await run(worker);
  signal.throwIfAborted();
  const answers = workers.filter(w => w.status === 'done').map(w => ({role:kiloAgents[w.role].role, answer:w.answer.slice(0,2600)}));
  if (!answers.length) throw new Error('Никто из участников Роя не ответил. Запрос сохранён в поле ввода.');
  return answers;
}
