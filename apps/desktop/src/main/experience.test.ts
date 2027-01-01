import { describe, expect, it } from 'vitest';
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import type { Session, TrainingRun } from '@nekko-agent/shared';
import { checkResult, journal } from './experience.js';
import { parseReview, cloudAdvice, type Note } from '../atomic/rsi.js';

function session(id:string, command='npm test', failed=false): Session {
  return {id:'chat', messages:[
    {id:'q',role:'user',content:'проверить'},
    {id:'tool-call',role:'assistant',toolCalls:[{id:'t',name:'bash',input:{command}}]},
    {id:'r',role:'tool',toolResult:{toolCallId:'t',output:'done',isError:failed}},
    {id,role:'assistant',content:'готово'},
  ]} as Session;
}
const scope='scope';
const recipe:Note = {kind:'solution',key:'пакет',text:'Проверить сборку на чистом профиле.'};
const request = {sessionId:'chat',scope};
const recall = {...request,action:'recall'} as const;
const compact = {...request,action:'compact'} as const;
function temp(test:(root:string)=>void) {
  const root=mkdtempSync(join(tmpdir(),'nekko-exp-'));
  try { test(root); } finally { rmSync(root,{recursive:true,force:true}); }
}
describe('Local experience', () => {
  it('requires a user quote for decisions and rejects credentials and invented goals', () => {
    const decision={kind:'decision',key:'цвет',text:'Выбран Nord из-за контраста.',evidence:'Nord'};
    const raw=JSON.stringify({notes:[decision,{...decision,text:'API_KEY = test'},{...decision,kind:'goal'}]});
    expect(parseReview(raw,'Тема Nord')).toHaveLength(1);
    expect(parseReview(raw,'Ничего')).toEqual([]);
    expect(cloudAdvice(parseReview(raw,'Тема Nord'),'Какая тема?')).toBe('');
  });
  it('does not count a file read, compound command, missing result, or a claim', () => {
    expect(checkResult(session('a','cat test').messages,'a')).toBe(0);
    expect(checkResult(session('a','npm test || true').messages,'a')).toBe(0);
    expect(checkResult(session('a').messages,'b')).toBe(0);
    expect(checkResult(session('a','npm test',true).messages,'a')).toBe(-1);
    expect(checkResult(session('a').messages,'a')).toBe(1);
  });
  it('promotes only after distinct successful turns and compaction, demotes and erases', () => temp(root => {
    const record=(answer:string,failed=false)=>journal(root,{...request,action:'observe',answer,notes:failed?[]:[recipe],used:[recipe.key]},session(answer,'npm test',failed));
    record('a');record('a');record('b');
    journal(root,compact,session('b'));
    expect(journal(root,recall)).toEqual([]);
    record('c');
    journal(root,compact,{...session('c'),id:'elsewhere'});
    expect(journal(root,recall)).toEqual([]);
    journal(root,compact,session('c'));
    journal(root,compact,session('c'));
    expect(journal(root,recall)).toEqual([recipe]);
    expect(journal(root,{...recall,query:'пакет'})).toEqual([recipe]);
    expect(journal(root,{...recall,query:'чужой'})).toEqual([]);
    expect(journal(root,{...recall,scope:'other'})).toEqual([]);
    const dir=join(root,readdirSync(root)[0]);
    expect(readFileSync(join(dir,'SKILLS.md'),'utf8')).toContain(recipe.text);
    record('d',true);
    journal(root,compact,session('d'));
    expect(journal(root,recall)).toEqual([{...recipe,kind:'mistake'}]);
    expect(existsSync(join(dir,'SKILLS.md'))).toBe(false);
    expect(journal(root,{...recall,query:'пакет'})).toEqual([]);
    journal(root,{scope,action:'forget',key:recipe.key});
    expect(journal(root,recall)).toEqual([]);
    journal(root,{scope,action:'forget'});
    expect(readdirSync(dir)).toEqual([]);
  }));
  it('keeps authorized goals with their own chat and never resumes a paused run', () => temp(root => {
    const goal={kind:'goal',id:'goal',sessionId:'chat',goal:'Собрать приложение',status:'paused',updatedAt:5,plan:[{title:'Запустить тесты',status:'pending'}]} as TrainingRun;
    journal(root,compact,{...session('a'),trainingRunId:goal.id},goal);
    const doc=readFileSync(join(root,readdirSync(root)[0],'GOALS.md'),'utf8');
    expect(doc).toContain('Запустить тесты');
    expect(goal.status).toBe('paused');
  }));
});
