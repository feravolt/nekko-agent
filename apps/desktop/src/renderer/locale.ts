/** Languages we ship UI translations for. */
export const LANGUAGES = [
  { code: 'en', label: 'English', badge: 'EN' },
  { code: 'ru', label: 'Русский', badge: 'RU' },
  { code: 'es', label: 'Español', badge: 'ES' },
  { code: 'fr', label: 'Français', badge: 'FR' },
  { code: 'de', label: 'Deutsch', badge: 'DE' },
  { code: 'pt', label: 'Português', badge: 'PT' },
  { code: 'ja', label: '日本語', badge: 'あ' },
  { code: 'zh', label: '简体中文', badge: '中' },
] as const;

export type Language = typeof LANGUAGES[number]['code'];
const languageCodes: ReadonlySet<string> = new Set(LANGUAGES.map(({ code }) => code));
export const isLanguage = (value: string): value is Language => languageCodes.has(value);

// An empty string survives the settings JSON transport and means follow the system.
export const languagePatch = (value: Language | '') => ({ language: value });

function preferredLanguages(): readonly string[] {
  const native = typeof window === 'undefined' ? undefined : window.nekkoChrome?.systemLanguages;
  if (native?.length) return native;
  return typeof navigator === 'undefined' ? [] : [...(navigator.languages ?? []), navigator.language];
}

export function supportedLanguage(tag?: string): Language | undefined {
  const base = typeof tag === 'string' ? tag.trim().toLowerCase().split(/[-_]/)[0] : undefined;
  return base && isLanguage(base) ? base : undefined;
}

/** An explicit choice wins, then the first supported computer language, then English. */
export function resolveLang(setting?: string, preferences = preferredLanguages()): Language {
  const explicit = supportedLanguage(setting);
  if (explicit) return explicit;
  for (const preference of preferences) {
    const system = supportedLanguage(preference);
    if (system) return system;
  }
  return 'en';
}
