import type { EvidenceQuery, EvidenceResult } from './api/generated/evidence/types.gen'
import type { Failure } from './api/evidence'

export type Turn = {
  id: string
  receipt?: string
  parent?: string
  mode?: 'auto' | 'continue' | 'fresh'
  usedContext?: boolean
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

export type Conversation = { id: string; handle?:string; turns: Turn[]; resolved: boolean; contextBoundary?: string }
export type ContextMode = 'auto' | 'continue' | 'off'

export function newChat(): Conversation {
  return { id: crypto.randomUUID(), turns: [], resolved: false }
}

const greeting = /^(?:hi(?: there)?|hey|hello|good (?:morning|evening|afternoon)|مرحبا+|اهلا(?: وسهلا)?|هلا+|السلام عليكم(?: ورحمة الله(?: وبركاته)?)?|صباح الخير|مساء الخير|يعطيك العافية)$/u
const vague = /^(?:help(?: me)?|i need help|it (?:doesn't|does not) work|مساعدة|ساعدني|بدي مساعدة|مش شغال|لا يعمل)$/u
const follow = /^(?:(?:what about|how about|and|why|how (?:can|do) i (?:fix|check) (?:it|that)|does (?:it|that)|is (?:it|that)|what (?:if|else)|then)(?: |$)|(?:وماذا عن|ماذا عن|طيب|وكيف|وشو|شو اعمل|كيف احلها|كيف اصلحه|ليش|لماذا|وبعدين|وهل)(?: |$))/u

export function startTurn(text: string, turns: Turn[], useContext: boolean, replay?: EvidenceQuery, mode?: ContextMode): Turn {
  const query = text.trim()
  const normalized = query.toLowerCase().replace(/[\u064b-\u065f\u0640]/gu, '').replace(/[أإآ]/gu, 'ا')
    .replace(/[\s?!؟.,،!]+$/u, '').replace(/\s+/gu, ' ')
  const previous = [...turns].reverse().find(t => t.state !== 'clarify')
  const topic = previous?.request.previous_question ?? previous?.request.query
  const contextual = useContext && previous?.state === 'sources' && follow.test(normalized)
  if (mode !== undefined) {
    // This local hint selects continuity only. No prior text is sent to private chat.
    const prior = useContext && replay ? replay.previous_question
      : useContext && previous?.state === 'sources' && (contextual || mode === 'continue')
        ? [previous.request.previous_question, previous.request.query].filter(Boolean).join('\n')
        : undefined
    let context = prior
    if (context && Array.from(context + '\n' + query).length > 2000) {
      const recent = replay ? undefined : previous?.request.query
      context = recent && Array.from(recent + '\n' + query).length <= 2000 ? recent : undefined
    }
    return {
      id: crypto.randomUUID(), request: context ? { query, previous_question: context } : { query },
      state: 'searching', started: Date.now(),
    }
  }
  const request = replay ?? (contextual && topic ? { query, previous_question: topic } : { query })
  const state = !replay && greeting.test(normalized) ? 'greeting'
    : !replay && (vague.test(normalized) || (!request.previous_question && /^(?:why|how|ليش|لماذا|وبعدين|شو اعمل|كيف احلها)$/u.test(normalized))) ? 'clarify'
      : 'searching'
  return { id: crypto.randomUUID(), request, state, started: Date.now() }
}

export function privateTurn(text: string, chat: Conversation, mode: ContextMode, replay?: Turn): Turn {
  const boundary = chat.turns.findIndex(t => t.id === chat.contextBoundary)
  const history = chat.turns.slice(boundary + 1)
  const fresh = mode === 'off' || chat.resolved || Boolean(replay && !history.includes(replay))
  const turn = startTurn(replay?.request.query ?? text, history, !fresh, replay?.request, mode)
  const last = history.at(-1)
  return {
    ...turn,
    request: { query: turn.request.query },
    parent: fresh ? undefined : replay ? replay.parent : last?.receipt ?? last?.parent,
    mode: fresh ? 'fresh' : replay ? replay.mode : mode === 'continue' || turn.request.previous_question ? 'continue' : 'auto',
  }
}

export function turnPayload(thread: string, conversation: string | undefined, turn: Turn) {
  return { query: turn.request.query, conversation, thread, parent: turn.parent, mode: turn.mode }
}

export function updateChat(chat: Conversation, turn: Turn, resetContext = false): Conversation {
  const last = chat.turns.at(-1)
  const turns = last?.id === turn.id ? chat.turns.slice(0,-1) : chat.turns.slice(-29)
  return {
    ...chat,
    resolved: false,
    contextBoundary: resetContext ? last?.id : chat.contextBoundary,
    turns: [...turns, turn],
  }
}

export function clearGrant(chats: Conversation[], id: string, status: 'saved' | 'expired') {
  return chats.map(chat => ({
    ...chat,
    turns: chat.turns.map(turn => turn.id === id && turn.result?.feedback
      ? { ...turn, result: { ...turn.result, feedback: null }, feedbackStatus: status }
      : turn),
  }))
}
