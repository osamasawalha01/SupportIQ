import type { Conversations, ProviderState, Selection } from './api/generated/dashboard/types.gen'
import type { Locale } from './navigation'
import { supportCopy } from './support-copy'

export function ProviderPanel({ state, locale, save, busy }: {
  state: ProviderState; locale: Locale; save: (choice: Selection) => void; busy: boolean
}) {
  const ar = locale === 'ar'
  return <section className="owner-card space-y-4">
    <h2 className="text-xl font-semibold">{ar ? 'توليد الإجابات معطّل' : 'Answer generation is disabled'}</h2>
    <p>{ar ? 'هذا تفضيل فقط. لم يتأهل أي نموذج. لا تحويل تلقائي ولا طلبات مدفوعة. لم يتم فحص توفر الخدمة السحابية أو الحصة.' :
      'Preference only. No model has qualified. No automatic fallback or paid requests. Cloud availability and quotas are unverified.'}</p>
    <p className="text-ink-muted">{ar ? 'تُضبط المفاتيح على الخادم فقط.' : 'Manage credentials only in the server environment or its private .env file.'}</p>
    {(['disabled','ollama','gemini','openrouter','groq'] as const).map(id => <div key={id} className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0 wrap-anywhere">
        <strong>{id === 'disabled' ? (ar ? 'بدون تفضيل' : 'No preference') : <bdi>{id} · {state.models[id]}</bdi>}</strong>
        {id !== 'disabled' && <p className="text-sm text-ink-muted">{id === 'ollama'
          ? state.configured[id] ? (ar ? 'متاح محليًا' : 'Installed locally') : (ar ? 'لم يتم رصده' : 'Not detected')
          : state.configured[id] ? (ar ? 'المفتاح مضبوط' : 'Key configured') : (ar ? 'المفتاح غير متاح' : 'Key unavailable')}</p>}
      </div>
      <button type="button" className="secondary-action" aria-pressed={state.selected === id}
        disabled={busy || state.selected === id} onClick={() => save(id)}>
        {state.selected === id ? (ar ? 'محدد' : 'Selected') : (ar ? 'اختيار' : 'Select')} <bdi>{id}</bdi>
      </button>
    </div>)}
  </section>
}

export function Monitor({ data, locale, overview, review }: {
  data: Conversations; locale: Locale; overview: boolean; review: boolean
}) {
  const ar = locale === 'ar'
  if (!data.enabled) return <p>{ar ? 'يلزم تفعيل صلاحية المراجعة المحلية.' : 'Local reviewer access is disabled.'}</p>
  const rows = data.rows
  const flagged = rows.filter(r => r.empty_count || r.votes > r.useful)
  const total = (field: 'turns' | 'votes' | 'useful' | 'searches') => rows.reduce((sum,r) => sum+r[field],0)
  const stamp = (s: string) => new Date(s).toLocaleString(locale)
  return <section className="space-y-3">
    <h2 className="text-xl font-semibold">{review ? (ar ? 'بحاجة لمراجعة بشرية' : 'Needs human review') :
      (ar ? 'النشاط الأخير' : 'Recent activity')}</h2>
    <p className="text-sm text-ink-muted">{ar ? 'أحدث ٥٠ محادثة خلال ٣٠ يومًا. قد تظهر عمليات البحث المنفردة كمحادثات. لا يتم حفظ نص الرسائل.' :
      'Latest 50 conversations within 30 days. Standalone searches may appear as single conversations. Message text is not stored.'}</p>
    {review ? <p>{ar ? 'نتائج فارغة أو تقييم سلبي. هذه إشارات للمراجعة وليست فجوات مؤكدة.' :
      'Empty searches or negative feedback suggest possible gaps. Review the sources before changing the knowledge base.'}</p> :
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {[[ar ? 'المحادثات' : 'Conversations', rows.length], [ar ? 'تم الحل' : 'Marked resolved', rows.filter(r=>r.resolved).length],
          [ar ? 'تقييمات مفيدة' : 'Useful votes', total('useful')+' / '+total('votes')], [ar ? 'للمراجعة' : 'Flagged', flagged.length]].map(([title,value]) =>
          <div className="owner-card" key={title}><p>{title}</p><strong className="text-2xl"><bdi>{value}</bdi></strong></div>)}
      </div>}
    {!overview && (review ? flagged : rows).length === 0 && <p>{ar ? 'لا توجد سجلات مطابقة.' : 'No matching records.'}</p>}
    {!overview && (review ? flagged : rows).map(r => <details className="owner-card" key={r.scope}>
      <summary className="cursor-pointer font-medium"><bdi>#{r.scope.slice(0,8)}</bdi> · {stamp(r.updated)} · {r.languages?.join(' / ') || '—'} · {r.turns} {ar ? 'طلبات' : 'requests'} · {r.resolved ? (ar ? 'تم الحل' : 'Resolved') : (ar ? 'مفتوحة' : 'Open')}</summary>
      <dl className="mt-4 grid gap-2 wrap-anywhere sm:grid-cols-2">
        {[[ar ? 'المعرّف' : 'Conversation ID', r.scope],
          [ar ? 'رسائل العميل' : 'Customer messages', r.turns],
          [ar ? 'الردود المكتملة' : 'Completed responses', r.responses],
          [ar ? 'آخر إشارة للمراجعة' : 'Latest review observation', r.latest_signal ?? '—'],
          [ar ? 'البداية' : 'Started',stamp(r.started)],
          [ar ? 'مدة النشاط بالثواني' : 'Activity span (s)', ((Date.parse(r.updated)-Date.parse(r.started))/1000).toFixed(1)],
          [ar ? 'المصدر' : 'Provider', ar ? 'الوثائق فقط' : 'Documentation only'],
          [ar ? 'متوسط زمن البحث بالمللي ثانية' : 'Mean search time (ms)', r.latency_ms ?? '—'],
          [ar ? 'بحث بلا نتائج' : 'Empty searches', r.empty_count+' / '+r.searches],
          [ar ? 'التقييمات' : 'Feedback', r.feedback?.map(code=>supportCopy[locale].codes[code]).join(' · ') || '—'],
          [ar ? 'الأخطاء' : 'Failures', r.failures?.join(' · ') || '—']].map(([title,value]) =>
          <div key={title}><dt className="text-sm text-ink-muted">{title}</dt><dd><bdi>{value}</bdi></dd></div>)}
      </dl>
    </details>)}
  </section>
}
