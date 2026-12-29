/** Return only the participant's answer. Kilo can stream reasoning separately,
 * or a model can put <think> blocks across content chunks. Neither belongs in chat. */
export async function peerText(response: Response, emit?: (text: string) => void) {
  if (!response.ok || !response.body) {
    await response.body?.cancel();
    throw new Error('HTTP ' + response.status);
  }
  let result = '', pending = '', thinking = false, received = 0;
  function append(text: string) {
    if (!text) return;
    result += text;
    if (result.length > 24000) throw new Error('Слишком длинный ответ модели.');
    emit?.(text);
  }
  function content(text: string) {
    pending += text;
    // Hold only the possible start of a split delimiter.
    while (pending) {
      const tag = thinking ? '</think>' : '<think>';
      const at = pending.toLowerCase().indexOf(tag);
      if (at < 0) {
        let keep = Math.min(tag.length - 1, pending.length);
        while (keep && !tag.startsWith(pending.slice(-keep).toLowerCase())) keep--;
        if (!thinking) append(pending.slice(0, pending.length - keep));
        pending = keep ? pending.slice(-keep) : '';
        return;
      }
      if (!thinking) append(pending.slice(0, at));
      thinking = !thinking;
      pending = pending.slice(at + tag.length);
    }
  }
  function accept(data: string) {
    if (!data || data === '[DONE]') return;
    const event = JSON.parse(data);
    const choice = event.choices?.[0];
    if (event.error || choice?.error || choice?.finish_reason === 'error') {
      throw new Error('Сервис прервал ответ модели.');
    }
    const value = choice?.delta?.content ?? choice?.message?.content;
    if (typeof value === 'string') content(value);
    else if (Array.isArray(value)) {
      for (const part of value) {
        if (part?.type === 'text' && typeof part.text === 'string') content(part.text);
      }
    }
  }
  const json = response.headers.get('content-type')?.includes('application/json');
  const decoder = new TextDecoder();
  let buffer = '';
  function line(s: string) {
    if (s.startsWith('data:')) accept(s.slice(5).trim());
  }
  for await (const bytes of response.body as unknown as AsyncIterable<Uint8Array>) {
    received += bytes.byteLength;
    if (received > 8 * 1024 * 1024) throw new Error('Слишком длинный ответ модели.');
    buffer += decoder.decode(bytes, { stream: true });
    if (json) continue;
    const lines = buffer.split('\n');
    buffer = lines.pop()!;
    for (const s of lines) line(s);
  }
  buffer += decoder.decode();
  if (json) accept(buffer.trim());
  else line(buffer);
  if (!thinking) append(pending);
  return result.trim();
}
