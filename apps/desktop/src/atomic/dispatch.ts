// Match a task to a role, never to an arbitrary URL, tool, or model from the text.
const labels = ['analysis', 'writing', 'review', 'research', 'testing'];
const skills = [
  'Calculate a numerical answer, solve a math problem, interpret data or compute statistics',
  'Implement code, design systems, answer general questions, translate or write prose',
  'Audit code, find defects and security risks',
  'Research sources and verify facts',
  'Design test cases and reproduce crashes',
];

export function routingRequest(input: string, selected: number[]) {
  const roles = [...new Set(selected)];
  if (roles.length < 2 || !roles.every(i => Number.isInteger(i) && i >= 0 && i < skills.length)) {
    throw new Error('Неверный список участников роя.');
  }
  return {
    model: 'laya-multilingual',
    state: input.slice(0, 4096),
    questions: {
      lead: {
        type: 'choice', instructions: 'Which specialist should handle the user request?',
        criteria: Object.fromEntries(roles.map(i => [labels[i], skills[i]])),
      },
    },
  };
}

export function assignedRoles(choice: unknown, allowed: number[], limit = 3) {
  // A single Laya pass returns a probability for each eligible role.
  let result: { choice?: string; probabilities?: Record<string, number> } = {};
  if (typeof choice !== 'string') return [];
  if (choice.startsWith('{')) {
    try { result = JSON.parse(choice); } catch { return []; }
  } else result.choice = choice;
  const eligible = [...new Set(allowed)].filter(i => Number.isInteger(i) && !!labels[i]);
  const lead = eligible.find(i => result.choice === labels[i]);
  if (lead === undefined) return [];
  const score = (i: number) => {
    const value = result.probabilities?.[labels[i]];
    return typeof value === 'number' && Number.isFinite(value) ? value : -1;
  };
  const rest = eligible.filter(i => i !== lead).sort((a, b) => score(b) - score(a));
  return [lead, ...rest].slice(0, limit);
}

export function localPack(model: string) {
  if (/(?:^|[\\/])Muse-Glimmer-1\.5-30B-(?:Uncensored-(?:GSQ-RCO-IQ2_S|IQ2_S-RU-RDNA2(?:-R3)?)|GSQ-RCO-IQ2_XS-R1(?:-RDNA2)?)(?:\.gguf)?$/i.test(model)) return 'Muse';
  return undefined;
}

export function localModelName(model: string) {
  const pack = localPack(model);
  if (pack !== 'Muse') return undefined;
  if (model.includes('IQ2_S-RU-RDNA2-R3')) return 'Muse Glimmer 1.5 · RU RDNA2 R3';
  if (model.includes('IQ2_S-RU-RDNA2')) return 'Muse Glimmer 1.5 · RU RDNA2';
  if (model.includes('IQ2_XS-R1')) return model.includes('R1-RDNA2') ? 'Muse Glimmer 1.5 · R1 RDNA2' : 'Muse Glimmer 1.5 · R1';
  return 'Muse Glimmer 1.5 · IQ2_S';
}

export function localPeer(models: {id:string; path:string}[], preferred?: string | null) {
  const available = models.filter(m => localPack(m.path) === 'Muse');
  return available.find(m => m.id === preferred) ?? available[0];
}
