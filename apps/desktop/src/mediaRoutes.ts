export const mediaKinds = ['tts', 'stt', 'sfx', 'music', 'image', 'edit', 'enhance', 'video'] as const;
export type MediaKind = typeof mediaKinds[number];
export type MediaMode = 'local' | 'auto' | 'online';
export const alternateKinds = ['music', 'edit', 'video'] as const;
export type MediaSettings = {
  enabled: boolean;
  routes: Record<MediaKind, MediaMode>;
  alternatives?: { music?: boolean; edit?: boolean | 'filters'; video?: boolean };
};

export function mediaSettings(raw?: unknown): MediaSettings {
  const value = raw as Partial<MediaSettings> | undefined;
  const routes = {} as MediaSettings['routes'];
  for (const kind of mediaKinds) {
    const mode = value?.routes?.[kind];
    routes[kind] = mode === 'online' || mode === 'auto' ? mode : mode === 'local' || raw ? 'local' : 'auto';
  }
  const alternatives = Object.fromEntries(alternateKinds.map(k => [k,
    k === 'edit' && value?.alternatives?.edit === 'filters' ? 'filters' : value?.alternatives?.[k] === true,
  ]));
  return { enabled: value?.enabled === true, routes, alternatives };
}

export function mediaMode(config: MediaSettings, key: MediaKind): MediaMode {
  return config.enabled ? config.routes[key] : 'local';
}

// Preserve old mixed choices until the user explicitly applies one policy.
// Rust and the voice bridge both read the complete routes map.
export function globalMediaMode(config: MediaSettings): MediaMode | 'mixed' {
  const first = mediaMode(config, 'tts');
  return mediaKinds.every(k => mediaMode(config, k) === first) ? first : 'mixed';
}

export function setMediaMode(config: MediaSettings, mode: MediaMode): MediaSettings {
  const routes = { ...config.routes };
  for (const kind of mediaKinds) routes[kind] = mode;
  return { ...config, enabled: mode !== 'local', routes };
}

export async function runMedia<T>(mode: MediaMode, allowed: () => boolean, local: () => Promise<T>, online: () => Promise<T>) {
  if (mode === 'online') {
    if (!allowed()) throw new Error('Настройки приватности запрещают онлайн-обработку.');
    return online();
  }
  try { return await local(); } catch (e) {
    if (mode !== 'auto' || !allowed()) throw e;
    return online();
  }
}
