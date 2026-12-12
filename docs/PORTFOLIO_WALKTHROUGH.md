# SupportIQ bilingual walkthrough

This no-install walkthrough describes the evidence-first workflow with synthetic, public support questions. The examples are illustrative. The linked receipts report the measured development evidence separately.

| Step | English | العربية |
| --- | --- | --- |
| Ask a public support question | Search for “What does Cloudflare Error 522 mean?” | ابحث عن «ماذا يعني خطأ Cloudflare 522؟» |
| Inspect evidence | Read the ranked excerpts. Compare the browser’s source headings and the excerpt context before drawing a conclusion. | اقرأ المقتطفات المرتبة، وقارن عناوين المصادر وسياق كل مقتطف قبل استخلاص النتيجة. |
| Verify the source | Open a Cloudflare documentation link or expand the pinned source ranges to review the exact source version and lines. | افتح رابط وثائق Cloudflare أو راجع نطاق الأسطر المثبّت للتحقق من إصدار المصدر والأسطر المعروضة. |
| Review quality | The owner dashboard separates historical retrieval quality, corpus identity and synthetic experiments from privacy-protected operational metrics. | تفصل لوحة المالك بين نتائج الاسترجاع السابقة وإصدار مجموعة الوثائق والتجارب الاصطناعية، وبين مؤشرات التشغيل المحمية. |

The selected hybrid search combines BM25 and Qwen3 using reciprocal rank fusion. The 3,000-estimated-token profile covered all required evidence in 99/120 answerable development formulations and 30/48 multi-document formulations in fixed-ranking replay. Independent adjudication and held-out testing remain pending. [Development evaluation](https://github.com/osamasawalha01/SupportIQ/blob/c6f2770e45af799dfc99099b982ca359052da2e6/docs/STAGE_4_2_DEVELOPMENT_EVALUATION.md)

تجمع إعدادات البحث بين BM25 وQwen3. تقيس النتائج المذكورة تغطية الأدلة على مجموعة التطوير. التقييم المستقل والتقييم على مجموعة اختبار محجوزة ما زالا مؤجلين. يدعم التطبيق عملية بحث نشطة واحدة، ويعرض الأدلة مع تعطيل الإجابات المولّدة والفحوصات المباشرة.

The supported product presents evidence with generation and live diagnostics disabled. The verified native capacity is one active search with explicit busy responses. See the [Windows quickstart](../QUICKSTART.md) to run it locally.
