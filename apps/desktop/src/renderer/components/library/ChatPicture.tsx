import React, { useEffect, useRef, useState } from 'react';
import type { ArtifactEntry } from '../../artifactsIndex.js';
import { russian } from '../../russian.js';

function usePicture(reference?: string) {
  const [url, setUrl] = useState<string | null>();
  useEffect(() => {
    let live = true;
    setUrl(undefined);
    if (reference?.startsWith('data:image/')) setUrl(reference);
    else if (reference) void window.nekko.sessionPicture(reference).then(src => {
      if (live) setUrl(src && /^data:image\/(png|jpe?g|webp);base64,/i.test(src) ? src : null);
    }).catch(() => { if (live) setUrl(null); });
    return () => { live = false; };
  }, [reference]);
  return url;
}

export function ChatPicture({ item, className }: { item: ArtifactEntry; className: string }) {
  const root = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!root.current) return;
    const io = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { rootMargin: '120px' });
    io.observe(root.current);
    return () => io.disconnect();
  }, []);
  const url = usePicture(visible ? item.picture : undefined);
  return <span ref={root} className={className}>
    {url && <img src={url} alt="" decoding="async" className="h-full w-full rounded-[inherit] object-cover" />}
  </span>;
}

export function ChatPictureViewer({ item, close, action }: { item: ArtifactEntry; action?: React.ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const url = usePicture(item.picture);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return <dialog ref={ref} onCancel={close} aria-label={item.title}
    className="m-auto max-h-[94vh] max-w-[94vw] rounded-xl bg-surface-2 p-4 text-ink shadow-xl">
    <div className="mb-2 flex items-center justify-between gap-4">
      <span className="truncate text-sm">{item.title}</span>
      {action}
      {url && <a href={url} download={item.filename} className="btn btn-ghost">{russian ? 'Сохранить' : 'Save'}</a>}
      <button type="button" className="btn btn-ghost" onClick={close}>{russian ? 'Закрыть' : 'Close'}</button>
    </div>
    {url ? <img className="max-h-[80vh] max-w-full object-contain" alt={item.title} src={url} />
      : url === null ? (russian ? 'Снимок недоступен' : 'Picture unavailable') : '…'}
  </dialog>;
}
