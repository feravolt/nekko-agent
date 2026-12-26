import { useEffect, useState } from 'react';
import { russian } from '../../russian.js';

type Entry = { id: string; name: string; decision?: boolean };
declare global {
  interface Window {
    localApi?: {
      helpers(): Promise<Entry[]>;
      copy(id: string, decision: boolean): Promise<void>;
    };
  }
}

export function LocalKeys({ active }: { active: boolean }) {
  const [items, setItems] = useState<Entry[]>([]);
  const [message, setMessage] = useState('');
  const [open, setOpen] = useState(false);
  const api = window.localApi;
  useEffect(() => {
    if (!api || !open) return;
    let live = true;
    setMessage('');
    void Promise.all([window.nekko.engineModels(), api.helpers()]).then(([models, helpers]) => {
      if (live) setItems([...models.map(({ id, name }) => ({ id, name })), ...helpers]);
    }).catch(e => { if (live) setMessage(e.message); });
    return () => { live = false; };
  }, [open, api]);
  if (!api) return null;
  return <details onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer text-sm font-medium">{russian ? 'Ключи отдельных моделей' : 'Per-model API keys'}</summary>
    <p className="my-2 text-xs text-ink-soft">{russian
      ? 'Укажите в запросе точный идентификатор модели и передайте ключ в заголовке Authorization по схеме Bearer. Смена общего ключа отзовёт все выданные ключи.'
      : 'Send the exact model ID and a Bearer token. Replacing the server key revokes all model keys.'}</p>
    {!active && <p className="text-xs text-ink-soft">{russian ? 'Сначала задайте общий ключ сервера.' : 'Set a server key first.'}</p>}
    <ul className="max-h-64 overflow-y-auto">
      {items.map(item => <li key={(item.decision ? 'd' : 'm') + item.id} className="flex min-w-0 items-center gap-2 py-2">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm" title={item.name}>{item.name}</p>
          <code className="break-all text-xs text-ink-soft">{item.id}</code>
        </div>
        <button type="button" className="btn btn-ghost shrink-0 text-xs" disabled={!active} onClick={() => {
          void api.copy(item.id, !!item.decision).then(() => setMessage((russian ? 'Ключ скопирован для ' : 'Key copied for ') + item.name))
            .catch(e => setMessage(e.message));
        }}>{russian ? 'Копировать ключ' : 'Copy key'}</button>
      </li>)}
    </ul>
    <p className="break-words text-xs text-ink-soft" role="status">{message}</p>
  </details>;
}
