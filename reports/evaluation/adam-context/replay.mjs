// From the repository root, run with Node 26 and the locked Python interpreter.
// Routes and context are replayed against synthetic completed searches. No retrieval or inference is invoked.
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { stripTypeScriptTypes } from 'node:module'

const [, , mode, python = 'python'] = process.argv
if (!['baseline', 'candidate'].includes(mode)) throw new Error('Specify baseline or candidate')
const baseline = mode === 'baseline'
const fixture = JSON.parse(readFileSync('reports/evaluation/adam-context/cases.json', 'utf8'))
const frontend = 'frontend/src/conversation.ts'
const source = baseline
  ? execFileSync('git', ['show', `${fixture.baseline}:${frontend}`], { encoding: 'utf8' })
  : readFileSync(frontend, 'utf8')
const { startTurn } = await import('data:text/javascript;base64,' + Buffer.from(stripTypeScriptTypes(source)).toString('base64'))
const turns = fixture.cases.flatMap((row, index) => {
  const history = []
  return row.queries.map((query, turnIndex) => {
    const option = row.options?.[turnIndex] ?? 'auto'
    const turn = startTurn(query, history, option !== 'off', undefined, baseline ? undefined : option)
    if (query !== turn.request.query) throw new Error('Query text changed')
    history.push({ ...turn, state: 'sources' })
    return { index, turnIndex, request: turn.request }
  })
})
const result = execFileSync(python, ['-B', '-X', 'utf8', '-c', `import json,sys,subprocess
from supportiq.adam import intent
from supportiq.evidence_contracts import EvidenceQuery
if sys.argv[1]=='baseline':
 text=subprocess.check_output(['git','show',sys.argv[2]+':src/supportiq/adam.py']).decode()
 exec('import re\\n'+text[text.index('def intent('):text.index('async def approved(')])
print(json.dumps([intent(EvidenceQuery.model_validate(row['request'])) for row in json.loads(sys.stdin.buffer.read())]))`,
mode, fixture.baseline], { input: Buffer.from(JSON.stringify(turns)), encoding: 'utf8' })
const routes = JSON.parse(result)
const scores = { development: [], transfer: [] }
for (const [position, turn] of turns.entries()) {
  const row = fixture.cases[turn.index]
  const actual = routes[position]
  if (turn.turnIndex !== row.queries.length - 1) {
    if (actual !== 'search') throw new Error('Intermediate scripted search was suppressed')
    continue
  }
  const expected = row.context.map(index => row.queries[index])
  const prior = turn.request.previous_question ?? ''
  scores[row.transfer ? 'transfer' : 'development'].push({
    family: row.family,
    language: row.language,
    route: actual === row.route,
    clarifies: row.route === 'clarification' && actual === 'clarification',
    context: prior === expected.join('\n'),
    retained: expected.filter(query => prior.split('\n').includes(query)).length,
    needed: expected.length,
    extra: !expected.length && !!prior,
    suppressed: row.route === 'search' && actual !== 'search',
    social: row.route === 'greeting' && actual === 'search',
    actual,
  })
}
console.log(JSON.stringify({ mode, transfer: false, scores: scores.development }))
console.log(JSON.stringify({ mode, transfer: true, scores: scores.transfer }))
