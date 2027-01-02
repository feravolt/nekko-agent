import { useStore } from './store.js';

/** Preserve the old Settings and chat shortcuts while Apps loads lazily. */
let pending = false;
export function openMcpApps() {
  pending = true;
  useStore.getState().setView('connectors');
}

export function takeMcpTarget() {
  const value = pending;
  pending = false;
  return value;
}
