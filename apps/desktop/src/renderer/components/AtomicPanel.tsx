import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Session } from '@nekko-agent/shared';
import { localModelName } from '../../atomic/dispatch.js';
import { KILO, kiloAgents } from '../../atomic/kilo.js';
import { cloudAdvice, localAdvice, mergeNotes, parseReview, relevantNotes, reviewInput, semanticNotes } from '../../atomic/rsi.js';
import { roles, swarm, type Worker } from '../../atomic/swarm.js';
import { pickerPlacement } from './agent-console/pickerPlacement.js';
import { composerMenuAnchor } from './composerMenu.js';
import { enabled, memoryKey, readNotes, readTurns, write } from './RsiMemory.js';
import { GfIcon } from '../gentleface-icons.js';
import { useStore } from '../store.js';

type Brain = { providerId: string; modelId: string };
type Summary = { used: string[]; added: string[]; updated: string[] };
const status = {queued:'Ожидает', running:'Отвечает', done:'Готово', failed:'Ошибка', cancelled:'Отменён'};
const empty = (): Summary => ({ used:[], added:[], updated:[] });
const safe = (s: Session) => !s.incognito && !s.parentSessionId && !s.home?.deviceId && !s.imported &&
  (s.privacy?.mode ?? useStore.getState().settings?.privacyMode ?? 'off') === 'off';

export function useAtomicPanel(sessionId: string, chat: Session | null, remote: boolean, modelId?: string | null) {
  const bridge = typeof window === 'undefined' ? undefined : window.nekkoChrome?.atomic;
  const [profile, setProfile] = useState('');
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<number[]>(() => kiloAgents.map((_, i) => i));
  const [mode, setMode] = useState<'off'|'local'|'cloud'>('off');
  const [automatic, setAutomatic] = useState(true);
  const [routed, setRouted] = useState<boolean | null>(null);
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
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
  const key = memoryKey(profile, chat?.memory === 'project' ? chat.workspaceId : null);
  const canLearn = available && profile && !chat.cloudOnly && chat.memory !== 'off' &&
    (chat.memory !== 'project' || chat.workspaceId);
  const learning = !!canLearn && enabled(key);
  const reports = useMemo(() => {
    const byAnswer = new Map<string, Summary>();
    if (learning) for (const row of readTurns(key)) {
      if (row.chat === sessionId && !byAnswer.has(row.answer)) byAnswer.set(row.answer, row.data);
    }
    return byAnswer;
  }, [key, learning, sessionId, revision]);
  function cancel() { active.current?.abort(); }
  useEffect(() => {
    const generation = ++epoch.current;
    setOpen(false); setMode('off'); setRouted(null); setAutomatic(true); setWorkers([]); setMessage(''); setBusy(false); setProfile('');
    if (available) void window.nekko.profilesList().then(s => {
      if (generation === epoch.current) setProfile(s.activeProfileId || 'default');
    }).catch(() => {});
    return () => { ++epoch.current; cancel(); stopReviews(); };
  }, [sessionId, !!available, privacy, chat?.workspaceId, chat?.memory, chat?.cloudOnly]);
  useEffect(() => {
    const changed = (event: Event) => {
      if ((event as CustomEvent).detail !== key) return;
      stopReviews();
      refresh(n => n + 1);
    };
    const storage = (event: StorageEvent) => {
      if (event.key === key + '.enabled' || (event.key === key + '.turns' && !event.newValue)) stopReviews();
      if (event.key?.startsWith(key + '.')) refresh(n => n + 1);
    };
    window.addEventListener('nekko:rsi-change', changed);
    window.addEventListener('storage', storage);
    return () => {
      window.removeEventListener('nekko:rsi-change', changed);
      window.removeEventListener('storage', storage);
    };
  }, [key]);
  useLayoutEffect(() => {
    if (!open) return;
    popup.current?.querySelector<HTMLButtonElement>('button[aria-pressed=true]:not(:disabled), button:not(:disabled)[data-stop-swarm]')?.focus({preventScroll:true});
    const close = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && !popup.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    const position = () => {
      if (menu.current) setAnchor(pickerPlacement(composerMenuAnchor(menu.current), innerWidth, innerHeight, 352, 112));
    };
    const resize = typeof ResizeObserver === 'function' ? new ResizeObserver(position) : null;
    if (menu.current) resize?.observe(menu.current.closest('[data-unified-composer]') ?? menu.current);
    const scroll = (e: Event) => { if (!(e.target instanceof Node && popup.current?.contains(e.target))) position(); };
    position();
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', escape);
    window.addEventListener('resize', position);
    window.addEventListener('scroll', scroll, true);
    return () => {
      resize?.disconnect();
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', escape);
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', scroll, true);
    };
  }, [open]);

  async function prepare(brain: Brain, question: string, plain: boolean) {
    if (!available || !chat || !bridge || ![KILO,'nekko-engine'].includes(brain.providerId) || !plain || !question.trim()) return;
    if (active.current) throw new Error('Дождитесь ответа Роя или остановите его.');
    const generation = epoch.current;
    const local = brain.providerId === 'nekko-engine';
    const records = learning ? readNotes(key) : [];
    const cache = vectors.current;
    const lookup = local && learning && /^\/опыт\s+/iu.test(question.trim());
    const query = lookup ? question.trim().replace(/^\/опыт\s+/iu, '') : question;
    const relevant = lookup ? [] : local && records.length ? await semanticNotes(records, question, cache, async texts => {
      if (cache !== vectors.current) throw Error('Чат изменился.');
      const id = crypto.randomUUID();
      reviews.current.add(id);
      try {
        return JSON.parse(await bridge.run({ id, sessionId, kind:'embed', role:0, input:JSON.stringify(texts) }, () => {}));
      } finally { reviews.current.delete(id); }
    }) : relevantNotes(records, question);
    if (epoch.current !== generation || cache !== vectors.current) throw Error('Чат изменился.');
    const methods = local && (lookup || relevant.some(n => n.kind === 'solution'))
      ? await bridge.experience?.({action:'recall', scope:key, sessionId, query:lookup ? query : undefined}).catch(() => []) ?? [] : [];
    if (lookup && !methods.length) throw Error('Такого проверенного навыка пока нет.');
    if (lookup) relevant.splice(0,relevant.length,...methods);
    if (epoch.current !== generation || (learning && !enabled(key))) throw Error('Настройки памяти изменились.');
    const usable = relevant.filter(n => !methods.some(m => m.kind === 'mistake' && m.key === n.key && m.text === n.text));
    const practiced = usable.filter(n => methods.some(m => m.kind === 'solution' && m.key === n.key && m.text === n.text));
    const advice = local ? localAdvice(usable.map(n => practiced.includes(n)
      ? {...n, text:'Повторяемый способ. Перепроверьте применимость. ' + n.text} : n)) : cloudAdvice(records, question);
    const used = local ? usable.map(n => n.text) : advice.split('\n').filter(Boolean);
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
        setWorkers([]);
        setRouted(null);
        candidates = await swarm(bridge, sessionId, mode === 'cloud', selected, question, records, controller.signal, setWorkers, usable, {
          auto: automatic && !chat.cloudOnly, localModel: local ? brain.modelId : undefined, onRoute: setRouted,
        });
      } finally {
        active.current = null;
        setBusy(false);
      }
    } else setWorkers([]);
    if (epoch.current !== generation) throw new Error('Чат изменился.');
    const brief = candidates.length ? JSON.stringify(candidates) : '';
    const body = [advice, brief && 'Предложения участников роя в JSON. Проверьте их перед ответом.\n' + brief].filter(Boolean).join('\n');
    setMessage('');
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
        const raw = await bridge!.run({id, sessionId, kind:'review', role:0, localModel: local ? brain.modelId : undefined, input:JSON.stringify({...data, existing: usable})}, () => {});
        if (epoch.current !== generation || !enabled(key) || !reviews.current.has(id)) return;
        const currentNotes = readNotes(key);
        const learned = parseReview(raw, question);
        const next = mergeNotes(currentNotes, learned);
        const change = { ...empty(), used };
        for (const note of next) {
          const old = currentNotes.find(n => note.key === n.key);
          if (!old) change.added.push(note.text);
          else if (old.text !== note.text) change.updated.push(note.text);
        }
        write(key, next);
        if (local && (learned.length || practiced.length)) {
          void bridge?.experience?.({action:'observe', scope:key, sessionId, answer:last.id,
            notes: learned.filter(n => next.some(x => x.key === n.key && x.text === n.text)), used:practiced.map(n => n.key)}).catch(() => {});
        }
        if (change.used.length || change.added.length || change.updated.length) {
          const turns = readTurns(key).filter(t => t.chat !== sessionId || t.answer !== last.id);
          write(key + '.turns', [{chat:sessionId, answer:last.id, data:change}, ...turns].slice(0,120));
          refresh(n => n + 1);
        }
        setMessage('');
      } catch {
        if (reviews.current.has(id) && epoch.current === generation) setMessage('Не удалось обновить память.');
      } finally { reviews.current.delete(id); }
    }
    return { context: body ? {...brain, body} : undefined, review };
  }

  const localName = localModelName(modelId ?? '');
  const auto = automatic && !chat?.cloudOnly && selected.length > 1;
  const modes = [
    ['off', 'Выкл.'],
    ...(!chat?.cloudOnly ? [['local', 'На ПК']] : []),
    ...(!chat?.offline ? [['cloud', 'Kilo']] : []),
  ];
  const cloud = mode === 'cloud';
  const activeMode = mode !== 'off';
  const done = workers.filter(w => w.status === 'done').length;
  const progress = workers.length ? done + '/' + workers.length : '…';
  const control = available && <div ref={menu} className="relative flex shrink-0 items-center" data-atomic-controls>
    <button type="button" className="ctl-menu lifted-chip inline-flex items-center gap-1.5 whitespace-nowrap"
      aria-expanded={open} data-active={activeMode || open || undefined}
      title={busy ? 'Рой работает · ' + progress : activeMode ? (cloud ? 'Рой Kilo' : 'Локальный рой') : 'Подключить помощников'}
      onClick={() => setOpen(!open)}>
      <GfIcon name="bots" className="size-4"/><span>Рой</span>
      {activeMode && <span className="text-xs text-accent">{busy ? progress : auto ? 'авто' : selected.length}</span>}
    </button>
    {open && createPortal(<div ref={popup} data-atomic-panel style={anchor} role="region" aria-label="Настройки роя"
      className="quiet-popover fixed z-[100] overflow-y-auto overscroll-contain p-3 text-sm"
      onKeyDown={e => { e.stopPropagation(); if (e.key === 'Escape') { setOpen(false); menu.current?.querySelector('button')?.focus(); } }}>
      <div className="flex gap-1 rounded-xl bg-surface-2 p-1" role="group" aria-label="Режим роя">
        {modes.map(([value, label]) => <button key={value} type="button" data-swarm-mode={value}
          aria-pressed={value === mode} disabled={busy}
          className={'flex-1 rounded-lg px-2 py-1 text-xs font-medium transition-colors ' +
            (value === mode ? 'bg-surface text-accent shadow-sm' : 'text-ink-soft hover:text-ink')}
          onClick={() => setMode(value as typeof mode)}>{label}</button>)}
      </div>
      {!activeMode ? <p className="mt-2 text-xs text-ink-soft">Отвечает основная модель. Включите рой, чтобы сравнить несколько решений.</p> : <>
        <p className="mt-2 text-xs leading-snug text-ink-soft">{cloud
          ? 'Kilo получит вопрос и общие правила. Данные могут использоваться для обучения.'
          : localName ? localName + ' выполняет роли по очереди.' : 'Выберите Muse Glimmer основной моделью.'}</p>
        {!chat.cloudOnly && <label className="mt-2 flex cursor-pointer items-center gap-2 py-1 text-xs"
          title="Если Laya недоступна, ответят все выбранные участники.">
          <input type="checkbox" className="shrink-0 accent-accent" checked={automatic} disabled={busy || selected.length < 2}
            onChange={e => setAutomatic(e.target.checked)} />
          <span className="font-medium">Автовыбор</span>
          <span className="ml-auto text-right text-ink-soft">
            {auto && selected.length >= 3 ? 'Laya выберет троих' : selected.length === 1 ? 'Один участник' : 'Все выбранные'}
          </span>
        </label>}
        <div role="group" aria-label={cloud ? 'Модели' : 'Роли'} className="mt-1">
          {kiloAgents.map((a,i) => {
            const checked = selected.includes(i);
            const metric = a.score != null ? 'AA ' + a.score.toFixed(1).replace('.', ',')
              : a.hle != null ? 'HLE ' + (a.hle * 100).toFixed(1).replace('.', ',') + '%' : '';
            return <label key={a.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-1 py-1.5 text-xs transition-colors hover:bg-surface-2"
              title={cloud ? a.name + ' · ' + roles[i] + ' · ' + (a.score != null ? 'Artificial Analysis Intelligence Index' : 'Humanity’s Last Exam') : undefined}>
              <input className="shrink-0 accent-accent" type="checkbox" checked={checked}
                disabled={busy || (selected.length === 1 && checked)}
                onChange={e => setSelected(e.target.checked ? [...selected,i].sort((a,b) => a-b) : selected.filter(n => n !== i))}/>
              <span className="min-w-0 break-words leading-snug">{cloud ? a.name.replace(/^№\d+ /, '') : roles[i]}</span>
              {cloud && <span className="ml-auto shrink-0 text-ink-soft tabular-nums">{metric}</span>}
            </label>;
          })}
        </div>
        {busy && <button type="button" data-stop-swarm className="btn btn-ghost mt-2 w-full text-xs" onClick={cancel}>Остановить рой</button>}
      </>}
    </div>, document.body)}
  </div>;
  const activity = available && (busy || workers.length > 0) && <details className="min-w-0 max-w-full text-xs text-ink-soft" data-atomic-activity>
    <summary className="cursor-pointer py-1 transition-colors hover:text-ink">
      Рой · {workers.length ? progress : 'выбор участников'}{!busy && workers.some(w => w.status === 'failed') ? ' · есть ошибки' : ''}
    </summary>
    {routed !== null && <p className="my-1">{routed ? 'Участников выбрала Laya на ПК.' : 'Laya недоступна. Выбраны все отмеченные участники.'}</p>}
    {workers.map(w => <details key={w.role} className="mt-1">
      <summary className="cursor-pointer break-words">{w.label} · {status[w.status]}</summary>
      {w.replaced && <p className="text-ink-faint">Замена для {w.replaced.join(', ')}</p>}
      {w.answer && <p className="max-h-44 overflow-auto whitespace-pre-wrap break-words">{w.answer}</p>}
    </details>)}
  </details>;
  return { control, activity, reports, message, prepare, busy, enabled: available && activeMode };
}
