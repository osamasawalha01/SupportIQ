import type { FeedbackCode } from './api/generated/evidence/types.gen'

export const feedbackCodes = ['useful', 'irrelevant_evidence', 'missing_detail', 'wrong_language', 'citation_issue'] as const satisfies readonly FeedbackCode[]

export const supportCopy = {
  en: {
    compute: 'Search device', cudaUnavailable: 'NVIDIA CUDA is unavailable. Check the driver and CUDA installation or restart in CPU mode.',
    label: 'What do you need help with?', placeholder: 'For example, how do I troubleshoot Error 522?',
    search: 'Search evidence', searching: 'Searching Cloudflare documentation…', cancel: 'Cancel search',
    invalid: 'Enter a question of 1 to 2,000 characters.', empty: 'No eligible evidence found. Try a more specific question.',
    busy: 'Search is busy. Try again in a moment.', timeout: 'Search timed out. Try again in a moment.',
    unavailable: 'Search is unavailable. Check the local evidence service and try again.',
    error: 'The evidence service returned an unexpected response. Try again.',
    results: 'Evidence results', official: 'Cloudflare documentation', provenance: 'Pinned source ranges',
    feedback: 'Feedback', reason: 'Feedback reason', select: 'Choose a reason', citation: 'Citation', general: 'General feedback',
    send: 'Send feedback', retry: 'Retry the same feedback', sending: 'Sending feedback…', saved: 'Feedback saved.',
    expired: 'This feedback grant expired or was revoked. Search again to send feedback.',
    conflict: 'Feedback already exists for this search.', citationUnavailable: 'This citation is unavailable for feedback.',
    unconfirmed: 'The save could not be confirmed. You can retry the same feedback.',
    codes: { useful: 'Useful', irrelevant_evidence: 'Irrelevant evidence', missing_detail: 'Missing detail', wrong_language: 'Wrong language', citation_issue: 'Citation issue' },
  },
  ar: {
    compute: 'جهاز تشغيل البحث', cudaUnavailable: 'تقنية NVIDIA CUDA غير متاحة. تحقق من برنامج التشغيل وتثبيت CUDA أو أعد التشغيل في وضع CPU.',
    label: 'بماذا تحتاج إلى مساعدة؟', placeholder: 'مثلاً، كيف أشخّص الخطأ 522؟',
    search: 'ابحث عن الأدلة', searching: 'جارٍ البحث في وثائق Cloudflare…', cancel: 'ألغِ البحث',
    invalid: 'أدخل سؤالاً يتراوح طوله بين حرف واحد و٢٠٠٠ حرف.', empty: 'لم يُعثر على أدلة مؤهلة للعرض. جرّب سؤالاً أكثر تحديداً.',
    busy: 'خدمة البحث مشغولة. حاول مجدداً بعد قليل.', timeout: 'انتهت مهلة البحث. حاول مجدداً بعد قليل.',
    unavailable: 'خدمة البحث غير متاحة. تحقّق من تشغيل الخدمة المحلية وحاول مجدداً.',
    error: 'أعادت خدمة البحث استجابة غير متوقعة. حاول مجدداً.',
    results: 'نتائج البحث', official: 'وثائق Cloudflare', provenance: 'أسطر المصدر في الإصدار المثبّت',
    feedback: 'ملاحظاتك', reason: 'سبب الملاحظة', select: 'اختر سبباً', citation: 'المصدر المشار إليه', general: 'ملاحظة عامة',
    send: 'أرسل الملاحظة', retry: 'أعد إرسال الملاحظة نفسها', sending: 'جارٍ إرسال الملاحظة…', saved: 'حُفظت الملاحظة.',
    expired: 'انتهت صلاحية الإذن بإرسال الملاحظة أو أُلغي. ابحث مجدداً لإرسالها.',
    conflict: 'سبق إرسال ملاحظة لهذا البحث.', citationUnavailable: 'لا يمكن إرفاق هذا المصدر بالملاحظة.',
    unconfirmed: 'تعذّر تأكيد حفظ الملاحظة. يمكنك إعادة إرسالها كما هي.',
    codes: { useful: 'مفيد', irrelevant_evidence: 'أدلة غير ذات صلة', missing_detail: 'تفصيل مفقود', wrong_language: 'لغة غير مناسبة', citation_issue: 'مشكلة في الإحالة إلى المصدر' },
  },
}
