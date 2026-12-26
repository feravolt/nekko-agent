import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Session } from '@nekko-agent/shared';
import { KILO, kiloAgents } from '../../atomic/kilo.js';
import { cloudAdvice, localAdvice, mergeNotes, parseReview, relevantNotes, reviewInput, semanticNotes, type Note } from '../../atomic/rsi.js';
import { roles, swarm, type Worker } from '../../atomic/swarm.js';
import { useStore } from '../store.js';

type Brain = { providerId: string; modelId: string };
type Summary = { used: string[]; added: string[]; updated: string[] };
const status = {queued:'Ожидает', running:'Отвечает', done:'Готово', failed:'Ошибка', cancelled:'Отменён'};
const empty = (): Summary => ({ used:[], added:[], updated:[] });
function readNotes(key: string): Note[] {
  try { return mergeNotes([], JSON.parse(localStorage.getItem(key) ?? '[]').reverse()); }
  catch { return []; }
}
function write(key: string, value: unknown) { localStorage.setItem(key, JSON.stringify(value)); }
function enabled(key: string) { return localStorage.getItem(key + '.enabled') !== 'false'; }
const safe = (s: Session) => !s.incognito && !s.parentSessionId && !s.home?.deviceId && !s.imported &&
  (s.privacy?.mode ?? useStore.getState().settings?.privacyMode ?? 'off') === 'off';

export function useAtomicPanel(sessionId: string, chat: Session | null, remote: boolean, primary?: () => React.ReactNode) {
  const bridge = typeof window === 'undefined' ? undefined : window.nekkoChrome?.atomic;
  const [profile, setProfile] = useState('');
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<number[]>(() => kiloAgents.map((_, i) => i));
  const [mode, setMode] = useState<'off'|'local'|'cloud'>('off');
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [summary, setSummary] = useState<Summary>(empty);
  const [revision, refresh] = useState(0);
  const active = useRef<AbortController | null>(null);
  const epoch = useRef(0);
  const reviews = useRef(new Set<string>());
  const vectors = useRef(new Map<string, number[]>());
  function stopReviews() {
    vectors.current = new Map();
    for (const id of reviews.current) bridge?.cancel(id);
    reviews.current.clear();
    setMessage('');
  }
  const menu = useRef<HTMLDivElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const [anchor, setAnchor] = useState<React.CSSProperties>({left: 12, bottom: 12});
  const privacy = useStore(s => s.settings?.privacyMode);
  const available = bridge && !remote && chat && chat.id === sessionId && safe(chat);
  const key = 'nekko.atomic.rsi.v1.' + profile + '.' + (chat?.memory === 'project' ? 'project.' + chat.workspaceId : 'all');
  const canLearn = available && profile && !chat.cloudOnly && chat.memory !== 'off' &&
    (chat.memory !== 'project' || chat.workspaceId);
  const learning = !!canLearn && enabled(key);
  const notes = open && canLearn ? readNotes(key) : [];
  const history = key + '.turns';
  function cancel() { active.current?.abort(); }
  useEffect(() => {
    const generation = ++epoch.current;
    setOpen(false); setMode('off'); setWorkers([]); setSummary(empty()); setMessage(''); setBusy(false); setProfile('');
    if (available) void window.nekko.profilesList().then(s => {
      if (generation === epoch.current) setProfile(s.activeProfileId || 'default');
    }).catch(() => {});
    return () => { ++epoch.current; cancel(); stopReviews(); };
  }, [sessionId, !!available, privacy, chat?.workspaceId, chat?.memory, chat?.cloudOnly]);
  useEffect(() => {
    if (!profile || !available || !learning) return;
    try {
      const last = JSON.parse(localStorage.getItem(history) ?? '[]').find((r: {chat:string}) => r.chat === sessionId);
      setSummary(last?.data ?? empty());
    } catch { setSummary(empty()); }
  }, [history, sessionId, learning]);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && !popup.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    const position = () => {
      const rect = menu.current?.getBoundingClientRect();
      if (!rect) return;
      const width = Math.min(352, innerWidth - 24);
      const left = Math.max(12, Math.min(innerWidth - width - 12, rect.left));
      const above = Math.min(innerHeight - 24, rect.top - 20);
      const below = Math.min(innerHeight - 24, innerHeight - rect.bottom - 20);
      setAnchor(above >= below
        ? { left, width, bottom: Math.max(12, innerHeight - rect.top + 8), maxHeight: above }
        : { left, width, top: Math.max(12, rect.bottom + 8), maxHeight: below });
    };
    position();
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', escape);
    window.addEventListener('resize', position);
    window.addEventListener('scroll', position, true);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', position, true);
    };
  }, [open]);

  async function prepare(brain: Brain, question: string, plain: boolean) {
    if (!available || !chat || !bridge || ![KILO,'nekko-engine'].includes(brain.providerId) || !plain || !question.trim()) return;
    if (active.current) throw new Error('Дождитесь ответа Роя или остановите его.');
    const generation = epoch.current;
    const local = brain.providerId === 'nekko-engine';
    const records = learning ? readNotes(key) : [];
    const cache = vectors.current;
    const relevant = local && records.length ? await semanticNotes(records, question, cache, async texts => {
      if (cache !== vectors.current) throw Error('Чат изменился.');
      const id = crypto.randomUUID();
      reviews.current.add(id);
      try {
        return JSON.parse(await bridge.run({ id, sessionId, kind:'embed', role:0, input:JSON.stringify(texts) }, () => {}));
      } finally { reviews.current.delete(id); }
    }) : relevantNotes(records, question);
    if (epoch.current !== generation || cache !== vectors.current) throw Error('Чат изменился.');
    const advice = local ? localAdvice(relevant) : cloudAdvice(records, question);
    const used = local ? relevant.map(n => n.text) : advice.split('\n').filter(Boolean);
    const previous = [...chat.messages].reverse().find(m => m.role === 'assistant');
    let candidates: {role:string; answer:string}[] = [];
    if (mode !== 'off' && !selected.length) throw new Error('Выберите хотя бы одного участника Роя.');
    if (mode !== 'off') {
      if ((mode === 'cloud' && chat.offline) || (mode === 'local' && chat.cloudOnly)) throw new Error('Проверьте режим сети чата.');
      if (!local && mode === 'local') throw new Error('Локальный Рой доступен с локальной основной моделью.');
      const controller = new AbortController();
      active.current = controller;
      setBusy(true); setOpen(false); setMessage('');
      try {
        candidates = await swarm(bridge, sessionId, mode === 'cloud', selected, question, records, controller.signal, setWorkers, relevant);
      } finally {
        active.current = null;
        setBusy(false);
      }
    } else setWorkers([]);
    if (epoch.current !== generation) throw new Error('Чат изменился.');
    const brief = candidates.length ? JSON.stringify(candidates) : '';
    const body = [advice, brief && 'Предложения участников роя в JSON. Проверьте их перед ответом.\n' + brief].filter(Boolean).join('\n');
    setSummary({ ...empty(), used });
    async function review() {
      if (!learning || epoch.current !== generation || !enabled(key)) return;
      const id = crypto.randomUUID();
      reviews.current.add(id);
      try {
        const current = await window.nekko.getSession(sessionId, {pictures:'refs'});
        if (!current || !safe(current) || current.cloudOnly || current.memory === 'off' || current.turnFailure) return;
        const last = [...current.messages].reverse().find(m => m.role === 'assistant' && m.content);
        if (!last || last.id === previous?.id) return;
        const data = reviewInput(question, last.content, previous?.content ?? '', brief);
        if (!data || epoch.current !== generation || !reviews.current.has(id)) return;
        setMessage('Swift анализирует ответ…');
        const raw = await bridge!.run({id, sessionId, kind:'review', role:0, input:JSON.stringify({...data, existing: relevant})}, () => {});
        if (epoch.current !== generation || !enabled(key) || !reviews.current.has(id)) return;
        const currentNotes = readNotes(key);
        const next = mergeNotes(currentNotes, parseReview(raw, question));
        const change = { ...empty(), used };
        for (const note of next) {
          const old = currentNotes.find(n => note.key === n.key);
          if (!old) change.added.push(note.text);
          else if (old.text !== note.text) change.updated.push(note.text);
        }
        write(key, next);
        const turns = JSON.parse(localStorage.getItem(history) ?? '[]');
        write(history, [{chat:sessionId, answer:last.id, data:change}, ...turns].slice(0,120));
        setSummary(change); setMessage(''); refresh(n => n+1);
      } catch {
        if (reviews.current.has(id) && epoch.current === generation) setMessage('RSI не удалось обновить память. Проверьте доступность Swift.');
      } finally { reviews.current.delete(id); }
    }
    return { context: body ? {...brain, body} : undefined, review };
  }

  const control = available && <div ref={menu} className="relative flex shrink-0 items-center gap-1" data-atomic-controls>
    <button type="button" className="ctl-menu lifted-chip whitespace-nowrap" aria-expanded={open} onClick={() => setOpen(!open)}>
      Рой{mode === 'off' ? '' : ' · ' + selected.length}
    </button>
    {busy && <button type="button" className="ctl-menu lifted-chip" aria-label="Остановить рой" onClick={cancel}>Стоп</button>}
    {open && createPortal(<div ref={popup} data-atomic-panel style={anchor}
      className="fixed z-[200] overflow-y-auto overscroll-contain rounded-xl bg-surface p-3 text-sm text-ink shadow-xl"
      onKeyDown={e => { e.stopPropagation(); if (e.key === 'Escape') setOpen(false); }}>
      {primary?.()}
      <label className="block">Участники роя
        <select className="quiet-field mt-1 w-full" value={mode} disabled={busy} onChange={e => setMode(e.target.value as typeof mode)}>
          <option value="off">Выключен</option>
          {!chat.cloudOnly && <option value="local">Локально · Swift по очереди</option>}
          {!chat.offline && <option value="cloud">Kilo Free · параллельно</option>}
        </select>
      </label>
      {mode !== 'off' && kiloAgents.map((a,i) => <label className="mt-1 flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 hover:bg-surface-2" key={a.id}>
        <input className="shrink-0 accent-accent" type="checkbox" checked={selected.includes(i)} disabled={busy} onChange={e => setSelected(e.target.checked ? [...selected,i].sort((a,b) => a-b) : selected.filter(n => n !== i))}/>
        {mode === 'local' ? roles[i] : <span className="min-w-0 break-words leading-snug">
          {a.name}<span className="block text-2xs text-ink-soft">{roles[i]} · {a.score != null
            ? 'AA Intelligence Index ' + a.score.toFixed(1).replace('.', ',')
            : a.hle != null ? 'HLE ' + (a.hle * 100).toFixed(1).replace('.', ',') + '%' : 'Без оценки AA и HLE'}</span>
        </span>}
      </label>)}
      {mode === 'cloud' && <p className="mt-2 text-xs text-ink-soft">Kilo получит вопрос, основные правила и общие рекомендации RSI без файлов и истории. Провайдеры могут использовать его для обучения.</p>}
      {canLearn && <details className="mt-3" data-version={revision}><summary>Память RSI · {notes.length}</summary>
        <label className="my-2 flex gap-2"><input type="checkbox" checked={learning} onChange={e => {
          stopReviews(); write(key+'.enabled',e.target.checked); refresh(n => n+1);
        }}/>Анализировать ответы локально</label>
        <p className="text-xs text-ink-soft">Swift сохраняет выводы на этом ПК без шифрования. RSI передаёт в Kilo только общие правила. Локальная модель может повторить сведения из памяти в ответе или рассуждении. Они сохраняются в чате.</p>
        {notes.map(note => <div className="mt-2 flex items-start justify-between gap-2" key={note.key}>{note.text}
          <button className="btn btn-ghost text-xs" onClick={() => {
            stopReviews(); write(key, notes.filter(n => n.key !== note.key)); localStorage.removeItem(history); setSummary(empty()); refresh(n=>n+1);
          }}>Удалить</button></div>)}
        <button className="btn btn-ghost mt-2 text-xs" onClick={() => {
          if (!window.confirm('Очистить память RSI и сводки этого профиля?')) return;
          stopReviews(); localStorage.removeItem(key); localStorage.removeItem(history); setSummary(empty()); refresh(n=>n+1);
        }}>Очистить память</button>
      </details>}
    </div>, document.body)}
  </div>;
  const activity = available && workers.length > 0 && <details className="min-w-0 max-w-full text-xs text-ink-soft" data-atomic-activity>
    <summary>Рой {workers.filter(w => w.status === 'done').length}/{workers.length}{busy ? ' · работают' : workers.some(w => w.status === 'failed') ? ' · есть ошибки' : ''}</summary>

    {workers.map(w => <details key={w.role} className="mt-2">
      <summary>{w.label} · {status[w.status]}</summary>
      <p className="max-h-44 overflow-auto whitespace-pre-wrap break-words">{w.answer || status[w.status]}</p>
    </details>)}
  </details>;
  const report = learning && (message || summary.used.length + summary.added.length + summary.updated.length > 0) &&
    <details className="min-w-0 max-w-full text-xs text-ink-soft" data-rsi-summary>
      <summary>Память · {message || [summary.used.length && 'взято ' + summary.used.length, summary.added.length && '+' + summary.added.length, summary.updated.length && 'обновлено ' + summary.updated.length].filter(Boolean).join(' · ')}</summary>
      {([['В контексте',summary.used],['Запомнила',summary.added],['Обновила',summary.updated]] as const).map(([title, lines]) =>
        lines.length > 0 && <div key={title}><strong>{title}</strong>{lines.map((v,i) => <p key={i}>{v}</p>)}</div>)}
    </details>;
  return { control, activity, report, prepare, busy, enabled: available && mode !== 'off' };
}
