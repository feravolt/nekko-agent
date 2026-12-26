// Adapted from Atomic Chat (Apache-2.0). See LICENSE.atomic-chat.
import roster from './kilo-models.json'
import profiles from './kilo-sampling.json'

export function kiloSampling(model: string, vision = false) {
  const profile = profiles[model as keyof typeof profiles]
  if (!profile || !Object.hasOwn(profiles, model)) return {}
  if ('visionTemperature' in profile) {
    const { visionTemperature, ...params } = profile
    return vision ? { ...params, temperature: visionTemperature } : params
  }
  return profile
}


export const KILO = 'kilo-free'
export const KILO_URL = 'https://ai-gateway.kilo.ai/api/v1'
const tasks = [
  ['analyst', 'Analyze the problem, its constraints and assumptions. Give a precise solution.'],
  ['solver', 'Propose an independent practical solution, with a concrete example if helpful.'],
  ['reviewer', 'Check the premise, edge cases and likely errors. Independently verify the result.'],
  ['researcher', 'Identify missing evidence, factual uncertainty and ways to verify important claims.'],
  ['tester', 'Find counterexamples and suggest practical tests that distinguish a correct solution.'],
  ['architect', 'Compare approaches and constraints. Recommend a design and explain its trade-offs.'],
  ['engineer', 'Identify implementation details, integration risks and a practical way to verify the changes.'],
]
// A future roster can have only index scores or only HLE results. Keep the
// renderer type stable even if one whole JSON column currently contains null.
type KiloModel = {
  id: string
  name: string
  slug: string
  contextLength: number
  score: number | null
  hle: number | null
}
export const kiloAgents = roster.map((model: KiloModel, i) => ({
  ...model,
  name: '№' + (i + 1) + ' ' + model.name,
  role: tasks[i][0],
  instruction: tasks[i][1],
}))
