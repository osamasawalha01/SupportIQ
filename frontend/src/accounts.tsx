import { useState } from 'react'
import type { FormEvent } from 'react'
import { privatePost, OwnerRequestError } from './api/owner'
import { readJson } from './api/evidence'

type Account={id:string;username:string;name:string;active:boolean;temporary:boolean}
type Props={ar:boolean;csrf:string;expired:()=>void}

export function Accounts({ar,csrf,expired,self=false,forced=false}:Props & {self?:boolean;forced?:boolean}) {
  const [users,setUsers]=useState<Account[]>()
  const [message,setMessage]=useState('')
  const [busy,setBusy]=useState(false)
  const [reset,setReset]=useState<Account>()
  const title=self ? (ar?'تغيير كلمة المرور':'Change password') : (ar?'إدارة المستخدمين':'Manage users')
  async function send(action:string,data:Record<string,string>={}) {
    setBusy(true)
    setMessage('')
    try {
      const response=await privatePost('browser-dashboard/'+(self?'password':action==='list'?'users':'manage'),csrf,self?data:{...data,action})
      if(self) { expired(); return }
      const payload=await readJson(response) as {users:Account[]}
      if(!Array.isArray(payload.users)) throw new Error()
      setUsers(payload.users)
      setReset(undefined)
      if(action!=='list') setMessage(ar?'تم الحفظ':'Saved')
    } catch(error) {
      if(error instanceof OwnerRequestError && error.status===401) expired()
      else setMessage(error instanceof OwnerRequestError && error.status===429 ? (ar?'انتظر دقيقة ثم أعد المحاولة.':'Wait one minute and try again.') :
        (ar?'تعذّر الحفظ. تحقق من البيانات.':'Could not complete the request. Check your entries.'))
    } finally {setBusy(false)}
  }
  function submit(e:FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form=e.currentTarget
    const data=Object.fromEntries(new FormData(form)) as Record<string,string>
    form.reset()
    if(data.password!==data.confirm) {setMessage(ar?'كلمتا المرور غير متطابقتين':'Passwords do not match');return}
    delete data.confirm
    if(reset) data.id=reset.id
    void send(reset?'reset':'create',data)
  }
  return <details className="rounded-xl border border-line p-4" open={forced || undefined} onToggle={e=>{
    if(!self && e.currentTarget.open && !users && !busy) void send('list')
  }}>
    <summary className="cursor-pointer font-semibold">{title}</summary>
    {self && <p>{ar?'اختر كلمة مرور جديدة، ثم سجّل الدخول مجددًا.':'Choose a new password, then sign in again.'}</p>}
    {reset && <p><bdi>{reset.username}</bdi> <button type="button" className="underline" onClick={()=>setReset(undefined)}>{ar?'إلغاء':'Cancel'}</button></p>}
    <form key={reset?.id ?? 'new'} className="grid max-w-md gap-3 py-4" onSubmit={submit}>
      {self ? <label>{ar?'كلمة المرور الحالية':'Current password'}<input className="field" name="current" required maxLength={64} type="password" autoComplete="current-password"/></label> :
        !reset && <>
        <label>{ar?'الاسم الكامل':'Full name'}<input className="field" name="name" dir="auto" required maxLength={96}/></label>
        <label>{ar?'اسم المستخدم':'Username'}<input className="field" name="username" dir="auto" required minLength={3} maxLength={48} autoComplete="off"/></label></>}
      <label>{self?(ar?'كلمة مرور جديدة':'New password'):(ar?'كلمة مرور مؤقتة':'Temporary password')} (15–64)
        <input className="field" name="password" type="password" required minLength={15} maxLength={64} autoComplete="new-password"/></label>
      <label>{ar?'تأكيد كلمة المرور':'Confirm password'}<input className="field" name="confirm" type="password" required maxLength={64} autoComplete="new-password"/></label>
      <button className="primary-action" disabled={busy}>{self||reset?(ar?'حفظ':'Save'):(ar?'إنشاء مستخدم':'Create user')}</button>
    </form>
    <p role="status">{message}</p>
    {users?.map(u=><div key={u.id} className="flex flex-wrap items-center gap-3 border-t border-line py-3">
      <bdi className="break-all">{u.name} · {u.username}</bdi>
      {u.temporary && <span>{ar?'كلمة مرور مؤقتة':'Temporary password'}</span>}
      <button className="secondary-action" disabled={busy} onClick={()=>void send(u.active?'deactivate':'activate',{id:u.id})}>
        {u.active?(ar?'تعطيل':'Deactivate'):(ar?'تفعيل':'Activate')}</button>
      <button className="secondary-action" disabled={busy} onClick={()=>setReset(u)}>{ar?'إعادة تعيين كلمة المرور':'Reset password'}</button>
    </div>)}
  </details>
}
