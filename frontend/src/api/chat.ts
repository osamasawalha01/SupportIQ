import { evidenceResult } from './evidence'
import { privatePost } from './owner'
import { turnPayload, type Turn } from '../conversation'

export async function streamTurn(csrf:string,thread:string,handle:string|undefined,turn:Turn,signal:AbortSignal,
  begin:(key:string,monitor:boolean)=>void,update:(turn:Turn)=>void,failed:()=>void,ar:boolean) {
  const start=performance.now()
  const response=await privatePost('chat/turn',csrf,turnPayload(thread,handle,turn),signal)
  if(!response.body || !response.headers.get('content-type')?.startsWith('application/x-ndjson')) throw new Error()
  const reader=response.body.getReader()
  const decoder=new TextDecoder('utf-8',{fatal:true})
  let buffer='',size=0,started=false
  let answer=''
  try {
    while(!signal.aborted) {
      const chunk=await reader.read()
      if(chunk.done || signal.aborted) break
      size+=chunk.value.byteLength
      if(size>256*1024) throw new Error()
      buffer+=decoder.decode(chunk.value,{stream:true})
      const frames=buffer.split('\n')
      buffer=frames.pop()!
      for(const line of frames) {
        const frame=JSON.parse(line)
        const elapsed=Math.round(performance.now()-start)
        if(!started) {
          if(frame.event!=='start'|| typeof frame.conversation!=='string'||(handle&&handle!==frame.conversation)) throw new Error()
          begin(frame.conversation,frame.monitoring===true)
          started=true
        } else if(frame.event==='search'||frame.event==='verify') {
          if(frame.event==='search') turn={...turn,usedContext:frame.used_context===true}
          update({...turn,progress:frame.event==='verify'?(ar?'جارٍ التحقق من الإجابة…':'Checking the answer…'):undefined})
        } else if(frame.event==='greeting'||frame.event==='clarification') {
          if(frame.unsynced) failed()
          update({...turn,receipt:frame.receipt,state:frame.event==='greeting'?'greeting':'clarify',answer:frame.text,elapsed})
          return
        } else if(frame.event==='claim'||frame.event==='clarify') {
          answer+=(answer?'\n':'')+frame.text+(frame.refs?' ['+frame.refs.join(', ')+']':'')
          update({...turn,answer})
        } else if(frame.event==='unavailable') {
          answer=ar?'تعذّر التحقق من الإجابة الآن.':'Answer verification is unavailable.'
        } else if(frame.event==='error') {
          update({...turn,state:'failed',error:frame.code,elapsed})
          return
        } else if(frame.event==='references' && evidenceResult(frame.data,true)) {
          update({...turn,receipt:frame.receipt,state:'sources',answer:answer||undefined,result:frame.data,elapsed})
          return
        } else throw new Error()
      }
    }
    throw new Error()
  } finally { void reader.cancel().catch(()=>{}) }
}
