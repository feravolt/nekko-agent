import { useEffect, useState } from 'react';
import type { ProviderConfig } from '@nekko-agent/shared';
import { KILO, KILO_URL, kiloAgents, kiloSampling } from '../../atomic/kilo.js';
import { russian } from '../russian.js';

type Choice = {
  providers: ProviderConfig[];
  provider?: string | null;
  model?: string | null;
  offline?: boolean;
  cloudOnly?: boolean;
  disabled?: boolean;
  choose: (provider: string, model: string) => void;
};

export function PrimaryModel({ providers, provider, model, offline, cloudOnly, disabled, choose }: Choice) {
  const [swift, setSwift] = useState('');
  const cloud = !offline && providers.some(p => p.enabled && p.id === KILO && p.baseUrl?.replace(/\/$/, '') === KILO_URL);
  const local = !cloudOnly && providers.some(p => p.enabled && p.id === 'nekko-engine');
  useEffect(() => {
    if (!local || !window.nekko.engineModels) return;
    let alive = true;
    void window.nekko.engineModels().then(models => {
      const id = models.find(m => /(?:^|\/)Swift-Qwen4-/i.test(m.id) && !/mmproj|mtp/i.test(m.id))?.id;
      if (alive) setSwift(id ?? '');
    }).catch(() => {});
    return () => { alive = false; };
  }, [local]);
  const options = [
    ...(local && swift ? [{ pid: 'nekko-engine', id: swift, label: russian ? 'Swift · на ПК' : 'Swift · local' }] : []),
    ...(cloud ? kiloAgents.map(a => ({ pid: KILO, id: a.id, label: 'Kilo · ' + a.name })) : []),
  ];
  if (!options.length) return null;
  const selected = options.find(o => o.pid === provider && o.id === model);
  const sample = selected?.pid === KILO ? kiloSampling(selected.id) : {};
  const vision = selected?.pid === KILO ? kiloSampling(selected.id, true) : {};
  const params = Object.entries(sample);
  const number = (v: unknown) => Number(v).toLocaleString(russian ? 'ru' : 'en');
  return <div className="mb-3 min-w-0 space-y-1" data-primary-model>
    <label className="block">
      {russian ? 'Основная модель' : 'Primary model'}
      <select className="quiet-field mt-1 block w-full min-w-0 max-w-full truncate" disabled={disabled}
        value={selected?.id ?? ''} onChange={e => {
          const next = options.find(o => o.id === e.target.value);
          if (next) choose(next.pid, next.id);
        }}>
        {!selected && <option value="" disabled>{russian ? 'Выберите модель' : 'Select a model'}</option>}
        {options.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
    </label>
    {params.length > 0 && <p className="text-xs text-ink-soft">{params.map(([name, value]) => (
      (name === 'temperature' && russian ? 'Температура' : name) + ' ' + number(value)
    )).join(' · ')}{'temperature' in vision && 'temperature' in sample && vision.temperature !== sample.temperature
      ? (russian ? ' · с фото ' : ' · with photos ') + number(vision.temperature) : ''}</p>}
    {selected?.pid === KILO && <p className="text-xs leading-relaxed text-ink-soft">{russian
      ? 'Kilo Free работает без роя. История чата и вложения передаются провайдеру, который может использовать их для обучения.'
      : 'Kilo Free works without a swarm. Chat history and attachments go to the provider and may be used for training.'}</p>}
  </div>;
}
