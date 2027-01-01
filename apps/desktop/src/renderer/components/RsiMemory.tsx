import React, { useEffect, useState } from 'react';
import { mergeNotes, type Note } from '../../atomic/rsi.js';
import { BrainCircuitIcon } from '../gentleface-icons.js';
import { useStore } from '../store.js';

export type Summary = { used: string[]; added: string[]; updated: string[] };
type Entry = { chat: string; answer: string; data: Summary };
export const memoryKey = (profile: string, project?: string | null) =>
  'nekko.atomic.rsi.v1.' + profile + '.' + (project ? 'project.' + project : 'all');
export const enabled = (key: string) => localStorage.getItem(key + '.enabled') !== 'false';
export const write = (key: string, value: unknown) => localStorage.setItem(key, JSON.stringify(value));
export function readNotes(key: string): Note[] {
  try { return mergeNotes([], JSON.parse(localStorage.getItem(key) ?? '[]').reverse()); }
  catch { return []; }
}
export function readTurns(key: string): Entry[] {
  try {
    const rows = JSON.parse(localStorage.getItem(key + '.turns') ?? '[]');
    if (Array.isArray(rows)) return rows.filter(row => row?.answer && row.chat &&
      [row.data?.used, row.data?.added, row.data?.updated].every(a => Array.isArray(a) && a.every(v => typeof v === 'string')));
  } catch { /* An unreadable report must not interrupt the conversation. */ }
  return [];
}

export function RsiMark({ data }: { data?: Summary }) {
  if (!data) return null;
  const actions = [['Вспомнила', data.used], ['Запомнила', data.added], ['Уточнила', data.updated]] as const;
  const groups = actions.filter(([, lines]) => lines.length);
  if (!groups.length) return null;
  return <details className="msg-ai text-xs text-ink-soft" data-rsi-summary>
    <summary className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg py-1 transition-colors hover:text-ink">
      <BrainCircuitIcon className="size-3.5" />
      {groups.map(([title, lines], i) => (i ? title.toLowerCase() : title) + (lines.length > 1 ? ' ' + lines.length : '')).join(' · ')}
    </summary>
    <div className="space-y-2 py-1 pl-5">
      {groups.map(([title, lines]) => <div key={title}>
        {groups.length > 1 && <span className="font-medium">{title}</span>}
        {lines.map((text, i) => <p className="break-words" key={i}>{text}</p>)}
      </div>)}
    </div>
  </details>;
}

// Controls live alongside the other memories, independent of the swarm.
export function RsiMemory({ project }: { project: boolean }) {
  const workspace = useStore(s => s.activeWorkspaceId);
  const [profile, setProfile] = useState('');
  const [, refresh] = useState(0);
  useEffect(() => {
    if (!window.nekkoChrome?.atomic || !window.nekko.profilesList) return;
    let live = true;
    void window.nekko.profilesList().then(p => { if (live) setProfile(p.activeProfileId || 'default'); }).catch(() => {});
    return () => { live = false; };
  }, []);
  if (!profile || (project && !workspace)) return null;
  const key = memoryKey(profile, project ? workspace : null);
  const notes = readNotes(key);
  async function change(next?: Note[]) {
    if (next) {
      const removed = notes.find(n => !next.some(x => x.key === n.key));
      try {
        await window.nekkoChrome?.atomic?.experience?.({action:'forget',scope:key,key:next.length ? removed?.key : undefined});
      } catch {
        window.alert('Не удалось удалить запись из журнала опыта. Повторите попытку.');
        return;
      }
      write(key, next.length ? readNotes(key).filter(n => n.key !== removed?.key) : []);
      localStorage.removeItem(key + '.turns');
    } else write(key + '.enabled', !enabled(key));
    refresh(n => n + 1);
    window.dispatchEvent(new CustomEvent('nekko:rsi-change', {detail: key}));
  }
  return <details key={key} className="mb-2 text-xs text-ink-soft">
    <summary className="cursor-pointer py-2 font-medium text-ink">Память RSI · {notes.length}</summary>
    <label className="flex items-center gap-2"><input type="checkbox" checked={enabled(key)} onChange={() => change()} />Запоминать выводы</label>
    <p className="my-2">Заметки хранятся на ПК без шифрования. Kilo получает из памяти только общие правила. Ответы могут содержать сведения из заметок.</p>
    {notes.map(note => <div key={note.key} className="flex items-start justify-between gap-2 py-1">
      <span className="min-w-0 break-words">{note.text}</span>
      <button type="button" className="text-accent" onClick={() => change(notes.filter(n => n.key !== note.key))}>Удалить</button>
    </div>)}
    <button type="button" className="mt-2 text-accent" onClick={() => {
      if (window.confirm('Удалить заметки RSI и отметки в чатах этого раздела?')) change([]);
    }}>Очистить память RSI</button>
  </details>;
}
