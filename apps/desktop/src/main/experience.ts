import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import type { ChatMessage, Session, TrainingRun } from '@nekko-agent/shared';
import { validNote, type Note } from '../atomic/rsi.js';
import type { ExperienceRequest } from '../atomic/bridge.js';

type Row = Note & { source: string; stamp: number; outcome: number; wins: number; losses: number; active: number };
const hash = (s: string) => createHash('sha256').update(s).digest('hex');
const sections = { fact:'MEMORY', preference:'MEMORY', correction:'MEMORY', decision:'DECISIONS', mistake:'ERRORS', solution:'SOLUTIONS', goal:'GOALS' };
const skill = (row: Row) => row.kind === 'solution' && row.active >= 3 && row.outcome >= 0;
const confidence = (row: Row) => skill(row) ? 'повторено' : row.outcome < 0 ? 'проверка не прошла' :
  row.outcome === 1 ? 'есть проверка' : ['decision','preference','fact','correction'].includes(row.kind) ? 'со слов пользователя' : 'без проверки';

// Count one signal per turn. Neither a model's claim nor a file read is a check.
// The trace indicates that a check ran, not proof that the entire task succeeded.
export function checkResult(messages: ChatMessage[], answer: string) {
  const index = messages.findIndex(m => m.id === answer && m.role === 'assistant');
  if (index < 0) return 0;
  const start = messages.slice(0, index).map(m => m.role).lastIndexOf('user');
  if (start < 0) return 0;
  const turn = messages.slice(start, index);
  const tests = new Map(turn.flatMap(m => m.role === 'assistant' ? m.toolCalls ?? [] : [])
    .filter(c => !c.executedBy && /^(bash|shell|exec|run_command)$/.test(c.name) &&
      !/[;&|\r\n]/.test(String(c.input?.command ?? '')) && /^\s*(?:(?:npm|pnpm|yarn|cargo|go|dotnet)\s+(?:run\s+)?(?:test|typecheck|check|lint)\b|(?:python3? -m )?(?:unittest|pytest)\b|node --test\b|(?:npx )?vitest\b)/m.test(String(c.input?.command ?? '')))
    .map(c => [c.id, c.input?.splitOutput === true]));
  let outcome = 0;
  for (const m of turn) {
    const r = m.toolResult;
    if (m.role !== 'tool' || !r || !tests.has(r.toolCallId) || r.denied || r.truncated) continue;
    if (r.isError) { outcome = -1; continue; }
    // ToolResult::ok is raw stdout for ordinary bash calls.
    if (!tests.get(r.toolCallId)) { outcome = 1; continue; }
    try {
      const result = JSON.parse(r.output);
      if (Number.isInteger(result.exitCode)) outcome = result.exitCode === 0 ? 1 : -1;
    } catch { /* Text output alone cannot verify a successful command. */ }
  }
  return outcome;
}

function latest(db: DatabaseSync): Row[] {
  // Retrain on a changed recipe or after a failed check. Distinct answer IDs are unique in the table.
  return db.prepare('WITH ranked AS (' +
    'SELECT *,row_number() OVER (PARTITION BY topic ORDER BY seq DESC) AS pos,' +
    'sum(outcome=1) OVER (PARTITION BY topic) wins,sum(outcome=-1) OVER (PARTITION BY topic) losses ' +
    'FROM events WHERE ready=1) SELECT kind,topic AS key,body AS text,stamp,source,outcome,wins,losses,' +
    '(SELECT count(*) FROM ranked b WHERE b.topic=a.topic AND b.outcome=1 AND b.seq>coalesce(' +
    '(SELECT max(c.seq) FROM ranked c WHERE c.topic=a.topic AND (c.body<>a.body OR c.outcome=-1 OR c.kind<>a.kind)),0)) active ' +
    'FROM ranked a WHERE pos=1 ORDER BY seq DESC LIMIT 200').all() as unknown as Row[];
}

function exportNotes(dir: string, rows: Row[]) {
  const books = new Map<string,string[]>();
  for (const row of rows) {
    const title = sections[row.kind];
    const line = '- ' + new Date(row.stamp).toISOString().slice(0,10) + ' · ' + row.source.slice(0,10) +
      ' · ' + confidence(row) + ' · проверок успешно ' + row.wins + ', с ошибкой ' + row.losses + ' · ' + row.text.replace(/[\\[\]*_<>\x60]/g, '\\$&');
    for (const file of skill(row) ? [title,'SKILLS'] : [title]) {
      if (!books.has(file)) books.set(file, []);
      books.get(file)!.push(file === 'SKILLS' ? line + ' · /опыт ' + row.key.replace(/[^\p{L}\d -]/gu,' ') : line);
    }
  }
  for (const file of new Set([...Object.values(sections),'SKILLS'])) {
    const path = join(dir, file + '.md');
    const lines = books.get(file);
    if (lines) writeFileSync(path, '# ' + file + '\n\n' + lines.join('\n') + '\n');
    else rmSync(path, {force:true});
  }
}

// All calls are serialized on the main thread. Work is bounded and there is no model or network call.
export function journal(root: string, req: ExperienceRequest, chat?: Session, goal?: TrainingRun): Note[] {
  const dir = join(root, hash(req.scope));
  const file = join(dir,'experience.sqlite');
  if (req.action === 'forget' && req.key == null) {
    for (const name of new Set([...Object.values(sections),'SKILLS'])) rmSync(join(dir,name+'.md'),{force:true});
    for (const suffix of ['', '-journal','-wal','-shm']) rmSync(file+suffix,{force:true});
    return [];
  }
  if (!existsSync(file) && req.action !== 'observe' && !(req.action === 'compact' && goal)) return [];
  mkdirSync(dir,{recursive:true});
  const db = new DatabaseSync(file);
  try {
    db.exec('PRAGMA secure_delete=ON; CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, chat TEXT, source TEXT, topic TEXT, kind TEXT, body TEXT, stamp INTEGER, outcome INTEGER, ready INTEGER DEFAULT 0, UNIQUE(source,topic)); CREATE INDEX IF NOT EXISTS by_topic ON events(topic,seq)');
    db.exec("CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(topic,body,kind UNINDEXED,tokenize='unicode61')");
    if (req.action === 'recall') {
      // Query only an index refreshed at compaction. Never store user queries or send them to a service.
      const terms = req.query?.slice(0,512).match(/[\p{L}\d]{3,}/gu)?.slice(0,12);
      if (req.query !== undefined && !terms?.length) return [];
      if (terms?.length) {
        const q = terms.map(t => '"' + t.slice(0,6) + '"*').join(' OR ');
        return db.prepare('SELECT topic AS key,body AS text,kind FROM search WHERE search MATCH ? AND kind=\'solution\' ORDER BY rank LIMIT 6')
          .all(q).map(r => validNote(r)).filter((n): n is Note => !!n);
      }
      return db.prepare('SELECT topic AS key,body AS text,kind FROM search').all()
        .map(r => validNote(r)).filter((n): n is Note => !!n);
    }
    db.exec('BEGIN IMMEDIATE');
    const put = db.prepare('INSERT OR IGNORE INTO events(chat,source,topic,kind,body,stamp,outcome,ready) VALUES(?,?,?,?,?,?,?,?)');
    if (req.action === 'forget') db.prepare('DELETE FROM events WHERE topic=?').run(req.key!);
    else if (chat && req.action === 'observe') {
      const verdict = checkResult(chat.messages, req.answer);
      const i = chat.messages.findIndex(m => m.id === req.answer && m.role === 'assistant');
      if (i < 0) return [];
      const already = chat.messages.slice(i+1).some(m => m.compaction && m.compaction.by !== 'claude-code');
      const changed = new Set<string>();
      // A single successful command cannot establish multiple unrelated recipes.
      const solutions = req.notes.filter(n => n.kind === 'solution').length;
      for (const raw of req.notes.slice(0,4)) {
        const n = validNote(raw);
        if (!n || n.kind === 'goal') continue;
        changed.add(n.key);
        put.run(chat.id, hash(chat.id+':'+req.answer), n.key, n.kind, n.text, Date.now(), n.kind === 'solution' && (solutions === 1 || verdict < 0) ? verdict : 0, +already);
      }
      // A failed check can retire a previously recalled recipe even if the reviewer returns no notes.
      if (verdict < 0) for (const key of req.used.slice(0,6)) {
        if (changed.has(key)) continue;
        db.prepare("INSERT OR IGNORE INTO events(chat,source,topic,kind,body,stamp,outcome,ready) SELECT ?,?,topic,kind,body,?,-1,? FROM events WHERE topic=? AND ready=1 AND kind='solution' ORDER BY seq DESC LIMIT 1")
          .run(chat.id, hash(chat.id+':'+req.answer), Date.now(), +already, key);
      }
      if (!already) {
        db.exec('DELETE FROM events WHERE ready=0 AND seq NOT IN (SELECT seq FROM events WHERE ready=0 ORDER BY seq DESC LIMIT 600); COMMIT');
        return [];
      }
    } else if (chat && req.action === 'compact') {
      db.prepare('UPDATE events SET ready=1 WHERE chat=? AND ready=0').run(chat.id);
      if (!chat.trainingRunId && chat.agentPlan?.length) {
        const next = chat.agentPlan.find(s => s.status === 'active') ?? chat.agentPlan.find(s => s.status === 'pending');
        const topic = 'plan-'+hash(chat.id).slice(0,14);
        const n = next && validNote({kind:'goal', key:topic, text:'Следующий шаг · '+next.title});
        db.prepare("DELETE FROM events WHERE chat=? AND topic=? AND kind='goal'").run(chat.id,topic);
        if (n) put.run(chat.id,hash(chat.id+'-plan'),topic,n.kind,n.text,Date.now(),0,1);
      }
      if (goal && goal.kind === 'goal' && goal.sessionId === chat.id && goal.id === chat.trainingRunId) {
        const next = goal.plan?.find(s => s.status === 'active') ?? goal.plan?.find(s => s.status === 'pending');
        const n = validNote({kind:'goal',key:'goal-'+hash(goal.id).slice(0,14),text:[goal.status,goal.goal,next?.title].filter(Boolean).join(' · ')});
        if (n) put.run(chat.id,hash(goal.id+'-'+goal.updatedAt),n.key,n.kind,n.text,Date.now(),0,1);
      }
    }
    db.exec('DELETE FROM events WHERE seq NOT IN (SELECT seq FROM events ORDER BY seq DESC LIMIT 1200); DELETE FROM search');
    const rows = latest(db);
    const index = db.prepare('INSERT INTO search(topic,body,kind) VALUES(?,?,?)');
    for (const row of rows) {
      if (skill(row)) index.run(row.key,row.text,row.kind);
      else if (row.kind === 'solution' && row.outcome < 0) index.run(row.key,row.text,'mistake');
    }
    db.exec('COMMIT');
    exportNotes(dir,rows);
    return [];
  } finally { db.close(); }
}
