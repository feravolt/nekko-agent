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
  ['analyst', 'Определите цель, ограничения и критерий успеха.'],
  ['solver', 'Предложите простое решение и способ проверить его.'],
  ['reviewer', 'Проверьте основания решения, ошибки и крайние случаи.'],
  ['researcher', 'Укажите, каких данных не хватает и как проверить выводы.'],
  ['tester', 'Найдите контрпример. Укажите тест и ожидаемый результат.'],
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

const ranks = new Map(kiloAgents.map((model, i) => [model.id, i]))
export const kiloRank = (id: string) => ranks.get(id) ?? Number.MAX_SAFE_INTEGER

// An older daemon can still advertise a previous roster after a desktop update.
export function rankedKilo<T extends { id: string }>(rows: T[]) {
  return rows.filter(m => ranks.has(m.id)).sort((a, b) => kiloRank(a.id) - kiloRank(b.id))
}
