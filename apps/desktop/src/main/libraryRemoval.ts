import { lstat, realpath } from 'node:fs/promises';
import { isAbsolute, normalize, resolve } from 'node:path';

export type LibraryRemoval = 'cancel' | 'hide' | 'trash';

// A link in a transcript is untrusted. Never inspect network paths, devices,
// alternate streams, directories or links on behalf of a Library action.
async function regularFile(file: string) {
  if (!isAbsolute(file) || /[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/u.test(file)
    || /^(?:[\\/]{2})/.test(file) || file.split(/[\\/]/).some(part => part === '..' || part === '.')) return;
  if (process.platform === 'win32' && (!/^[a-z]:[\\/][^:]+$/i.test(file)
    || /[. ](?:[\\/]|$)|[\\/](?:con|prn|aux|nul|com\d|lpt\d)(?:\.|[\\/]|$)/i.test(file))) return;
  const absolute = resolve(file);
  try {
    const canonical = await realpath(absolute);
    if (normalize(canonical) !== absolute) return;
    const s = await lstat(absolute, { bigint: true });
    if (s.isFile()) return { path: canonical, id: [s.dev, s.ino, s.size, s.ctimeNs, s.mtimeNs].join('/') };
  } catch { /* An inaccessible or missing file can still be hidden. */ }
}

export async function removeLibraryFile(file: string,
  confirm: (path: string | undefined) => Promise<LibraryRemoval>,
  trash: (path: string) => Promise<void>): Promise<LibraryRemoval> {
  if (typeof file !== 'string' || !file) return 'cancel';
  const before = await regularFile(file);
  const choice = await confirm(before?.path);
  if (choice !== 'trash') return choice;
  if (!before) return 'cancel';
  const after = await regularFile(file);
  if (after?.path !== before.path || after.id !== before.id) throw new Error('Library file changed');
  await trash(before.path);
  return 'trash';
}
