import { useEffect, useMemo, useState } from 'react';
import type { ArtifactEntry } from '../../artifactsIndex.js';
import { activeProfile } from '../../profiles.js';
import { useLanguage } from '../../i18n.js';
import { windowChrome } from '../../chrome.js';
import { useStore } from '../../store.js';
import { tx } from '../../texts.js';

export function libraryKey(e: ArtifactEntry): string {
  if (e.source === 'generated') return e.path;
  if (e.source === 'cloud') return JSON.stringify(['cloud', e.device, e.path]);
  if (e.source === 'shared') return 'shared:' + e.shareId;
  return 'file:' + (/^[a-z]:[\\/]/i.test(e.path) ? e.path.replaceAll('\\', '/').toLowerCase() : e.path);
}

function readHidden(key: string): Set<string> {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
    if (Array.isArray(ids)) return new Set(ids.filter(id => typeof id === 'string'));
  } catch { /* Storage unavailable or corrupt. */ }
  return new Set();
}

export function useLibraryRemoval() {
  const lang = useLanguage();
  const profile = useStore(s => activeProfile(s.settings).id);
  const key = 'nekko.library.hidden.v1:' + profile;
  const [revision, refresh] = useState(0);
  const hidden = useMemo(() => readHidden(key), [key, revision]);
  const [trashed, setTrashed] = useState(new Set<string>());
  useEffect(() => {
    const changed = (e: StorageEvent) => { if (e.key === key || e.key === null) refresh(n => n + 1); };
    window.addEventListener('storage', changed);
    return () => window.removeEventListener('storage', changed);
  }, [key]);

  function update(id: string, hide: boolean) {
    const ids = readHidden(key);
    if (hide) ids.add(id);
    else ids.delete(id);
    localStorage.setItem(key, JSON.stringify([...ids]));
    refresh(n => n + 1);
  }

  async function remove(item: ArtifactEntry, restore: boolean): Promise<boolean> {
    const { pushToast } = useStore.getState();
    const id = libraryKey(item);
    try {
      if (restore) {
        update(id, false);
      } else if (item.source === 'shared') {
        if (!window.confirm(tx('Remove this shared copy? The link will open it again.'))) return false;
        if (!item.shareId || !window.nekko.removeSharedCopy) throw Error();
        await window.nekko.removeSharedCopy(item.shareId);
        await useStore.getState().loadSharedCopies();
      } else {
        const local = item.source === 'linked' || item.source === 'written' || item.source === 'folder';
        const result = local && windowChrome?.removeLibraryFile
          ? await windowChrome.removeLibraryFile(item.path, lang === 'ru')
          : window.confirm(tx('Remove this item from Library? The original will be kept.')) ? 'hide' : 'cancel';
        if (result === 'cancel') return false;
        if (result === 'trash') {
          setTrashed(old => new Set(old).add(id));
          pushToast('success', tx('File moved to Trash.'));
        } else {
          update(id, true);
          pushToast('info', tx('Removed from Library.'), {
            action: { label: tx('Undo'), run: () => { void remove(item, true); } },
          });
        }
      }
      return true;
    } catch {
      pushToast('error', restore ? tx('Could not restore the item.') : tx('Could not remove the item. Check file permissions and try again.'));
      return false;
    }
  }
  return { hidden, trashed, remove };
}
