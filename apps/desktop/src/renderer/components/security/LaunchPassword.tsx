import { useEffect, useState } from 'react';
import { russian } from '../../russian.js';

declare global {
  interface Window {
    launchPassword?: {
      enabled(): Promise<boolean>;
      change(current: string, next: string | null): Promise<boolean>;
    };
  }
}

export function LaunchPassword() {
  const api = window.launchPassword;
  const [enabled, setEnabled] = useState<boolean>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  useEffect(() => { void api?.enabled().then(setEnabled).catch(() => setNotice('Не удалось проверить пароль.')); }, [api]);
  if (!api) return null;
  const label = (ru: string, en: string) => russian ? ru : en;
  const update = async (form: HTMLFormElement, disable: boolean) => {
    const data = new FormData(form);
    const next = String(data.get('next'));
    if (!disable && next !== data.get('repeat')) { setNotice(label('Пароли не совпадают.', 'Passwords do not match.')); return; }
    setBusy(true);
    setNotice('');
    try {
      const active = await api.change(String(data.get('current') ?? ''), disable ? null : next);
      setEnabled(active);
      form.reset();
      setNotice(active ? label('Пароль сохранён.', 'Password saved.') : label('Пароль отключён.', 'Password removed.'));
    } catch (e) { setNotice((e as Error).message.replace(/^.*Error: /, '')); }
    finally { setBusy(false); }
  };
  return <details className="my-(--q-block)">
    <summary className="cursor-pointer text-sm font-medium">
      {label('Пароль при запуске', 'Startup password')} · {enabled ? label('Включён', 'On') : label('Выключен', 'Off')}
    </summary>
    <p className="my-(--q-inline) text-xs text-ink-soft">
      {label('Защищает вход после полного выхода из приложения. Данные на диске, API и уже открытый сеанс защищаются отдельно.',
        'Applies after quitting the app. Files on disk, API access and an open session need separate protection.')}
    </p>
    <form className="flex max-w-sm flex-col gap-2" onSubmit={e => { e.preventDefault(); void update(e.currentTarget, false); }}>
      {enabled && <input name="current" className="quiet-field" autoComplete="current-password" type="password" maxLength={512} required placeholder={label('Текущий пароль', 'Current password')} />}
      <input name="next" className="quiet-field" autoComplete="new-password" type="password" minLength={10} maxLength={512} required placeholder={label('Новый пароль, от 10 символов', 'New password, 10+ characters')} />
      <input name="repeat" className="quiet-field" autoComplete="new-password" type="password" maxLength={512} required placeholder={label('Повторите пароль', 'Repeat password')} />
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-primary" type="submit" disabled={busy || enabled === undefined}>{label('Сохранить', 'Save')}</button>
        {enabled && <button className="btn btn-ghost" type="button" disabled={busy} onClick={e => void update(e.currentTarget.form!, true)}>{label('Отключить', 'Disable')}</button>}
      </div>
      {notice && <p role="status" className="text-xs">{notice}</p>}
    </form>
  </details>;
}
