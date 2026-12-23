import assert from 'node:assert/strict';
import test from 'node:test';
import { localize } from './russian-copy.mjs';

const catalog = { 'New chat': 'Новый чат', 'Open {0}': 'Открыть {0}', 'Run': 'Запустить' };
test('only display copy is localized, never variables, prompts or wire names', () => {
  const js = "const cmd = ok ? 'New chat' : 'Run'; send({body:'New chat',name:'Run',args:['New chat'],id:'Run'});";
  assert.equal(localize(js, catalog, 'ru'), undefined);
});
test('the selected language changes labels and preserves interpolation', () => {
  const js = 'returnValue({title:"New chat",children:`Open ${file}`,id:"Run"});';
  const code = localize(js, catalog, 'ru').toString();
  for (const ru of [false,true]) {
    const execute = Function('ru','file','returnValue',code);
    execute(ru, 'Run', o=>assert.deepEqual(o, { title:ru?'Новый чат':'New chat', children:ru?'Открыть Run':'Open Run', id:'Run' }));
  }
});
