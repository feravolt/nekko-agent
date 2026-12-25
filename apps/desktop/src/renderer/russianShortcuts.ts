import { SKILLS, matchSkills, type PromptTemplate, type SkillDef } from '@nekko-agent/shared';

const commands: Record<string, [string, string]> = {
  goal: ['цель', 'Работать самостоятельно до достижения цели'],
  research: ['исследование', 'Проверить источники и подготовить отчёт со ссылками'],
  plan: ['план', 'Составить пошаговый план до начала работы'],
  review: ['проверка', 'Проверить изменения и найти ошибки'],
  'security-review': ['безопасность', 'Проверить безопасность изменений'],
  simplify: ['упрости', 'Упростить изменения и убрать дублирование'],
  test: ['тесты', 'Написать тесты и проверить граничные случаи'],
  explain: ['объясни', 'Объяснить работу кода по шагам'],
  fix: ['исправь', 'Найти причину ошибки и исправить её'],
  plugin: ['плагин', 'Создать или настроить плагин'],
  'fleet-setup': ['компьютеры', 'Настроить совместную работу компьютеров'],
  commit: ['коммит', 'Подготовить изменения и создать коммит'],
  pr: ['запрос', 'Открыть запрос на слияние текущей ветки'],
};
const prompts = [
  ['explain', 'Explain how this code works, step by step.', 'Пошагово объясни, как работает этот код.'],
  ['review', 'Review this code for bugs, edge cases, and possible improvements.', 'Проверь код на ошибки. Разбери граничные случаи и предложи улучшения.'],
  ['test', 'Write tests for this code, covering the important edge cases.', 'Напиши тесты для этого кода, включая важные граничные случаи.'],
  ['fix', 'Find and fix the bug. Explain the root cause and the fix.', 'Найди и исправь ошибку. Объясни её причину и своё решение.'],
  ['refactor', 'Refactor this for clarity and simplicity without changing behavior.', 'Упрости код, сохранив его поведение.'],
];
const alias = (key: string) => Object.hasOwn(commands, key) ? commands[key][0] : key === 'refactor' ? 'рефакторинг' : '';

export function bilingualSkills(query: string, installed: SkillDef[], ru: boolean) {
  if (!ru && !/[а-яё]/i.test(query)) return matchSkills(query, installed);
  return matchSkills('', installed).flatMap(skill => {
    const builtIn = SKILLS.includes(skill) && Object.hasOwn(commands, skill.name);
    const name = builtIn ? alias(skill.name) : '';
    const description = builtIn ? commands[skill.name][1] : skill.description;
    if (!([skill.name, name, description, skill.description].some(s => s.toLowerCase().includes(query.toLowerCase())))) return [];
    return [{ ...skill, description: ru ? description : skill.description }];
  });
}

export function skillLabel(skill: SkillDef, ru: boolean) {
  const local = ru && SKILLS.some(s => s.id === skill.id && s.name === skill.name) ? alias(skill.name) : '';
  return local ? local + ' · /' + skill.name : skill.name;
}

export function bilingualPrompts(list: PromptTemplate[], ru: boolean): PromptTemplate[] {
  return list.map(p => {
    const original = prompts.find(([key, body]) => key === p.name && key === p.id && p.body === body);
    if (!ru || !original) return p;
    return { ...p, name: alias(p.name) + ' · /' + p.name, body: original[2] };
  });
}
