import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { startPassword } from './startPassword.js';
import { modelKey } from './modelKeys.js';

describe('local credentials', () => {
  const dir = mkdtempSync(join(tmpdir(), 'nekko-launch-'));
  afterEach(() => { vi.restoreAllMocks(); rmSync(dir, { recursive:true, force:true }); });
  it('requires the current password to unlock, rotate or remove it and fails closed on damage', async () => {
    const gate = startPassword(dir);
    const path = join(dir, 'launch-password-v1.json');
    const pass = 'Тестовая фраза 7';
    expect(gate.enabled()).toBe(false);
    await expect(gate.check('', 'short')).rejects.toThrow('10');
    await gate.check('', pass);
    expect(readFileSync(path, 'utf8')).not.toContain(pass);
    const reopened = startPassword(dir);
    expect(reopened.enabled()).toBe(true);
    await expect(reopened.check('wrong', null)).rejects.toThrow('Неверный');
    await expect(reopened.check(pass)).rejects.toThrow('Подождите');
    vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 1000);
    await reopened.check(pass);
    await reopened.check(pass, pass + '!');
    await expect(startPassword(dir).check(pass)).rejects.toThrow();
    await reopened.check(pass + '!', null);
    expect(gate.enabled()).toBe(false);
    writeFileSync(path, '{}');
    expect(gate.enabled).toThrow();
  }, 20000);
  it('changes model keys when their model, endpoint or server credential changes', () => {
    const base = modelKey('sample', 'a/b', false);
    expect(modelKey('sample', 'a/b', false)).toBe(base);
    expect(new Set([base, modelKey('sample', 'a', false), modelKey('sample', 'a/b', true), modelKey('other', 'a/b', false)]).size).toBe(4);
    expect(() => modelKey('', 'a', false)).toThrow();
    expect(() => modelKey('sample', '', false)).toThrow();
  });
});
