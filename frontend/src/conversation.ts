import type { EvidenceQuery, EvidenceResult } from './api/generated/evidence/types.gen'
import type { Failure } from './api/evidence'

export type Turn = {
  id: string
  request: EvidenceQuery
  state: 'greeting' | 'clarify' | 'searching' | 'cancelled' | 'failed' | 'sources'
  result?: EvidenceResult
  error?: Failure
  started: number
  elapsed?: number
  answer?: string
  progress?: string
  feedbackStatus?: 'saved' | 'expired'
}

export type Conversation = { id: string; handle?:string; turns: Turn[]; resolved: boolean }

export function newChat(): Conversation {
  return { id: crypto.randomUUID(), turns: [], resolved: false }
}

const greeting = /^(?:hi(?: there)?|hey|hello|good (?:morning|evening|afternoon)|مرحبا+|اهلا(?: وسهلا)?|هلا+|السلام عليكم(?: ورحمة الله(?: وبركاته)?)?|صباح الخير|مساء الخير|يعطيك العافية)$/u
const vague = /^(?:help(?: me)?|i need help|it (?:doesn't|does not) work|مساعدة|ساعدني|بدي مساعدة|مش شغال|لا يعمل)$/u
const follow = /^(?:(?:what about|how about|and|why|how (?:can|do) i (?:fix|check) (?:it|that)|does (?:it|that)|is (?:it|that)|what (?:if|else)|then)(?: |$)|(?:وماذا عن|ماذا عن|طيب|وكيف|وشو|شو اعمل|كيف احلها|كيف اصلحه|ليش|لماذا|وبعدين|وهل)(?: |$))/u

export function startTurn(text: string, turns: Turn[], useContext: boolean, replay?: EvidenceQuery): Turn {
  const query = text.trim()
  const normalized = query.toLowerCase().replace(/[\u064b-\u065f\u0640]/gu, '').replace(/[أإآ]/gu, 'ا')
    .replace(/[\s?!؟.,،!]+$/u, '').replace(/\s+/gu, ' ')
  const previous = [...turns].reverse().find(t => t.state !== 'clarify')
  const topic = previous?.request.previous_question ?? previous?.request.query
  const contextual = useContext && previous?.state === 'sources' && follow.test(normalized)
  const request = replay ?? (contextual && topic ? { query, previous_question: topic } : { query })
  const state = !replay && greeting.test(normalized) ? 'greeting'
    : !replay && (vague.test(normalized) || (!request.previous_question && /^(?:why|how|ليش|لماذا|وبعدين|شو اعمل|كيف احلها)$/u.test(normalized))) ? 'clarify'
      : 'searching'
  return { id: crypto.randomUUID(), request, state, started: Date.now() }
}

export function updateChat(chat: Conversation, turn: Turn): Conversation {
  const last = chat.turns.at(-1)
  const turns = last?.id === turn.id ? chat.turns.slice(0,-1) : chat.turns.slice(-29)
  return { ...chat, resolved: false, turns: [...turns, turn] }
}

export function clearGrant(chats: Conversation[], id: string, status: 'saved' | 'expired') {
  return chats.map(chat => ({
    ...chat,
    turns: chat.turns.map(turn => turn.id === id && turn.result?.feedback
      ? { ...turn, result: { ...turn.result, feedback: null }, feedbackStatus: status }
      : turn),
  }))
}
