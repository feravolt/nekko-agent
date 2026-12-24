import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { parseAst } from 'vite';
import MagicString from 'magic-string';

// Older screens still contain English JSX, including template literals.
// Localize their static copy at build time. Never walk or replace DOM text:
// a message, file, command, tool argument or model reply is not UI copy.
const display = new Set((
  'children title aria-label aria-valuetext aria-description alt placeholder label detail description hint desc ' +
  'help feature short sentence sub how where note blurb caption explain purpose lead why brief needs ' +
  'line summary cta intro eyebrow meta section reason words bestFor toast unsetLabel question tagline'
).split(' '));
const calls = new Set(['pushToast', 'toast', 'confirm', 'alert', 'prompt', 'setError', 'setMessage',
  'setStatusText', 'setHint', 'setNote', 'setWarning', 'setNotice', 'setFeedback', 'Error']);
const literal = node => node.type === 'Literal' && typeof node.value === 'string';

function visible(parent, field, path, text, main) {
  if (!parent) return false;
  if (parent.type === 'Property') return field === 'value' && !parent.computed &&
    display.has(parent.key.name ?? parent.key.value);
  if (parent.type === 'ConditionalExpression' && field !== 'test' ||
      parent.type === 'LogicalExpression' && field === 'right' ||
      parent.type === 'ArrayExpression') {
    return path.length > 0 && visible(...path.at(-1), path.slice(0, -1), text, main);
  }
  if (parent.type === 'CallExpression' || parent.type === 'NewExpression') {
    return field === 'arguments' && calls.has(parent.callee.name ?? parent.callee.property?.name);
  }
  if (parent.type === 'VariableDeclarator' && /^(title|description|label|hint|detail|placeholder|tooltip|subtitle|caption)$/i.test(parent.id?.name)) return true;
  return false;
}

export function localize(code, catalog, flag, main = false) {
  const out = new MagicString(code);
  let changed = false;
  function visit(node, parent, field, path) {
    if (!node?.type) return;
    const template = node.type === 'TemplateLiteral' && parent?.type !== 'TaggedTemplateExpression';
    if (template || literal(node)) {
      const text = template ? node.quasis.map((q, i) => (i ? '{' + (i-1) + '}' : '') + q.value.cooked).join('') : node.value;
      if (Object.hasOwn(catalog, text) && visible(parent, field, path, text, main)) {
        let translated = JSON.stringify(catalog[text]);
        if (template && node.expressions.length) {
          const parts = catalog[text].split(/\{\d+\}/g);
          if (parts.length !== node.expressions.length + 1 ||
              [...catalog[text].matchAll(/\{(\d+)\}/g)].some((m,i) => Number(m[1]) !== i)) return;
          translated = '`' + parts.map((part, i) => {
            const escaped = JSON.stringify(part).slice(1, -1).replaceAll('`', '\\`').replaceAll('${', '\\${');
            const expr = node.expressions[i];
            return escaped + (expr ? '${' + code.slice(expr.start, expr.end) + '}' : '');
          }).join('') + '`';
        }
        out.overwrite(node.start, node.end, '(' + flag + '?' + translated + ':' + code.slice(node.start, node.end) + ')');
        changed = true;
        return;
      }
      if (!template) return;
    }
    const next = parent ? [...path, [parent, field]] : path;
    for (const [key, value] of Object.entries(node)) {
      if (Array.isArray(value)) {
        for (const child of value) if (child?.type) visit(child, node, key, next);
      } else if (value?.type) visit(value, node, key, next);
    }
  }
  visit(parseAst(code), null, '', []);
  return changed ? out : undefined;
}

export function russianCopy(root, main = false) {
  const layer = main ? 'main' : 'renderer';
  const base = resolve(root, 'src').replaceAll('\\', '/') + '/';
  const file = base + layer + '/ru.json';
  const catalog = JSON.parse(readFileSync(file, 'utf8'));
  if (!main) {
    // Reuse reviewed static copy on older screens. Named blanks and context keys
    // belong to tx(), never to the positional template transformer.
    const current = JSON.parse(readFileSync(base + 'renderer/locales/ru.json', 'utf8'));
    for (const [key, value] of Object.entries(current)) {
      if (!/[{|]/.test(key)) catalog[key] = value;
    }
  }
  return {
    name: 'nekko-russian-' + layer, enforce: 'post',
    transform(code, id) {
      const path = id.replaceAll('\\', '/').split('?')[0];
      if (!path.startsWith(base) || !/\.tsx?$/.test(path)) return;
      const name = path.slice(base.length);
      if (main ? !/^(main\/|billingNotifications\.ts|notificationPolicy\.ts)/.test(name) :
          !name.startsWith('renderer/') || /\/(i18n|locale|onboardingMessages|russian|web-client|telemetry)\.ts$/.test(name)) return;
      if (/\/(russian|atomicPeers|AtomicPanel|engineRows)\.tsx?$/.test(name)) return;
      const out = localize(code, catalog, '__nekkoRussian', main);
      if (!out) return;
      const helper = base + layer + '/russian.ts';
      out.prepend('import { russian as __nekkoRussian } from ' + JSON.stringify(helper) + ';\n');
      return { code: out.toString(), map: out.generateMap({ hires: true, source: id }) };
    },
  };
}
