import { useEffect, useState } from 'react';
import { mediaKinds, type MediaKind, type MediaMode, type MediaSettings } from '../../mediaRoutes.js';
import { russian } from '../russian.js';
import { Toggle } from './primitives/index.js';

const labels: Record<MediaKind, [string, string, string, string]> = {
  tts: ['Озвучка ответов', 'Read aloud', 'Kokoro', 'Silero RU · Qwen3-TTS EN'],
  stt: ['Диктовка', 'Dictation', 'Whisper Turbo', 'Whisper Base'],
  sfx: ['Звуковые эффекты', 'Sound effects', 'SA3', 'Stable Audio 3 SFX'],
  music: ['Музыка', 'Music', 'ACE-Step', 'Stable Audio 3 Music'],
  image: ['Создание фото', 'Create pictures', 'MOSS', 'Pollinations · Sana'],
  edit: ['Правка и объединение', 'Edit and combine', 'MOSS', 'Qwen Image Edit'],
  enhance: ['Улучшение фото', 'Enhance pictures', 'GPEN · GaterV3', 'Real-ESRGAN'],
  video: ['Видео', 'Video', 'Wan 2.2', 'LTX Video · 2 с'],
};

export function MediaRoutes() {
  const [config, set] = useState<MediaSettings>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => { void window.nekkoStudio?.routes?.().then(set, () => setError(true)); }, []);
  async function save(next: MediaSettings) {
    setSaving(true);
    try {
      set(await window.nekkoStudio!.routes(next));
      setError(false);
      window.dispatchEvent(new Event('nekko-media-routes'));
    } catch { setError(true); }
    finally { setSaving(false); }
  }
  return <div className="space-y-3 text-sm" data-media-routes>
    {error && <p role="alert">{russian ? 'Не удалось прочитать или сохранить настройки.' : 'Cannot read or save media settings.'}</p>}
    {config && <>
      <label className="flex items-center justify-between gap-3">
        {russian ? 'Разрешить онлайн-обработку' : 'Allow online processing'}
        <Toggle label={russian ? 'Онлайн-обработка' : 'Online processing'} value={config.enabled} disabled={saving}
          onChange={enabled => void save({...config, enabled})} />
      </label>
      <p className="text-xs leading-relaxed text-ink-soft">{russian
        ? 'Онлайн-сервис получит описание, приложенные фото, запись голоса или текст для озвучки. Фото по описанию создаёт Pollinations, запрос виден в URL. Остальные модели работают в публичных приложениях Hugging Face. Файлы могут сохраняться на сервере. Не отправляйте личные данные.'
        : 'Online services receive the prompt, attached photos, voice recording or text to read. Pollinations receives image prompts in URLs. Other models run on public Hugging Face Spaces. Files may be retained. Avoid sensitive data.'}</p>
      {config.enabled && <>
        <p className="text-xs leading-relaxed text-ink-soft">{russian
          ? 'Авто — сначала на ПК, при ошибке онлайн. «Онлайн» запускает только внешний сервис. У бесплатных моделей есть очереди и лимиты. В инкогнито и без сети отправка заблокирована.'
          : 'Auto tries locally first and goes online on failure. Online uses only the web service. Free services have queues and limits. Offline and incognito chats block uploads.'}</p>
        {mediaKinds.map(kind => {
          const [ru, en, local, online] = labels[kind];
          const mode = config.routes[kind];
          return <label key={kind} className="flex flex-wrap items-center justify-between gap-2">
            <span className="min-w-0 flex-1 basis-40">{russian ? ru : en}
              <span className="block text-xs text-ink-soft">{mode === 'auto' ? local + ' → ' + online : mode === 'online' ? online : local}</span>
            </span>
            <select className="quiet-field w-36 max-w-full" value={mode} disabled={saving} data-route={kind}
              onChange={e => void save({...config, routes:{...config.routes, [kind]:e.target.value as MediaMode}})}>
              <option value="auto">{russian ? 'Авто' : 'Auto'}</option>
              <option value="local">{russian ? 'Только на ПК' : 'Local only'}</option>
              <option value="online">{russian ? 'Онлайн' : 'Online'}</option>
            </select>
          </label>;
        })}
        <p className="text-xs leading-relaxed text-ink-soft">{russian
          ? 'Онлайн-видео длится 2 секунды. Для песен с заданным текстом, длинных роликов и точного сохранения лиц выбирайте локальные модели.'
          : 'Online video lasts 2 seconds. Use local models for lyrics, longer videos and face preservation.'}</p>
      </>}
    </>}
  </div>;
}
