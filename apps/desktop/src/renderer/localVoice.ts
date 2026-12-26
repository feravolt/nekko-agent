import { useStore } from './store.js';

declare global {
  interface Window {
    nekkoStudio?: {
      ready(scope?: 'voice'): Promise<{ stt: boolean; tts: boolean; wan?: boolean }>;
      warm(): Promise<void>;
      film(id: string): Promise<Uint8Array<ArrayBuffer>>;
      hear(samples: number[]): Promise<string>;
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

export async function localRecognizer() {
  const studio = window.nekkoStudio;
  if (!studio) return undefined;
  const voice = useStore.getState().settings?.voice;
  if (voice?.modelPath || voice?.runtimePath) return undefined;
  return studio && (await studio.ready('voice')).stt ? studio : undefined;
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

export async function readWithKokoro(parts: string[], signal: AbortSignal) {
  const studio = window.nekkoStudio;
  if (!studio || !(await studio.ready('voice')).tts) return false;
  const sections = parts.flatMap(p => p.match(/[\s\S]{1,1200}/gu) ?? []).filter(p => p.trim());
  if (!sections.length || signal.aborted) return true;
  const voice = kokoroVoice();
  let next = studio.say(sections[0], voice);
  for (let i = 0; i < sections.length; i++) {
    const data = await next;
    if (signal.aborted) return true;
    if (i + 1 < sections.length) {
      next = studio.say(sections[i + 1], voice);
      void next.catch(() => {});
    }
    await play(data, signal);
    if (signal.aborted) return true;
  }
  return true;
}
