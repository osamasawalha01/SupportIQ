import type { Locale, Page } from './navigation'

type Messages = {
  skip: string
  navigation: string
  support: string
  dashboard: string
  language: string
  supportUnavailable: string
  dashboardUnavailable: string
  pageMissing: string
  pages: Record<Page, string>
}

export const messages = {
  en: {
    skip: 'Skip to main content',
    navigation: 'Main navigation',
    support: 'Support',
    dashboard: 'Owner dashboard',
    language: 'العربية',
    supportUnavailable: 'Evidence search is currently available in the local Streamlit app.',
    dashboardUnavailable: 'Use the local Streamlit dashboard for authenticated owner access.',
    pageMissing: 'Page not found',
    pages: {
      support: 'Evidence search',
      overview: 'Overview',
      'retrieval-quality': 'Retrieval quality',
      'knowledge-review': 'Knowledge review',
      'corpus-and-experiments': 'Corpus & experiments',
    },
  },
  ar: {
    skip: 'انتقل إلى المحتوى الرئيسي',
    navigation: 'التنقّل الرئيسي',
    support: 'الدعم',
    dashboard: 'لوحة المالك',
    language: 'English',
    supportUnavailable: 'يمكنك حالياً البحث عن الأدلة في تطبيق Streamlit المحلي.',
    dashboardUnavailable: 'للدخول بصفتك مالك المشروع، استخدم لوحة Streamlit المحلية.',
    pageMissing: 'الصفحة غير موجودة',
    pages: {
      support: 'البحث عن الأدلة',
      overview: 'نظرة عامة',
      'retrieval-quality': 'جودة الاسترجاع',
      'knowledge-review': 'مراجعة المعرفة',
      'corpus-and-experiments': 'مجموعة الوثائق والتجارب',
    },
  },
} satisfies Record<Locale, Messages>
