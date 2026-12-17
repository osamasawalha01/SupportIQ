import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { OperationalMeasurement } from './generated/dashboard/types.gen'
import type { EvidenceError, EvidenceResult } from './generated/evidence/types.gen'

function snapshot(service: 'evidence' | 'dashboard') {
  return JSON.parse(readFileSync(new URL(`../../.contracts/${service}.json`, import.meta.url), 'utf8'))
}

describe('browser API snapshots', () => {
  it('keeps evidence outcomes distinct from the search errors', () => {
    const schema = snapshot('evidence')
    const search = schema.paths['/v1/evidence/search'].post.responses
    const outcomes = ['evidence_found', 'no_eligible_evidence'] satisfies EvidenceResult['status'][]
    const failures = ['busy', 'deadline_exceeded', 'retrieval_unavailable'] satisfies EvidenceError['code'][]

    expect(search['200'].content['application/json'].schema.$ref).toBe('#/components/schemas/EvidenceResult')
    for (const status of ['503', '504']) {
      expect(search[status].content['application/json'].schema.$ref).toBe('#/components/schemas/EvidenceError')
    }
    expect(schema.components.schemas.EvidenceResult.properties.status.enum).toEqual(outcomes)
    expect(schema.components.schemas.EvidenceError.properties.code.$ref).toBe('#/components/schemas/ErrorCode')
    expect(schema.components.schemas.ErrorCode.enum).toEqual(expect.arrayContaining(failures))
    expect(Object.keys(schema.paths)).toEqual([
      '/health/live', '/health/ready', '/v1/conversation/events', '/v1/evidence/search', '/v1/feedback',
    ])
  })

  it('exports only dashboard reads and preserves operational disclosure states', () => {
    const schema = snapshot('dashboard')
    const states = ['visible', 'suppressed', 'disabled', 'unavailable'] satisfies OperationalMeasurement['state'][]

    expect(Object.keys(schema.paths)).toEqual([
      '/v1/dashboard/conversations', '/v1/dashboard/corpus', '/v1/dashboard/evaluation', '/v1/dashboard/operations', '/v1/dashboard/providers', '/v1/dashboard/status',
    ])
    for (const operations of Object.values(schema.paths) as Record<string, object>[]) {
      expect(Object.keys(operations)).toEqual(['get'])
    }
    expect(schema.components.schemas).not.toHaveProperty('SessionGrant')
    expect(schema.components.schemas).not.toHaveProperty('OwnerLogin')
    expect(schema.components.schemas.OperationalMeasurement.properties.state.enum).toEqual(states)
  })
})
