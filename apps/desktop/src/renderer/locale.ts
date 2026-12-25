import { pickLanguage, type Language } from '../languages.js';

function preferredLanguages(): readonly string[] {
  const native = typeof window === 'undefined' ? undefined : window.nekkoChrome?.systemLanguages;
  if (native?.length) return native;
  return typeof navigator === 'undefined' ? [] : [...(navigator.languages ?? []), navigator.language];
}

export function resolveLang(setting?: string, preferences = preferredLanguages()): Language {
  return pickLanguage(setting, preferences);
}
