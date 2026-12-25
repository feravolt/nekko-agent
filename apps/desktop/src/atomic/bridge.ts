export const atomicChannel = 'nekko:atomic-peer';
export type PeerJob = {
  id: string;
  sessionId: string;
  kind: 'local' | 'cloud' | 'review' | 'embed';
  role: number;
  input: string;
  rules?: string[];
};
export interface PeerBridge {
  run(job: PeerJob, delta: (s: string) => void): Promise<string>;
  cancel(id: string): void;
}
