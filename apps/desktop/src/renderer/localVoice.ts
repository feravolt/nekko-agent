import { mediaMode, runMedia, type MediaSettings } from '../mediaRoutes.js';
import { useStore } from './store.js';

declare global {
  interface Window {
    nekkoStudio?: {
      routes(value?: MediaSettings): Promise<MediaSettings>;
      onlineVoice(kind: 'tts' | 'stt', input: string | number[], voice?: string): Promise<string>;
      ready(scope?: 'voice'): Promise<{ stt: boolean; tts: boolean; wan?: boolean }>;
      warm(scope?: 'stt'): Promise<void>;
      film(id: string): Promise<Uint8Array<ArrayBuffer>>;
      hear(samples: number[], release?: boolean): Promise<string>;
      say(text: string, voice?: string): Promise<string>;
    };
  }
}

export const kokoroVoices = { masha: 'Маша · Heart', sveta: 'Света · Heart', dima: 'Дима · Michael' } as const;
export type KokoroVoice = keyof typeof kokoroVoices;
const voiceKey = 'nekko.kokoro.voice';
export function kokoroVoice(): KokoroVoice {
  try {
    const id = localStorage.getItem(voiceKey);
    if (id && Object.hasOwn(kokoroVoices, id)) return id as KokoroVoice;
  } catch { /* storage blocked */ }
  return 'masha';
}
export function saveKokoroVoice(id: KokoroVoice) {
  if (Object.hasOwn(kokoroVoices, id)) localStorage.setItem(voiceKey, id);
}

async function onlineAllowed(sessionId: string | null | undefined) {
  if (!sessionId) return false;
  const opts = useStore.getState().settings;
  if (!opts || opts.connections?.allOff || opts.connections?.blocked?.includes('models')) return false;
  const chat = await window.nekko.getSession(sessionId, {pictures:'refs'}).catch(() => null);
  return !!chat && !chat.offline && !chat.incognito && !chat.home?.deviceId &&
    (chat.privacy?.mode ?? opts.privacyMode ?? 'off') === 'off';
}

export async function localRecognizer(sessionId = useStore.getState().activeSessionId) {
  const studio = window.nekkoStudio;
  if (!studio) return undefined;
  const voice = useStore.getState().settings?.voice;
  const mode = studio.routes ? mediaMode(await studio.routes(), 'stt') : 'local';
  if (mode !== 'online' && (voice?.modelPath || voice?.runtimePath)) return undefined;
  if (mode === 'local') {
    if (!(await studio.ready('voice')).stt) throw Error('Для диктовки на ПК установите TinyASR.');
    return studio;
  }
  return { hear: (wav: number[], release?: boolean) => runMedia(mode, () => true, () => studio.hear(wav, release), async () => {
    if (!await onlineAllowed(sessionId)) throw Error('Настройки приватности запрещают отправлять аудио.');
    useStore.getState().pushToast('info', 'Распознавание речи онлайн · Whisper');
    return studio.onlineVoice('stt', wav);
  }) };

}

let reading: AbortController | undefined;

export function beginReading() {
  reading?.abort();
  reading = new AbortController();
  return reading;
}

export function stopReading() {
  reading?.abort();
}

function play(src: string, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return resolve();
    const audio = new Audio(src);
    const finish = () => {
      signal.removeEventListener('abort', finish);
      audio.pause();
      audio.removeAttribute('src');
      resolve();
    };
    signal.addEventListener('abort', finish, { once: true });
    audio.onended = finish;
    audio.onerror = () => { reject(new Error('Не удалось воспроизвести речь.')); finish(); };
    void audio.play().catch(e => { reject(e); finish(); });
  });
}

export async function readWithKokoro(parts: string[], signal: AbortSignal, sessionId?: string | null) {
  const studio = window.nekkoStudio;
  if (!studio) return false;
  const mode = sessionId && studio.routes ? mediaMode(await studio.routes(), 'tts') : 'local';
  if (mode === 'local' && !(await studio.ready('voice')).tts) return false;
  const sections = parts.flatMap(p => p.match(/[\s\S]{1,1200}/gu) ?? []).filter(p => p.trim());
  if (!sections.length || signal.aborted) return true;
  // Start playback at the first natural break while the next part synthesizes.
  if (mode !== 'online' && sections[0].length > 110) {
    const start = sections[0].slice(0, 100);
    const pause = /[.!?;:,]\s/u.exec(start.slice(35));
    const cut = pause ? 36 + pause.index : start.lastIndexOf(' ');
    if (cut > 35) sections.splice(0, 1, sections[0].slice(0, cut), sections[0].slice(cut).trimStart());
  }
  const voice = kokoroVoice();
  let announced = false;
  const speak = (text: string) => runMedia(mode, () => !signal.aborted, () => studio.say(text, voice), async () => {
    if (!await onlineAllowed(sessionId) || signal.aborted) throw Error('Отправка текста для озвучки недоступна.');
    if (!announced) useStore.getState().pushToast('info', 'Озвучка онлайн · Hugging Face');
    announced = true;
    return studio.onlineVoice('tts', text, voice);
  });
  let next = speak(sections[0]);
  for (let i = 0; i < sections.length; i++) {
    const data = await next;
    if (signal.aborted) return true;
    if (i + 1 < sections.length) {
      next = speak(sections[i + 1]);
      void next.catch(() => {});
    }
    await play(data, signal);
    if (signal.aborted) return true;
  }
  return true;
}
