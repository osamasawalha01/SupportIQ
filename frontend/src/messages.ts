import type { Locale, Page } from './navigation'

type Messages = {
  skip: string
  navigation: string
  support: string
  dashboard: string
  language: string
  pageMissing: string
  pages: Record<Page, string>
}

export const messages = {
  en: {
    skip: 'Skip to main content',
    navigation: 'Main navigation',
    support: 'Support',
    dashboard: 'Admin dashboard',
    language: 'العربية',
    pageMissing: 'Page not found',
    pages: {
      support: 'Support chat',
      overview: 'Overview',
      conversations: 'Conversations',
      settings: 'System settings',
      'retrieval-quality': 'Retrieval quality',
      'knowledge-review': 'Knowledge review',
      'corpus-and-experiments': 'Corpus & experiments',
    },
  },
  ar: {
    skip: 'انتقل إلى المحتوى الرئيسي',
    navigation: 'التنقّل الرئيسي',
    support: 'الدعم',
    dashboard: 'لوحة الإدارة',
    language: 'English',
    pageMissing: 'الصفحة غير موجودة',
    pages: {
      support: 'محادثة الدعم',
      overview: 'نظرة عامة',
      conversations: 'المحادثات',
      settings: 'إعدادات النظام',
      'retrieval-quality': 'جودة الاسترجاع',
      'knowledge-review': 'مراجعة المعرفة',
      'corpus-and-experiments': 'مجموعة الوثائق والتجارب',
    },
  },
} satisfies Record<Locale, Messages>
