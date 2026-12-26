import { afterEach, expect, it, vi } from 'vitest';
import { mkdtemp, realpath, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { removeLibraryFile } from './libraryRemoval.js';

const roots: string[] = [];
async function fixture() {
  const root = await mkdtemp(join(await realpath(tmpdir()), 'nekko-library-'));
  roots.push(root);
  const file = join(root, 'report.txt');
  await writeFile(file, 'demo');
  return { root, file };
}
afterEach(async () => {
  for (const root of roots.splice(0)) await rm(root, { recursive: true, force: true });
});

it('offers a regular file by its exact path and waits for explicit Trash consent', async () => {
  const { file } = await fixture();
  const trash = vi.fn();
  for (const choice of ['cancel', 'hide', 'trash'] as const) {
    expect(await removeLibraryFile(file, async path => {
      expect(trash).not.toHaveBeenCalled();
      expect(path).toBe(file);
      return choice;
    }, trash)).toBe(choice);
  }
  expect(trash).toHaveBeenCalledExactlyOnceWith(file);
});

it('does not trash folders, streams, network paths, missing files or links from a chat', async () => {
  const { file, root } = await fixture();
  const trash = vi.fn();
  for (const entry of [root, file + ':stream', file + '.missing', 'chat-picture:/a/b/1', 'relative.txt',
    '//server/share/data', '\\\\?\\C:\\file', file + '\u202etxt']) {
    expect(await removeLibraryFile(entry, async path => {
      expect(path).toBeUndefined();
      return 'trash';
    }, trash)).toBe('cancel');
  }
  expect(trash).not.toHaveBeenCalled();
});

it('keeps the original if it changed while the prompt was open or Trash failed', async () => {
  const { file } = await fixture();
  const trash = vi.fn();
  await expect(removeLibraryFile(file, async () => {
    await writeFile(file, 'new contents');
    return 'trash';
  }, trash)).rejects.toThrow('changed');
  expect(trash).not.toHaveBeenCalled();
  await expect(removeLibraryFile(file, async () => 'trash', async () => { throw Error('denied'); })).rejects.toThrow('denied');
  expect(await realpath(file)).toBe(file);
});
