# SupportIQ no-install product walkthrough

Follow this walkthrough entirely on GitHub. The images are captured from the React application during earlier browser verification. Each caption identifies whether the application used a browser fixture or a disposable native service. The [Windows quickstart](../QUICKSTART.md) is the separate route for running the app.

اقرأ هذه الجولة على GitHub دون تثبيت. تعرض الصور واجهة React أثناء اختبارات سابقة، ويبيّن وصف كل صورة مصدر البيانات المستخدمة فيها.

## 1. Search for Cloudflare Error 522

In English, enter **What causes Error 522?** In Arabic, switch to **العربية** and enter **ما سبب الخطأ 522؟**. A successful search shows ranked evidence cards. Inspect the title, section, excerpt, and attribution. The Arabic view arranges interface controls right-to-left while preserving English source text and technical identifiers. The app does not generate a reply.

ابحث عن **ما سبب الخطأ 522؟**، ثم اقرأ المقتطفات بالترتيب. تظهر الواجهة من اليمين إلى اليسار، مع الحفاظ على نص المصدر والمعرّفات التقنية.

| English desktop | العربية على شاشة ضيقة |
| --- | --- |
| ![English React evidence search with expanded pinned source range](media/portfolio/evidence-en.png) | ![واجهة البحث العربية تعرض مقتطفاً إنجليزياً ورابطاً مثبتاً للمصدر](media/portfolio/evidence-ar.png) |

*Phase 5.2 browser captures with seeded fixture responses. The source paths and snippets visible in the fixtures are UI examples. The final standalone Windows smoke separately checked 11 English and 12 Arabic live evidence cards against the verified corpus. [Browser verification](STAGE_5_2_EVIDENCE_WEB.md) · [Standalone smoke](STAGE_7_2_PORTFOLIO_PACKAGE.md#final-phase-72-candidate)*

## 2. Inspect the citation and report a problem

The runtime card offers a canonical Cloudflare page for general reading and **Pinned source ranges** for verifying a quote against its source revision. Expand the ranges to inspect the file and line numbers. A result with no eligible evidence leaves the question unresolved. With optional persistence enabled and an observation saved, the interface offers structured feedback and lets the user select the relevant citation. There is no free-text feedback collection. [Pinned Error 522 source from the standalone smoke](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-522.mdx#L9-L13)

افتح **أسطر المصدر في الإصدار المثبّت** لمراجعة النص في موضعه. إذا كان حفظ السجلات مفعّلاً ونجح، يمكنك اختيار سبب محدد للملاحظة وربطه بمصدر معروض. غياب الأدلة المؤهّلة لا يحسم ما إذا كان السؤال مدعوماً.

## 3. Read the owner dashboard

The authenticated owner view is separate from public search. **Overview** shows operational disclosure status. **Retrieval Quality** shows historical scores and denominators. **Knowledge Review** shows authorized aggregate signals. **Corpus & Experiments** identifies the corpus and evaluation receipts. Suppressed, disabled, and unavailable measurements have distinct states. The dashboard can show verified historical views with PostgreSQL off.

من **لوحة المالك**، انتقل بين **نظرة عامة** و**جودة الاسترجاع** و**مراجعة المعرفة** و**مجموعة الوثائق والتجارب**. تعرض اللوحة النتائج السابقة ومؤشرات التشغيل في أقسام منفصلة.

| English owner overview | نظرة عامة بالعربية |
| --- | --- |
| ![English owner dashboard showing a disclosed 3 of 7 synthetic cohort](media/portfolio/dashboard-en.png) | ![لوحة المالك بالعربية تعرض مثالاً اصطناعياً لمؤشر التشغيل](media/portfolio/dashboard-ar.png) |

*English capture from the native HTTPS browser trial with a disposable synthetic PostgreSQL cohort. Arabic capture from a separate browser fixture. Neither cohort represents customer activity or production usage. [Owner gateway acceptance](STAGE_5_3_OWNER_WEB.md#native-dashboard-trial)*

## 4. Follow a knowledge-gap review

For a synthetic example, take an insufficient-evidence report on an Error 522 search. When authorized, the operator can trace the stored signal to a deterministic review bucket in the reviewer workflow. Inspect the pinned source and reproduce the issue. Record a controlled disposition, such as a retrieval problem or a confirmed corpus gap. Confirming a gap requires a release-matched reproduction, verified source section, and owner judgment. Manual merges require explicit authorization. The React dashboard reports review aggregates. Case mutations are handled through the separate reviewer workflow, and corpus changes require the normal release procedure.

بلاغ نقص الأدلة إشارة للمراجعة. يراجع المالك المصدر المثبّت ويعيد إنتاج المشكلة لتمييز خلل الاسترجاع عن نقص محتوى الوثائق. لا تُعدّل مجموعة الوثائق تلقائياً.

See the [review repository lifecycle](STAGE_4_4_PHASE_3.md) and the [frozen-retrieval integration trial](STAGE_4_6_ACCEPTANCE.md) that exercised the same observation through feedback, review, and reporting.

## 5. Choose a compute device

The operator chooses **Auto**, **CPU**, or **NVIDIA CUDA** at setup and startup. Auto uses compatible CUDA when available and otherwise selects CPU. Explicit CUDA on an incompatible installation reports an actionable startup error. Restart the service to change devices. In either language, the search UI shows the effective device, which is also returned by readiness. The saved standalone smoke verified the CPU indicator in both views. The earlier screenshots above predate this control.

اختر الجهاز عند بدء التشغيل. يستخدم الوضع **تلقائي** CUDA إذا كان متوافقاً، وإلا يستخدم المعالج المركزي. تعرض الواجهة الجهاز المستخدم فعلياً، ويتطلب تغييره إعادة تشغيل الخدمة.

See the [quickstart device instructions](../QUICKSTART.md#prepare-the-inputs) and [five accepted selection scenarios](STAGE_7_2_ACCEPTANCE_GATES.md#completed-native-comparison).

## What the evidence supports

The promoted profile reached 99/120 overall and 30/48 (62.5%) multi-document complete evidence coverage on development replay. The four language formulations within each scenario are paired. Independent benchmark adjudication is pending, and sealed held-out evaluation is deferred. The verified native capacity is one active evidence search. Generated answers remain disabled. Diagnostics are off by default, and controlled live diagnostic acceptance is deferred. [Engineering case study](ENGINEERING_CASE_STUDY.md) · [Release provenance](PORTFOLIO_RELEASE_PROVENANCE.md)
