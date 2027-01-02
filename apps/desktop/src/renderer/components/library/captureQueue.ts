// Keep waiting jobs in React's process, before opening a server or sending
// capture IPC. The main process can't tell when a tile has gone away.
const waiting = new Set<() => Promise<void>>();
let running = false;
function pump() {
  const job = waiting.values().next().value;
  if (running || !job) return;
  waiting.delete(job);
  running = true;
  void job().catch(() => {}).finally(() => {
    running = false;
    pump();
  });
}

export function queueCapture(job: () => Promise<void>) {
  waiting.add(job);
  pump();
  return () => { waiting.delete(job); };
}
