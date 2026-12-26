import { currentLang, useLanguage, type Language } from './i18n.js';
import { useStore } from './store.js';
import { fillText, isShipped, packOf, type ShippedLanguage, type TextVars } from '../languages.js';

/*
 * The app's words in the person's language (#3464).
 *
 * A text is written where it is used, in English: `tx('Nothing new.')`. The
 * English is the key: `locales/<language>.json` maps it to the translation, and
 * one that is missing shows in English. `texts.test.ts` reads every `tx` and
 * `msg` in the source and fails when a language lacks one, so a new text comes
 * with its translations.
 *
 * Blanks are named: `tx('Added {n} days ago', { n })`. Two English texts that
 * are the same but mean different things take a note after a bar: `tx('Open|state')`.
 * A plugin can bring another language (#5467, `languagePacks.ts`): the same map.
 * What people or plugins write is never passed here.
 *
 * `store.ts` uses this file and this file uses the store, so `tx` and `msg` are
 * functions, which exist before either file has run. Don't call `tx` while a
 * file is loading: there is no store, and no language, yet.
 */

type Texts = Record<string, string>;

const load: Record<Exclude<ShippedLanguage, 'en'>, () => Promise<{ default: Texts }>> = {
  ru: () => import('./locales/ru.json'),
  es: () => import('./locales/es.json'),
  fr: () => import('./locales/fr.json'),
  de: () => import('./locales/de.json'),
  pt: () => import('./locales/pt.json'),
  ja: () => import('./locales/ja.json'),
  zh: () => import('./locales/zh.json'),
};

const loaded = new Map<Language, Texts>();

/** Reads a language's texts once. Only the language in use is ever read. */
export async function loadTexts(lang: Language): Promise<void> {
  if (!isShipped(lang) || lang === 'en' || loaded.has(lang)) return;
  try {
    loaded.set(lang, (await load[lang]()).default);
    useStore.setState({ textsVersion: loaded.size });
  } catch { /* English stays. */ }
}

// The main catalog stores the many form. English plural keys also cover e.g. 21 and 22.
const russianCounts: Record<string, [string, string]> = {
  '{n} items': ['{n} объект', '{n} объекта'],
  'Added {n} days ago': ['Добавлено {n} день назад', 'Добавлено {n} дня назад'],
  'Added {n} weeks ago': ['Добавлено {n} неделю назад', 'Добавлено {n} недели назад'],
  '{n} connectors': ['{n} подключение', '{n} подключения'],
  '{n} days ago': ['{n} день назад', '{n} дня назад'],
  '{n} images': ['{n} изображение', '{n} изображения'],
  '{n} installs': ['{n} установка', '{n} установки'],
  '{n} languages': ['{n} язык', '{n} языка'],
  '{n} layouts': ['{n} раскладка', '{n} раскладки'],
  '{n} new plugins': ['{n} новый плагин', '{n} новых плагина'],
  '{n} plugins': ['{n} плагин', '{n} плагина'],
  '{n} skills': ['{n} навык', '{n} навыка'],
  '{n} skills from the Marketplace, in Skills': ['{n} навык из каталога в разделе «Навыки»', '{n} навыка из каталога в разделе «Навыки»'],
  '{n} themes': ['{n} тема', '{n} темы'],
  '{n} updates': ['{n} обновление', '{n} обновления'],
  'Continuing sends approximately {n} input context tokens.': ['При продолжении будет отправлено примерно {n} токен контекста.', 'При продолжении будет отправлено примерно {n} токена контекста.'],
  'Retry sends your message again, approximately {n} input context tokens.': ['При повторной отправке сообщения будет передано примерно {n} токен контекста.', 'При повторной отправке сообщения будет передано примерно {n} токена контекста.'],
  'Retrying sends approximately {n} input context tokens.': ['При повторе будет отправлено примерно {n} токен контекста.', 'При повторе будет отправлено примерно {n} токена контекста.'],
  'This chat is getting long. Starting fresh saves about {n} tokens.': ['Чат стал длинным. В новом чате можно сэкономить примерно {n} токен.', 'Чат стал длинным. В новом чате можно сэкономить примерно {n} токена.'],
};
const plural = new Intl.PluralRules('ru');

/** One text in `lang`. */
export function textIn(lang: Language, english: string, vars?: TextVars): string {
  let text = (loaded.get(lang) ?? packOf(lang)?.texts)?.[english] ?? english.replace(/\|[^|]*$/, '');
  if (lang === 'ru' && loaded.has(lang) && vars?.n != null && Object.hasOwn(russianCounts, english)) {
    const count = Number(String(vars.n).replace(/[\s,]/g, ''));
    const form = plural.select(count);
    if (form === 'one' || form === 'few') text = russianCounts[english]![form === 'one' ? 0 : 1];
  }
  return fillText(text, vars);
}

/** One text in the language in use now. The page that shows it calls `useTexts`, so it follows a change. */
export function tx(english: string, vars?: TextVars): string {
  return textIn(currentLang(useStore.getState?.()?.settings?.language), english, vars);
}

/** A label inside a sentence: small letters, except in German, where nouns keep theirs. */
export function lowerLabel(label: string): string {
  return currentLang(useStore.getState?.()?.settings?.language) === 'de' ? label : label.toLowerCase();
}

/** Marks a text kept in a constant, where it is not shown yet: the place that shows it calls `tx` on it. */
export function msg<T extends string>(english: T): T {
  return english;
}

/** Draws the page again when the language changes or its texts arrive. */
export function useTexts(): void {
  const lang = useLanguage();
  useStore((s) => s.textsVersion);
  if (lang !== 'en' && !loaded.has(lang)) void loadTexts(lang);
}
