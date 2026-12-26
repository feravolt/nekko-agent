import { createHmac } from 'node:crypto';

export function modelKey(secret: string, id: string, decision: boolean) {
  if (!secret.trim() || !id || Buffer.byteLength(id) > 2048) throw new Error('Проверьте ключ сервера и имя модели.');
  const body = (decision ? 'nkd1.' : 'nk1.') + Buffer.from(id).toString('base64url');
  return body + '.' + createHmac('sha256', secret).update(body).digest('base64url');
}
