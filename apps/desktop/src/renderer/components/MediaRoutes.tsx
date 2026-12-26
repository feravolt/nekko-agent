import { useEffect, useState } from 'react';
import { alternateKinds, mediaKinds, type MediaKind, type MediaMode, type MediaSettings } from '../../mediaRoutes.js';
import { russian } from '../russian.js';
import { globalMediaMode, setMediaMode } from '../../mediaRoutes.js';

const altLabels = {
  music: ['Kilo и MIDI · без вокала', 'Instrumental · Kilo and MIDI'],
  edit: ['InstructPix2Pix · до двух фото', 'InstructPix2Pix · up to two photos'],
  video: ['Движение камеры по фото', 'Camera motion from a photo'],
  filters: ['Фильтры и замена фона', 'Filters and background replacement'],
};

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
      <label className="flex flex-wrap items-center justify-between gap-3">
        {russian ? 'Режим для всех медиа' : 'Mode for all media'}
        <select data-media-mode className="quiet-field min-w-0 max-w-full" value={globalMediaMode(config)}
          disabled={saving} onChange={e => void save(setMediaMode(config, e.target.value as MediaMode))}>
          {globalMediaMode(config) === 'mixed' && <option value="mixed" disabled>{russian ? 'Прежние настройки' : 'Previous settings'}</option>}
          <option value="local">{russian ? 'Только на ПК' : 'Local only'}</option>
          <option value="auto">{russian ? 'Авто' : 'Auto'}</option>
          <option value="online">{russian ? 'Только онлайн' : 'Online only'}</option>
        </select>
      </label>
      <p className="text-xs leading-relaxed text-ink-soft">{russian
        ? 'Один режим для голоса, звуков, музыки, фото и видео. В режиме «Авто» Неко сначала использует ПК. При ошибке запрос уйдёт в сеть. В режиме «Только онлайн» локальные модели не запускаются.'
        : 'One mode for voice, sounds, music, pictures and video. Auto starts locally and sends requests online on failure. Online only skips local models.'}</p>
      <p className="text-xs leading-relaxed text-ink-soft">{russian
        ? 'Онлайн-сервис получит описание, приложенные фото, запись голоса или текст для озвучки. Фото по описанию создаёт Pollinations, запрос виден в URL. Для инструментальной музыки описание получает Kilo. Остальные сервисы работают в публичных приложениях Hugging Face. Файлы могут сохраняться на сервере. В инкогнито и автономных чатах отправка запрещена. Не передавайте личные данные.'
        : 'Online services receive the prompt, attached photos, voice recording or text to read. Pollinations receives image prompts in URLs. Instrumental prompts go to Kilo. Other services run on public Hugging Face Spaces. Files may be retained. Avoid sensitive data.'}</p>
      {config.enabled && <details className="text-xs text-ink-soft">
        <summary className="cursor-pointer">{russian ? 'Модели и онлайн-сервисы' : 'Models and online services'}</summary>
        <div className="mt-2 space-y-3">
        {mediaKinds.map(kind => {
          const [ru, en, local, standard] = labels[kind];
          const alt = alternateKinds.find(k => k === kind);
          const choice = alt && config.alternatives?.[alt];
          const online = alt && choice ? altLabels[choice === 'filters' ? 'filters' : alt][russian ? 0 : 1] : standard;
          const mode = config.routes[kind];
          return <div key={kind} className="space-y-1"><div className="flex flex-wrap items-center justify-between gap-2">
            <span className="min-w-0 flex-1 basis-40">{russian ? ru : en}
              <span className="block text-xs text-ink-soft">{mode === 'auto' ? local + ' → ' + online : mode === 'online' ? online : local}</span>
            </span>
          </div>
          {alt && mode !== 'local' && <label className="flex flex-wrap items-center justify-between gap-1 text-xs text-ink-soft">
            {russian ? (alt === 'video' ? 'Видео по фото' : 'Онлайн-сервис') : (alt === 'video' ? 'Photo to video' : 'Online service')}
            <select className="quiet-field min-w-0 max-w-full truncate" data-alternative={alt} disabled={saving}
              value={choice === 'filters' ? 'filters' : choice ? 'alt' : 'standard'}
              onChange={e => void save({...config, alternatives:{ ...config.alternatives, [alt]: alt === 'edit' && e.target.value === 'filters' ? 'filters' : e.target.value === 'alt' }})}>
              <option value="standard">{standard}</option>
              <option value="alt">{altLabels[alt][russian ? 0 : 1]}</option>
              {alt === 'edit' && <option value="filters">{altLabels.filters[russian ? 0 : 1]}</option>}
            </select>
          </label>}
          {mode !== 'local' && choice === 'filters' && <p className="text-xs leading-relaxed text-ink-soft">{russian
            ? 'OpenCV может сделать фото чёрно-белым, теплее или резче, размыть фон. Если фото два, rembg перенесёт объект с первого на фон второго.'
            : 'OpenCV offers grayscale, warmth, sharpening and background blur. With two photos, rembg places the first subject on the second background.'}</p>}
          </div>;
        })}
        <p className="text-xs leading-relaxed text-ink-soft">{russian
          ? 'MIDI, InstructPix2Pix, фильтры и движение камеры работают без квоты ZeroGPU. В MIDI нет вокала. InstructPix2Pix накладывает два фото друг на друга. Для движения камеры укажите направление или попросите приблизить либо отдалить кадр. Объекты останутся неподвижными.'
          : 'MIDI, InstructPix2Pix, filters and camera motion work without ZeroGPU. MIDI is instrumental. InstructPix2Pix blends two photos. Camera motion reframes the photo and keeps subjects still.'}</p>
        </div>
      </details>}
    </>}
  </div>;
}
