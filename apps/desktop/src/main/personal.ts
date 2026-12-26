import { lstatSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

// Only local artwork survives an installer replacement. Never load a script,
// arbitrary image URL or a user-supplied file path from this directory.
export function personalArt(local: string | undefined) {
  if (!local) return;
  const home = join(local, 'FeraVolt AIO', 'personal-v1');
  const icon = join(home, 'icon.ico');
  const png = join(home, 'icon.png');
  const json = join(home, 'art.json');
  try {
    for (const path of [json, icon, png]) {
      const stat = lstatSync(path);
      if (!stat.isFile() || stat.size === 0 || stat.size > (path === json ? 4096 : 1024 * 1024)) return;
    }
    const { mark, face } = JSON.parse(readFileSync(json, 'utf8'));
    for (const path of [mark, face]) {
      if (typeof path !== 'string' || !/^M[MLHVCSQTAZ0-9., -]+Z$/.test(path)) return;
    }
    return { icon, png, art: { mark, face } };
  } catch { return; }
}
