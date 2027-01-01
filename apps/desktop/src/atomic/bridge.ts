export const atomicChannel = 'nekko:atomic-peer';
export type PeerJob = {
  id: string;
  sessionId: string;
  kind: 'local' | 'cloud' | 'review' | 'embed' | 'route';
  candidates?: number[];
  localModel?: string;
  role: number;
  input: string;
  rules?: string[];
};
type Scope = { scope: string; sessionId: string };
export type ExperienceRequest =
  | (Scope & {action: 'observe'; notes: import('./rsi.js').Note[]; answer: string; used: string[]})
  | (Scope & {action: 'compact' | 'recall'; query?: string})
  | {scope: string; action: 'forget'; key?: string};
export interface PeerBridge {
  experience?(request: ExperienceRequest): Promise<import('./rsi.js').Note[]>;
  run(job: PeerJob, delta: (s: string) => void): Promise<string>;
  cancel(id: string): void;
}
