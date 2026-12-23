// Adapted for Nekko Agent from Atomic Chat (Apache-2.0). See LICENSE.atomic-chat.
// Display ranks cover only the selected free models scored in the
// 2026-12-21 Artificial Analysis Intelligence Index. Do not rank an unscored model.
export const KILO = 'kilo-free'
export const KILO_URL = 'https://ai-gateway.kilo.ai/api/v1'
export const kiloAgents = [
  {
    id: 'upstage/solar-mini-4-5-free',
    name: '№1 Solar Mini 4.5',
    score: 23,
    contextLength: 524288,
    role: 'analyst',
    instruction:
      'Analyze the problem, its constraints and assumptions. Give a precise solution.',
  },
  {
    id: 'reflection/beam-contributor',
    name: '№2 Beam 1.0',
    score: 15,
    contextLength: 1048576,
    role: 'solver',
    instruction:
      'Propose an independent practical solution, with a concrete example if helpful.',
  },
  {
    id: 'nvidia/nemotron-3.5-super-vl:free',
    name: '№3 Nemotron 3.5 Super VL',
    score: 13,
    contextLength: 1000000,
    role: 'reviewer',
    instruction:
      'Check the premise, edge cases and likely errors. Independently verify the result.',
  },
] as const
