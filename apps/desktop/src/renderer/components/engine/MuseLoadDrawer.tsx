import { useRef, useState } from 'react';
import type { LoadParams, LocalModel } from '@nekko-agent/shared';
import { useStore } from '../../store.js';
import { Toggle } from '../primitives/index.js';
import { tx } from '../../texts.js';

type Props = {
  providerId: string;
  model: LocalModel & { loaded: boolean };
  loadedParams?: LoadParams;
  autoloaded?: boolean;
  onToggleAutoload?: (value: boolean) => void;
  onDone: () => void;
  onClose: () => void;
};

// Match launch.py. A saved GPU layer count belongs to the old generic drawer.
export function museParams(saved?: LoadParams): LoadParams {
  const groups = saved?.museCpuFfn;
  return {
    contextTokens: Math.min(131072, Math.max(512, saved?.contextTokens ?? 131072)),
    parallelSlots: 1, speculative: false,
    kvCacheDtype: saved?.kvCacheDtype === 'q4_0' ? 'q4_0' : 'q8_0',
    museCpuFfn: groups != null && Number.isInteger(groups) && groups >= 0 && groups <= 78 ? groups : undefined,
    ttlSeconds: saved?.ttlSeconds,
  };
}

export function MuseLoadDrawer({ providerId, model, loadedParams, autoloaded, onToggleAutoload, onDone, onClose }: Props) {
  const [params, setParams] = useState(() => museParams(model.preset));
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const writes = useRef(Promise.resolve());
  const pushToast = useStore(s => s.pushToast);
  const groups = params.museCpuFfn;
  const where = (n?: number) => n == null ? 'Авто' : n === 0 ? 'Только GPU' : 'Гибрид · ' + n + ' из 78 групп FFN на ЦП';
  const cache = (p: LoadParams) => p.kvCacheDtype === 'q4_0' ? 'Q4_0' : 'Q8_0';
  const running = loadedParams && museParams(loadedParams);
  const patch = (values: Partial<LoadParams>) => {
    const next = museParams({ ...params, ...values });
    setParams(next);
    writes.current = writes.current.then(async () => {
      try {
        await window.nekko.engineSaveModelPreset(model.id, next);
        setFailed(false);
        onDone();
      } catch (error) { setFailed(true); pushToast('error', String(error)); }
    });
  };
  const load = async () => {
    setBusy(true);
    try {
      await writes.current;
      const result = await window.nekko.runtimeLoad(providerId, model.id, params);
      if (!result.ok) throw Error(result.message || tx("Couldn't load the model."));
      onDone();
      onClose();
    } catch (error) { pushToast('error', String(error)); }
    finally { setBusy(false); }
  };
  const contexts = [...new Set([4096, 8192, 16384, 32768, 65536, 131072, params.contextTokens!])].sort((a,b) => a-b);
  return <fieldset disabled={busy} data-engine-load-drawer data-muse-settings className="mt-3 grid min-w-0 gap-3 text-xs">
    <legend className="mb-2 font-semibold">Atomic Engine · Muse Glimmer</legend>
    {model.loaded && running && <p className="text-ink-soft" data-running>Загружено · {where(running.museCpuFfn)} · {cache(running)} · {running.contextTokens} токенов</p>}
    <label className="flex flex-wrap items-center justify-between gap-2">Контекст
      <select className="quiet-field" value={params.contextTokens} onChange={e => patch({contextTokens: Number(e.target.value)})}>
        {contexts.map(n => <option key={n} value={n}>{n.toLocaleString('ru-RU')} токенов</option>)}
      </select>
    </label>
    <div className="grid gap-2">
      <label className="flex flex-wrap items-center justify-between gap-2">Вычисления
        <select className="quiet-field" value={groups == null ? 'auto' : groups === 0 ? 'gpu' : 'hybrid'}
          onChange={e => patch({museCpuFfn: e.target.value === 'auto' ? undefined : e.target.value === 'gpu' ? 0 : 2})}>
          <option value="auto">Авто</option><option value="gpu">Только GPU</option><option value="hybrid">Гибрид</option>
        </select>
      </label>
      {!!groups && <label className="grid gap-1">Групп FFN на ЦП в каждом слое · {groups} из 78
        <input type="range" min={1} max={78} value={groups} onChange={e => patch({museCpuFfn: Number(e.target.value)})} />
      </label>}
      <p className="text-ink-soft">{groups == null ? 'Движок сам распределит нагрузку при загрузке.' : groups === 0
        ? 'Текст обрабатывает видеокарта. Изображения кодирует процессор.'
        : 'Процессор берёт часть вычислений каждого слоя. Это экономит видеопамять и может замедлить ответ.'}</p>
    </div>
    <div className="grid gap-2">
      <label className="flex flex-wrap items-center justify-between gap-2">Кэш глобального внимания
        <select className="quiet-field" value={params.kvCacheDtype} onChange={e => patch({kvCacheDtype: e.target.value === 'q4_0' ? 'q4_0' : 'q8_0'})}>
          <option value="q8_0">Q8_0 · рекомендуется</option><option value="q4_0">Q4_0 · экономия памяти</option>
        </select>
      </label>
      <p className="text-ink-soft">Скользящее окно использует Q8_0. {params.kvCacheDtype === 'q4_0' ? 'Q4_0 может снизить точность. ' : ''}Glimmer не поддерживает TurboQuant 4.</p>
    </div>
    <label className="flex items-center justify-between gap-2">Не выгружать при простое
      <Toggle value={params.ttlSeconds === 0} onChange={on => patch({ttlSeconds:on ? 0 : undefined})} label="Не выгружать при простое" />
    </label>
    {onToggleAutoload && <label className="flex items-center justify-between gap-2">Загружать при запуске
      <Toggle value={!!autoloaded} onChange={onToggleAutoload} label="Загружать при запуске" />
    </label>}
    <p className="text-ink-soft">{failed ? 'Не удалось сохранить настройки.' : 'Изменения применяются при следующей загрузке модели.'}</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className="btn btn-primary" onClick={load} data-load>{busy ? tx('Loading…') : model.loaded ? tx('Reload') : tx('Load model')}</button>
      <button type="button" className="btn btn-ghost" onClick={() => patch(museParams())}>По умолчанию</button>
      {failed && <button type="button" className="btn" onClick={() => patch({})}>Повторить</button>}
      <button type="button" className="btn btn-ghost" onClick={onClose}>{tx('Close')}</button>
    </div>
  </fieldset>;
}
