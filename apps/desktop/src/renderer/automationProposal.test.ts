import { expect, it } from 'vitest';
import { startWords } from './automationProposal.js';

// Use the host's clock and weekday formats, including 24-hour time on Windows.
const time = new Date(2001, 0, 1, 9).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s/g, ' ');
const day = (d: number) => new Date(2001, 0, 7 + d).toLocaleDateString([], { weekday: 'long' });
const words = (cron: string) => startWords({ id: 't', kind: 'schedule', cron } as never).replace(/\s/g, ' ');

it('says days that follow each other as a range, Monday first', () => {
  expect(words('0 9 * * 1,2,3,4,5,6')).toBe(`${day(1)} to ${day(6)} at ${time}`);
  expect(words('0 9 * * 0,5,6')).toBe(`${day(5)} to ${day(0)} at ${time}`);
  expect(words('0 9 * * 0,1,2,3,4,5,6')).toBe(`Every day at ${time}`);
  expect(words('0 9 * * 1,3')).toBe(`${new Intl.ListFormat().format([day(1), day(3)])} at ${time}`);
  expect(words('0 9 * * 0,6')).toBe(`${new Intl.ListFormat().format([day(6), day(0)])} at ${time}`);
  expect(words('0 9 * * 1-5')).toBe(`Monday to Friday at ${time}`);
});
