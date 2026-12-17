import { describe, expect, it } from 'vitest'
import { clearGrant, newChat, startTurn, updateChat } from './conversation'
import type { Turn } from './conversation'

describe('chat context and lifecycle', () => {
  const root: Turn = { ...startTurn('Error 522', [], true), state: 'sources' }

  it('handles greetings, ambiguity and mixed follow-ups without answering technical questions', () => {
    for (const q of ['Hi!', 'أهلًا وسهلًا', 'السلام عليكم', 'هلا']) {
      expect(startTurn(q, [], true).state).toBe('greeting')
    }
    expect(startTurn('شو أعمل؟', [], true).state).toBe('clarify')
    expect(startTurn('Hi! DNS failure', [], true).state).toBe('searching')
    for (const q of ['طيب شو أعمل؟', 'وماذا عن DNS؟', 'How about TLS?']) {
      const next = startTurn(q, [root], true)
      expect(next.request).toEqual({ query: q, previous_question: root.request.query })
      expect(startTurn(q, [root], false).request).toEqual({ query: q })
      expect(startTurn(q, [root, { ...next, state: 'cancelled' }], true).request).toEqual({ query: q })
    }
  })

  it('replaces a pending turn, limits history and clears capabilities without losing the source', () => {
    let chat = newChat()
    for (let i = 0; i < 35; i++) chat = updateChat(chat, startTurn(String(i), [], true))
    expect(chat.turns).toHaveLength(30)
    expect(chat.turns[0]?.request.query).toBe('5')
    const turn = chat.turns.at(-1)!
    chat = updateChat(chat, { ...turn, state: 'sources', result: {
      request_id: 'request', release_id: 'release', status: 'no_eligible_evidence', evidence: [],
      retrieval_ms: 1, feedback: { capability: 'test', expires_at: new Date().toISOString() },
    } })
    expect(chat.turns[0]?.request.query).toBe('5')
    const cleared = clearGrant([chat], turn.id, 'expired')[0]!.turns.at(-1)!
    expect(cleared.result?.feedback).toBeNull()
    expect(cleared.result?.release_id).toBe('release')
  })
})
