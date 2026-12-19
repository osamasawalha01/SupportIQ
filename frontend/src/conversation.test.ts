import { describe, expect, it } from 'vitest'
import { clearGrant, newChat, privateTurn, startTurn, turnPayload, updateChat } from './conversation'
import type { Turn } from './conversation'

describe('chat context and lifecycle', () => {
  const root: Turn = { ...startTurn('Error 522', [], true), state: 'sources' }

  it('sends only the current customer text and server receipt, even on replay', () => {
    const chat = updateChat(newChat(), { ...root, receipt: 'first', answer: 'private assistant text' })
    const next = privateTurn('What about TLS?', chat, 'auto')
    const completed: Turn = { ...next, receipt: 'second', state: 'sources' }
    const after = updateChat(chat, completed)
    const expected = { thread: chat.id, conversation: 'handle', query: 'What about TLS?', parent: 'first', mode: 'continue' }
    expect(turnPayload(chat.id, 'handle', next)).toEqual(expected)
    expect(turnPayload(chat.id, 'handle', privateTurn('', after, 'auto', completed))).toEqual(expected)
    expect(privateTurn('why', after, 'off').parent).toBeUndefined()
    expect(privateTurn('why', { ...after, contextBoundary: completed.id }, 'continue', completed).parent).toBeUndefined()
  })

  it('continues a clarification and never acknowledges an interrupted response', () => {
    const chat = updateChat(newChat(), { ...root, state: 'clarify', receipt: 'question' })
    const reply = privateTurn('طلع Safari', chat, 'auto')
    expect(reply.parent).toBe('question')
    const cancelled = updateChat(chat, { ...reply, state: 'cancelled' })
    expect(privateTurn('next', cancelled, 'auto').parent).toBe('question')
    const fresh = updateChat(chat, { ...privateTurn('help', chat, 'off'), state: 'cancelled' }, true)
    expect(privateTurn('next', fresh, 'auto').parent).toBeUndefined()
  })

  it('keeps confirmed context within the issue and respects cancellation and opting out', () => {
    const detail = startTurn('Only with the firewall enabled', [root], true, undefined, 'continue')
    const completed: Turn = { ...detail, state: 'sources' }
    const turns = [root, completed]
    const follow = startTurn('What about port 443?', turns, true, undefined, 'auto')
    expect(follow.request.previous_question).toBe('Error 522\nOnly with the firewall enabled')
    expect(startTurn('DNSSEC', turns, true, undefined, 'auto').request).toEqual({ query: 'DNSSEC' })
    const fresh = startTurn('The code is 525', turns, false, undefined, 'off')
    expect(startTurn('Why?', [...turns, { ...fresh, state: 'sources' }], true, undefined, 'auto').request)
      .toEqual({ query: 'Why?', previous_question: 'The code is 525' })
    expect(startTurn('Why?', [root, { ...detail, state: 'cancelled' }], true, undefined, 'continue').request)
      .toEqual({ query: 'Why?' })
    expect(startTurn(follow.request.query, turns, false, follow.request, 'off').request)
      .toEqual({ query: 'What about port 443?' })
  })

  it('drops older context at the existing combined limit without cutting the latest literal', () => {
    const last: Turn = {
      ...root,
      request: { query: 'Only over TLSv1.3', previous_question: 'أ'.repeat(1940) },
    }
    const turn = startTurn('What about that timeout on the proxied hostname?', [last], true, undefined, 'auto')
    expect(turn.request.previous_question).toBe('Only over TLSv1.3')
  })

  it('keeps the reset before the fresh turn through clarification and history eviction', () => {
    const original = updateChat(newChat(), root)
    const fresh = startTurn('Help me', [], false, undefined, 'off')
    let chat = updateChat(original, fresh, true)
    expect(chat.contextBoundary).toBe(root.id)
    chat = updateChat(chat, { ...fresh, state: 'clarify' })
    expect(chat.contextBoundary).toBe(root.id)
    expect(chat.turns.map(turn => turn.id)).toEqual([root.id, fresh.id])
    for (let i = 0; i < 29; i++) chat = updateChat(chat, startTurn(String(i), [], true))
    expect(chat.turns).toHaveLength(30)
    expect(chat.turns[0]?.id).toBe(fresh.id)
    expect(chat.turns.some(turn => turn.id === chat.contextBoundary)).toBe(false)
  })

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
