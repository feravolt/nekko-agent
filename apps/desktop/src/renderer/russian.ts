import { resolveLang } from './locale.js';
import engineCopy from './ruEngine.json';

// Module-scope menu labels are initialized before the first settings response.
const key = 'nekko.ui.locale';
function initial() {
  // Node also has navigator.language. Static server-side rendering has no desktop profile.
  if (typeof window === 'undefined') return 'en' as const;
  try { return resolveLang(localStorage.getItem(key) ?? undefined); }
  catch { return resolveLang(); }
}
export const russian = initial() === 'ru';

export function rememberLocale(value: string) {
  try {
    localStorage.setItem(key, value);
    return (initial() === 'ru') !== russian;
  } catch { return false; }
}

export function engineText(value: string) {
  return russian && Object.hasOwn(engineCopy, value) ? engineCopy[value as keyof typeof engineCopy] : value;
}
