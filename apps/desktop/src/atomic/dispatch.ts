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

export function assignedRoles(choice: unknown, allowed: number[]) {
  const lead = allowed.find(i => choice === labels[i]);
  if (lead === undefined) return [];
  const check = [2, 4, 0, ...allowed].find(i => i !== lead && allowed.includes(i));
  return check === undefined ? [lead] : [lead, check];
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
