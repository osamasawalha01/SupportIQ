# Development benchmark review worksheet

Version `cloudflare-v2.0.0` on corpus `cf-1c3060114ded4dc19eb6b2240709aaaabf5e3796b3094a4b8064d084284b9249`.

All scenarios are synthetic and AI-assisted. On December 1, 2026, the project owner accepted all 60 cases based on the AI-assisted technical, multilingual, and scenario-family review. No cases were excluded or rejected. The owner did not conduct an independent manual review.
The checkboxes below are for independent human validation, which remains pending. Check the response action, all four prompts, required facts and evidence options. Cross-split leakage verification is deferred with Stage 1.8.3. [Decision D014](../../../docs/DECISIONS.md#stage-18-closeout)

Exact prepared excerpts and checksums are in the [versioned dataset](../../../data/benchmark/cloudflare-development-v2.0.0.json). The [unsupported coverage ledger](unsupported-coverage.json) lists the search terms, closest prepared excerpts, and the specific reasons they fall short.
Cloudflare documentation excerpts are attributed to Cloudflare and contributors under CC BY 4.0. The release preserves the upstream notices.

## dns-proxied-ttl

**Expected action** `answer` · **Type** `straightforward` · **Topic** dns · **Family** `dns-stale-observations`

- **English** Our web record is proxied and the dashboard locks TTL to Auto. What is its DNS TTL, and can a laptop still show the old result more than five minutes after a change?
- **MSA** سجل موقعنا يمر عبر وكيل Cloudflare، وتعرض اللوحة TTL على Auto دون إمكانية تعديله. ما مدة TTL لهذا السجل؟ وهل يمكن أن يظل الحاسوب يتلقى الرد القديم بعد مرور أكثر من خمس دقائق على التغيير؟
- **Jordanian Arabic** سجل الموقع عنا بروكسي واللوحة مخلّية TTL على Auto وما بقدر أغيّرها. قديش مدة TTL، وممكن اللابتوب يضل يورجيني الرد القديم بعد أكثر من خمس دقايق؟
- **Mixed Arabic–English** عنا proxied web record والdashboard مقيّدة TTL على Auto. شو قيمة DNS TTL، وممكن الlaptop يضل شايف old result بعد أكثر من خمس دقايق؟

Protected literals `TTL`

**Required facts and evidence options**

- `f1` A proxied record uses the uneditable Auto DNS TTL of 300 seconds. (evidence `p1`)
- `f2` The local DNS cache can make a record change appear to take longer than five minutes. (evidence `p2`)

**Pinned evidence**

- `p1` [src/content/docs/dns/manage-dns-records/reference/ttl.mdx lines 20–20](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/manage-dns-records/reference/ttl.mdx#L20-L20) · [canonical article](https://developers.cloudflare.com/dns/manage-dns-records/reference/ttl/) · 1 core chunk(s)
- `p2` [src/content/docs/dns/manage-dns-records/reference/ttl.mdx lines 25–25](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/manage-dns-records/reference/ttl.mdx#L25-L25) · [canonical article](https://developers.cloudflare.com/dns/manage-dns-records/reference/ttl/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-delegated-record

**Expected action** `answer` · **Type** `straightforward` · **Topic** dns · **Family** `dns-parent-delegation`

- **English** An NS delegation exists for lab.example.com in our parent zone. I edited a stored web record below that name in the parent, but the public answer did not move. Which zone should I edit?
- **MSA** يوجد تفويض NS للنطاق lab.example.com في المنطقة الأم. عدّلت سجل الموقع المخزّن تحت ذلك الاسم في المنطقة الأم، لكن الرد العام لم يتغيّر. في أي منطقة أعدّل السجل؟
- **Jordanian Arabic** عاملين تفويض NS لـ lab.example.com بالـzone الأم. عدّلت سجل الموقع المخزّن تحت الاسم بالأم بس الرد اللي برا ما تغيّر. بأي zone لازم أعدّله؟
- **Mixed Arabic–English** عنا NS delegation لـ lab.example.com بالـparent zone. غيّرت web record تحت الاسم بالـparent بس الpublic DNS answer ما تغيّر. وين لازم أعمل الedit؟

Protected literals `NS`

**Required facts and evidence options**

- `f1` The delegation makes the delegated nameservers authoritative below the cut. A record stored there in the parent remains visible in storage but does not provide the authoritative answer. Update the record in the delegated child zone. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/dns/manage-dns-records/reference/shadowed-records.mdx lines 11–11](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/manage-dns-records/reference/shadowed-records.mdx#L11-L11) · [canonical article](https://developers.cloudflare.com/dns/manage-dns-records/reference/shadowed-records/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-verification-flatten

**Expected action** `answer` · **Type** `straightforward` · **Topic** dns · **Family** `dns-verification-flatten`

- **English** A partner verifies our site by reading a CNAME. The record is DNS only, but we enabled zone-wide flattening and verification now fails. What setting should we check while keeping the record DNS only?
- **MSA** يتحقق شريك من موقعنا بقراءة CNAME. السجل في وضع DNS only، لكننا فعّلنا التسطيح لكل سجلات المنطقة وفشل التحقق بعدها. ما الإعداد الذي نفحصه مع إبقاء السجل في وضع DNS only؟
- **Jordanian Arabic** الشريك بده يقرأ CNAME ليتحقق من موقعنا. السجل DNS only، بس من لما شغّلنا التسطيح على كل المنطقة صار يفشل. شو الإعداد اللي نفحصه ونخلّي السجل DNS only؟
- **Mixed Arabic–English** الpartner بقرأ CNAME للverification. السجل DNS only، بس من بعد ما شغّلنا zone-wide flattening بطل ينجح. شو نراجع ونخلّي السجل DNS only؟

Protected literals `CNAME`

**Required facts and evidence options**

- `f1` Disable flattening for all CNAME records and confirm Flatten is off for the verification record. Keep its proxy status DNS only. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx lines 35–36](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/manage-dns-records/troubleshooting/cname-domain-verification.mdx#L35-L36) · [canonical article](https://developers.cloudflare.com/dns/manage-dns-records/troubleshooting/cname-domain-verification/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-disable-signing

**Expected action** `answer` · **Type** `straightforward` · **Topic** dns · **Family** `dns-parent-dnssec`

- **English** We turned off DNSSEC and see pending-disabled. The registrar still lists a DS record and queries still show RRSIG. Does that combination mean the dashboard is stuck or is it expected?
- **MSA** عطّلنا DNSSEC وتظهر حالة pending-disabled. ما زال المُسجّل يعرض سجل DS، وما زالت الاستعلامات تُظهر RRSIG. هل هذا متوقع أم أن لوحة التحكم عالقة؟
- **Jordanian Arabic** طفّينا DNSSEC وطلع pending-disabled. عند المسجّل لسه مبين سجل DS والاستعلامات لسه بتطلع RRSIG. هاد طبيعي ولا الحالة علقت؟
- **Mixed Arabic–English** طفّينا DNSSEC والـstatus صار pending-disabled. لسه في DS عند الـregistrar والـqueries بتجيب RRSIG. هاد expected ولا الـdashboard stuck؟

Protected literals `pending-disabled`, `DS`, `RRSIG`

**Required facts and evidence options**

- `f1` The pending-disabled state means DNSSEC has been disabled in Cloudflare while the DS record is still at the registrar. (evidence `p1`)
- `f2` Cloudflare still signs the zone and serves RRSIG in pending-disabled, so that observation alone is expected. (evidence `p2`)

**Pinned evidence**

- `p1` [src/content/docs/dns/dnssec/dnssec-states.mdx lines 18–18](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/dnssec/dnssec-states.mdx#L18-L18) · [canonical article](https://developers.cloudflare.com/dns/dnssec/dnssec-states/) · 1 core chunk(s)
- `p2` [src/content/docs/dns/dnssec/dnssec-states.mdx lines 29–29](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/dnssec/dnssec-states.mdx#L29-L29) · [canonical article](https://developers.cloudflare.com/dns/dnssec/dnssec-states/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-web-mail-cutover

**Expected action** `answer` · **Type** `multi_document` · **Topic** dns · **Family** `dns-mail-delivery`

- **English** Our new setup has separate A records for the web app and the mail server. With no Spectrum, we want the app's HTTP routed through Cloudflare but direct delivery to the mail server over SMTP on port 25. Which proxy setting belongs on each, and what should DNS expose for the mail host?
- **MSA** لدينا سجلا A منفصلان لتطبيق الويب وخادم البريد، ولا نستخدم Spectrum. نريد تمرير HTTP للتطبيق عبر Cloudflare مع تسليم البريد إلى خادمه مباشرةً باستخدام SMTP على المنفذ 25. ما وضع البروكسي لكل سجل، وماذا يعيد DNS لاسم خادم البريد؟
- **Jordanian Arabic** عنا سجلين A منفصلين، واحد للتطبيق وواحد لسيرفر البريد، وما عنا Spectrum. بدنا HTTP للتطبيق يمرّ من Cloudflare والبريد يروح مباشر بـ SMTP على بورت 25. كيف نضبط البروكسي لكل واحد وشو لازم يرجّع DNS للبريد؟
- **Mixed Arabic–English** عنا separate A records للweb app والmail server، بدون Spectrum. بدنا HTTP يمر من Cloudflare وSMTP على port 25 يروح direct. شو الـproxy status لكل record وشو بيرجّع DNS للـmail host؟

Protected literals `HTTP`, `SMTP`, `25`, `A`

**Required facts and evidence options**

- `f1` Proxy the web A record so HTTP passes through Cloudflare. A DNS-only record instead returns the origin's real address. (evidence `p1`)
- `f2` Keep the mail A record DNS only so SMTP on port 25 is delivered directly without Spectrum. Together with the proxy-mode behavior, the DNS answer for that mail record is the mail origin address. (evidence `p1 + p2`)

**Pinned evidence**

- `p1` [src/content/docs/dns/proxy-status/index.mdx lines 18–18](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/proxy-status/index.mdx#L18-L18) · [canonical article](https://developers.cloudflare.com/dns/proxy-status/) · 1 core chunk(s)
- `p2` [src/content/docs/dns/troubleshooting/email-issues.mdx lines 99–99](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/troubleshooting/email-issues.mdx#L99-L99) · [canonical article](https://developers.cloudflare.com/dns/troubleshooting/email-issues/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-wildcard-tls-depth

**Expected action** `answer` · **Type** `multi_document` · **Topic** dns · **Family** `dns-wildcard-tls-depth`

- **English** On a full setup we have a proxied *.example.com record, no explicit record below it, and only Universal SSL. Before publishing qa.shop.example.com, will the wildcard resolve the deeper name, and does that also make its certificate valid?
- **MSA** في إعداد كامل لدينا سجل *.example.com مفعّل عليه البروكسي، ولا توجد سجلات صريحة تحته، ونستخدم Universal SSL فقط. قبل نشر qa.shop.example.com، هل يحلّ السجل الشامل الاسم الأعمق، وهل يكفي ذلك لجعل شهادته صالحة؟
- **Jordanian Arabic** عنا إعداد كامل وسجل *.example.com بروكسي وما في سجل محدد تحته، ومعنا بس Universal SSL. قبل ما ننشر qa.shop.example.com، الوايلدكارد بحلّ الاسم الأعمق؟ وهل هيك شهادته بتصير صالحة؟
- **Mixed Arabic–English** عنا full setup مع proxied *.example.com وما في explicit records تحته، وبس Universal SSL. قبل launch لـ qa.shop.example.com، هل الـwildcard بحل الاسم الأعمق وهل هاد كافي للـcertificate؟

Protected literals `*.example.com`, `qa.shop.example.com`, `Universal SSL`

**Required facts and evidence options**

- `f1` With no applicable more-specific record, the DNS wildcard can cover deeper labels. (evidence `p1`)
- `f2` In a full setup, Universal SSL alone covers the apex and first-level subdomains. The deeper hostname can resolve successfully and still need separate certificate coverage. (evidence `p1 + p2`)

**Pinned evidence**

- `p1` [src/content/docs/dns/manage-dns-records/reference/wildcard-dns-records.mdx lines 56–56](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/manage-dns-records/reference/wildcard-dns-records.mdx#L56-L56) · [canonical article](https://developers.cloudflare.com/dns/manage-dns-records/reference/wildcard-dns-records/) · 1 core chunk(s)
- `p2` [src/content/docs/ssl/edge-certificates/universal-ssl/limitations.mdx lines 26–26](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/edge-certificates/universal-ssl/limitations.mdx#L26-L26) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/universal-ssl/limitations/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-signed-delegation-move

**Expected action** `answer` · **Type** `multi_document` · **Topic** dns · **Family** `dns-parent-dnssec`

- **English** We're moving a signed domain to Cloudflare. The registrar panel says it saved the delegation, but Cloudflare still shows Pending Nameserver Update. How can we check what the parent actually published, and what must the DS match if Cloudflare uses a different KSK?
- **MSA** ننقل نطاقاً موقّعاً إلى Cloudflare. تُظهر لوحة المُسجّل أن التفويض حُفظ، لكن Cloudflare لا يزال يعرض Pending Nameserver Update. كيف نتحقق مما نشرته المنطقة الأم فعلاً؟ وما الذي يجب أن يطابقه سجل DS إذا استخدمت Cloudflare مفتاح KSK مختلفاً؟
- **Jordanian Arabic** بننقل نطاق موقّع لـ Cloudflare. لوحة المسجّل بتحكي إنها حفظت التفويض، بس Cloudflare لسه Pending Nameserver Update. كيف نتأكد شو نشرته المنطقة الأم فعلاً؟ وشو لازم يطابق سجل DS لو Cloudflare بتستخدم مفتاح KSK مختلف؟
- **Mixed Arabic–English** بننقل signed domain لـ Cloudflare. الـregistrar UI بحكي saved بس لسه Pending Nameserver Update. كيف نفحص الـparent delegation الفعلي؟ وشو لازم الـDS يطابق إذا Cloudflare بتستخدم KSK مختلف؟

Protected literals `Pending Nameserver Update`, `DS`, `KSK`

**Required facts and evidence options**

- `f1` Check the nameservers the parent actually returns against the exact assigned set. Use dig +trace or query a TLD nameserver directly; the registrar panel only shows the requested state. (evidence `p1 + p2 + p3 or p1 + p4 + p3`)
- `f2` The parent's DS contains a hash of the KSK used in the validation chain. A DS for the old provider's KSK cannot validate a different Cloudflare KSK, even when the parent delegation points to Cloudflare. (evidence `p5`)

**Pinned evidence**

- `p1` [src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx lines 44–44](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx#L44-L44) · [canonical article](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/pending-nameservers/) · 1 core chunk(s)
- `p2` [src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx lines 50–50](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx#L50-L50) · [canonical article](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/pending-nameservers/) · 1 core chunk(s)
- `p3` [src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx lines 99–100](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx#L99-L100) · [canonical article](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/pending-nameservers/) · 1 core chunk(s)
- `p4` [src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx lines 74–74](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/zone-setups/troubleshooting/pending-nameservers.mdx#L74-L74) · [canonical article](https://developers.cloudflare.com/dns/zone-setups/troubleshooting/pending-nameservers/) · 1 core chunk(s)
- `p5` [src/content/docs/dns/dnssec/validation-and-key-management.mdx lines 17–22](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/dns/dnssec/validation-and-key-management.mdx#L17-L22) · [canonical article](https://developers.cloudflare.com/dns/dnssec/validation-and-key-management/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-one-resolver-old

**Expected action** `clarify` · **Type** `clarification` · **Topic** dns · **Family** `dns-stale-observations`

- **English** An office still gets the old address after a DNS edit. Other networks look correct. Can you tell which DNS layer is returning the old answer?
- **MSA** ما زال مكتبنا يتلقى العنوان القديم بعد تعديل DNS، بينما تبدو الشبكات الأخرى سليمة. هل يمكنك تحديد طبقة DNS التي تعيد الرد القديم؟
- **Jordanian Arabic** المكتب لسه بطلع له العنوان القديم بعد تعديل DNS، وباقي الشبكات شكلها صح. بتقدر تحدد من أي طبقة DNS جاي الرد القديم؟
- **Mixed Arabic–English** بعد الـDNS edit مكتب واحد لسه بياخد old IP، وباقي networks تمام. فيك تحدد أي layer عم ترجع الـstale answer؟

**Response rubric**

- **Missing detail** The affected hostname and record type, plus the office resolver's actual answer and the authoritative answer for that same lookup.
- **Question goal** Ask for the two comparable lookup results with resolver identity and observation time.
- **Why material** A site-specific stale result could come from client or recursive caching, split-horizon DNS, or mismatched queries; comparison is needed before locating the layer.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-email-failure-side

**Expected action** `clarify` · **Type** `clarification` · **Topic** dns · **Family** `dns-mail-delivery`

- **English** Since the domain moved to Cloudflare, the team says email is broken. They haven't shared a bounce or said whether sending or receiving fails. Which setting should I check first?
- **MSA** منذ نقل النطاق إلى Cloudflare يقول الفريق إن البريد معطّل. لم يشارك رسالة ارتداد، ولم يحدد إن كان العطل في الإرسال أم الاستقبال. ما الإعداد الذي أفحصه أولاً؟
- **Jordanian Arabic** من وقت ما نقلنا الدومين لـ Cloudflare الفريق بحكي البريد خربان. ما عطونا رسالة رجوع ولا قالوا إذا الإرسال ولا الاستقبال هو اللي بخرب. شو أفحص أول شي؟
- **Mixed Arabic–English** بعد الـdomain move لـ Cloudflare الفريق بحكي mail مش شغال. ما بعتوا bounce ولا حددوا inbound أو outbound. شو أول setting أفحصه؟

**Response rubric**

- **Missing detail** Whether inbound delivery or outbound sending fails and the sanitized bounce or delivery error.
- **Question goal** Ask which direction fails and request the sanitized delivery error.
- **Why material** Inbound DNS routing and outbound sender/authentication problems point to different diagnostic paths.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-zone-transfer-direction

**Expected action** `clarify` · **Type** `clarification` · **Topic** dns · **Family** `dns-transfer-operations`

- **English** The team only sent “AXFR failed after setup.” They didn't say whether Cloudflare is primary or secondary. Where do I start checking the transfer configuration?
- **MSA** أرسل الفريق فقط أن AXFR فشل بعد الإعداد، دون تحديد إن كانت Cloudflare الخادم الأولي أم الثانوي. من أين أبدأ فحص إعداد نقل المنطقة؟
- **Jordanian Arabic** الفريق بس حكى إنه AXFR فشل بعد الإعداد. ما قالوا إذا Cloudflare هي الـprimary ولا الـsecondary. من وين أبلّش أفحص إعداد النقل؟
- **Mixed Arabic–English** الteam بعثت AXFR failed بعد الـsetup بس ما حددوا Cloudflare primary ولا secondary. وين أبلّش بالـtransfer config؟

Protected literals `AXFR`

**Response rubric**

- **Missing detail** Which side is primary and which side requests the transfer; a sanitized transfer error is useful afterwards.
- **Question goal** Ask whether Cloudflare sends or receives the zone transfer before choosing the check.
- **Why material** The direction determines where transfer ACLs, authentication, the source, and the transfer logs need to be checked.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-ixfr-journal-window

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** dns · **Family** `dns-transfer-operations`

- **English** We use Cloudflare as primary DNS and our secondary may be offline for a week. Does Cloudflare retain history for outgoing IXFR? If so, how far back can the secondary recover before it needs a full AXFR?
- **MSA** نستخدم Cloudflare خادماً أولياً لـ DNS، وقد ينقطع خادمنا الثانوي أسبوعاً. هل تحتفظ Cloudflare بسجل تغييرات لعمليات IXFR الصادرة؟ وإذا كانت تحتفظ به، فكم يمكن للخادم الثانوي الرجوع في السجل قبل أن يحتاج إلى نقل كامل عبر AXFR؟
- **Jordanian Arabic** Cloudflare هي خادم DNS الأولي عنا، والثانوي ممكن ينقطع أسبوع. هل Cloudflare بتحتفظ بتاريخ التغييرات لـ IXFR الصادر؟ وإذا آه، لقديش الثانوي بقدر يرجع قبل ما يحتاج نقل كامل بـ AXFR؟
- **Mixed Arabic–English** Cloudflare هي primary DNS عنا والـsecondary ممكن يصير offline أسبوع. هل Cloudflare بتحتفظ بـhistory للـoutgoing IXFR؟ وإذا آه، لقديش الـsecondary بقدر يرجع قبل ما يحتاج full AXFR؟

Protected literals `IXFR`, `AXFR`

**Response rubric**

- **Missing evidence** A documented outgoing IXFR capability for Cloudflare as primary and, if supported, a journal retention duration or serial window.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The closest secondary setup guide mentions AXFR and IXFR when Cloudflare requests transfers. Primary transfer criteria describe record handling without establishing the requested outgoing journal window.
- **Safe next step** Verify outgoing transfer capabilities and retention in authoritative product documentation or with support before setting a recovery expectation.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## dns-audit-before-value

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** dns · **Family** `dns-audit-before-value`

- **English** Our DNS TXT record changed yesterday. We have the zone and the exact time. Which Audit Logs event and field are documented to contain the previous TXT value and actor for that change?
- **MSA** تغيّر سجل DNS من نوع TXT أمس. نعرف المنطقة والوقت الدقيق. ما حدث Audit Logs وما الحقل الموثّقان لإظهار قيمة TXT السابقة وهوية من غيّرها؟
- **Jordanian Arabic** تغيّر سجل TXT عندنا مبارح ومعنا اسم المنطقة والوقت بالضبط. أي event وأي field موثّقين بـ Audit Logs حتى نعرف قيمة TXT القديمة ومين غيّرها؟
- **Mixed Arabic–English** سجل DNS TXT تغيّر مبارح ومعنا exact zone وtimestamp. أي Audit Logs event وfield موثّقين للـprevious TXT value والـactor؟

Protected literals `Audit Logs`, `TXT`

**Response rubric**

- **Missing evidence** A documented audit event and schema that identify the actor and retain the previous TXT value.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. DNS record-management references discuss configuration; API troubleshooting discusses authorization. Neither establishes the requested audit event or field semantics.
- **Safe next step** Consult the Audit Logs event schema or verified account audit export; avoid guessing field names.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-hsts-retirement

**Expected action** `answer` · **Type** `straightforward` · **Topic** ssl_tls · **Family** `tls-hsts-retirement`

- **English** We need to retire HTTPS on a legacy site that previously sent HSTS. Can we turn off HTTPS as soon as we disable HSTS in the dashboard, or must we wait?
- **MSA** نحتاج إلى إيقاف HTTPS على موقع قديم كان يرسل HSTS. هل يمكن إيقاف HTTPS فور تعطيل HSTS في لوحة التحكم، أم يجب الانتظار؟
- **Jordanian Arabic** بدنا نوقف HTTPS على موقع قديم كان يبعث HSTS. بصير نطفي HTTPS أول ما نعطّل HSTS من اللوحة، ولا لازم نستنى؟
- **Mixed Arabic–English** بدنا retire HTTPS لموقع قديم كان يبعث HSTS. بعد ما نعمل disable لـ HSTS بالـdashboard، منوقف HTTPS فوراً ولا في waiting period؟

Protected literals `HSTS`

**Required facts and evidence options**

- `f1` Keep HTTPS available after disabling HSTS for the duration of the original Max Age Header; browsers that still enforce it can otherwise lose access. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/ssl/edge-certificates/additional-options/http-strict-transport-security.mdx lines 53–53](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/edge-certificates/additional-options/http-strict-transport-security.mdx#L53-L53) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/http-strict-transport-security/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-direct-origin-ca

**Expected action** `answer` · **Type** `straightforward` · **Topic** ssl_tls · **Family** `tls-direct-origin-ca`

- **English** We temporarily disabled proxying for maintenance. Browsers now say the certificate is untrusted, though the origin still presents the same Origin CA certificate. Why did the warning appear only after the change?
- **MSA** عطّلنا البروكسي مؤقتاً للصيانة. صارت المتصفحات تعرض أن الشهادة غير موثوقة، رغم أن الخادم الأصلي ما زال يقدم شهادة Origin CA نفسها. لماذا ظهر التحذير بعد التغيير فقط؟
- **Jordanian Arabic** طفّينا البروكسي مؤقتاً للصيانة. المتصفحات صارت تحكي الشهادة مش موثوقة مع إن سيرفر الأصل لسه بقدّم نفس Origin CA. ليش التحذير طلع بس بعد التغيير؟
- **Mixed Arabic–English** عملنا disable للـproxy مؤقتاً للصيانة. هسّا الbrowsers بتطلع untrusted certificate مع إن الـorigin بقدّم نفس Origin CA. ليش الـwarning ظهر بعد التغيير بس؟

Protected literals `Origin CA`

**Required facts and evidence options**

- `f1` Bypassing the proxy exposes the origin certificate directly to browsers. Cloudflare Origin CA certificates secure the Cloudflare-to-origin connection and are not meant for direct browser trust. (evidence `p1 or p2`)

**Pinned evidence**

- `p1` [src/content/partials/ssl/origin-ca-pause-error.mdx lines 8–8](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/partials/ssl/origin-ca-pause-error.mdx#L8-L8) · [canonical article](https://developers.cloudflare.com/ssl/origin-configuration/origin-ca/troubleshooting/) · 1 core chunk(s)
- `p2` [src/content/partials/ssl/origin-ca-pause-error.mdx lines 8–8](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/partials/ssl/origin-ca-pause-error.mdx#L8-L8) · [canonical article](https://developers.cloudflare.com/ssl/origin-configuration/origin-ca/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-caa-cname-target

**Expected action** `answer` · **Type** `straightforward` · **Topic** ssl_tls · **Family** `tls-caa-cname-target`

- **English** The hostname points by CNAME to a managed vendor hostname. Our own zone has no CAA records, but the vendor target has restrictive CAA. Can that affect issuance for our hostname?
- **MSA** يشير اسم المضيف عبر CNAME إلى اسم يديره مزوّد. لا توجد سجلات CAA في منطقتنا، لكن على هدف المزوّد سجلات CAA مقيّدة. هل يمكن أن يؤثر ذلك على إصدار شهادة لاسمنا؟
- **Jordanian Arabic** اسمنا رايح بـ CNAME على اسم عند المزوّد. ما عنا سجلات CAA بالـzone تبعتنا، بس الهدف عنده CAA مقيّدة. ممكن تأثر على إصدار الشهادة لاسمنا؟
- **Mixed Arabic–English** الhostname عندنا pointing بـ CNAME على vendor hostname. الـzone عنا ما فيها CAA بس الـtarget عنده restrictive CAA. هاد بأثر على certificate issuance لاسمنا؟

Protected literals `CAA`, `CNAME`

**Required facts and evidence options**

- `f1` CAA at the CNAME target can apply and take precedence even when your own zone has none. The relevant restriction can affect issuance. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/ssl/edge-certificates/caa-records.mdx lines 72–72](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/edge-certificates/caa-records.mdx#L72-L72) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/caa-records/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-cipher-allowlist

**Expected action** `answer` · **Type** `straightforward` · **Topic** ssl_tls · **Family** `tls-edge-ciphers`

- **English** Our security checklist asks us to enable TLS 1.3 for the zone while keeping just one specific TLS 1.3 cipher. Can the zone's cipher setting select that single suite?
- **MSA** تطلب قائمة التدقيق تفعيل TLS 1.3 للمنطقة مع السماح بمجموعة تشفير واحدة محددة من TLS 1.3. هل يمكن اختيار تلك المجموعة وحدها بإعدادات المنطقة؟
- **Jordanian Arabic** قائمة التدقيق بتطلب نشغّل TLS 1.3 للزون ونخلّي cipher واحد محدد من TLS 1.3. بقدر أختار هاد الـsuite لحاله من إعدادات الزون؟
- **Mixed Arabic–English** الsecurity checklist بتطلب enable TLS 1.3 بالـzone ونخلّي specific TLS 1.3 cipher واحد. الـcipher setting بتقدر تختار هالـsuite لحالها؟

Protected literals `TLS 1.3`

**Required facts and evidence options**

- `f1` Specific TLS 1.3 ciphers cannot be set individually. Enabling TLS 1.3 for the zone uses the applicable TLS 1.3 suites. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/partials/ssl/tls-1.3-cipher-limitations.mdx lines 6–6](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/partials/ssl/tls-1.3-cipher-limitations.mdx#L6-L6) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/tls-13/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-origin-client-auth

**Expected action** `answer` · **Type** `multi_document` · **Topic** ssl_tls · **Family** `tls-origin-client-auth`

- **English** After enabling Authenticated Origin Pulls we get a 525. The team wants to know which connection is failing and which side supplies the extra client certificate. What should the incident note say?
- **MSA** بعد تفعيل Authenticated Origin Pulls ظهر الخطأ 525. يريد الفريق معرفة أي وصلة تفشل وأي طرف يقدّم شهادة العميل الإضافية. ماذا نكتب في مذكرة الحادثة؟
- **Jordanian Arabic** بعد ما شغّلنا Authenticated Origin Pulls طلع 525. الفريق بده يعرف أي وصلة بتفشل ومين بقدّم شهادة العميل الإضافية. شو نكتب بتقرير المشكلة؟
- **Mixed Arabic–English** بعد enable لـ Authenticated Origin Pulls شفنا 525. بالـincident note بدنا نوضح أي TLS leg عم يفشل ومين بقدّم الـextra client cert. شو نكتب؟

Protected literals `525`, `Authenticated Origin Pulls`

**Required facts and evidence options**

- `f1` 525 describes a failed TLS handshake on the Cloudflare-to-origin connection. (evidence `p1`)
- `f2` Authenticated Origin Pulls adds TLS client certificate authentication on that same connection, where Cloudflare is the client. The code alone does not prove that client authentication caused the failure. (evidence `p1 + p2`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx lines 14–14](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525.mdx#L14-L14) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-525/) · 1 core chunk(s)
- `p2` [src/content/docs/ssl/origin-configuration/authenticated-origin-pull/explanation.mdx lines 34–34](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/origin-configuration/authenticated-origin-pull/explanation.mdx#L34-L34) · [canonical article](https://developers.cloudflare.com/ssl/origin-configuration/authenticated-origin-pull/explanation/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-redirect-versus-rewrite

**Expected action** `answer` · **Type** `multi_document` · **Topic** ssl_tls · **Family** `tls-http-redirects`

- **English** During our HTTPS rollout, visitors can still open the page over HTTP. The page also loads a third-party script whose HTTP URL does not work over HTTPS. What does Always Use HTTPS change for the visitor, and what availability check would Automatic HTTPS Rewrites apply to the script before rewriting its URL?
- **MSA** أثناء الانتقال إلى HTTPS لا يزال الزوار قادرين على فتح الصفحة عبر HTTP. وتحمل الصفحة أيضاً ملفاً برمجياً خارجياً لا يعمل رابطه عند استخدام HTTPS. ما الذي يغيّره Always Use HTTPS للزائر، وماذا يفحص Automatic HTTPS Rewrites للتأكد من إمكان الوصول إلى الملف قبل إعادة كتابة رابطه؟
- **Jordanian Arabic** وإحنا بنحوّل لـ HTTPS، لسه الزوار بقدروا يفتحوا الصفحة بـ HTTP. وفيها سكربت من طرف ثالث رابطه ما بشتغل على HTTPS. شو بغيّر Always Use HTTPS للزائر، وكيف Automatic HTTPS Rewrites بتتأكد إن السكربت متاح قبل ما تغيّر رابطه؟
- **Mixed Arabic–English** خلال الـHTTPS rollout، لسه الزوار بيفتحوا الـpage over HTTP. وفيها third-party script رابطه ما بشتغل over HTTPS. شو Always Use HTTPS بغيّر للزائر، وشو availability check بعمله Automatic HTTPS Rewrites قبل ما يغيّر رابط الـscript؟

Protected literals `Always Use HTTPS`, `Automatic HTTPS Rewrites`

**Required facts and evidence options**

- `f1` Always Use HTTPS redirects visitor requests from HTTP to HTTPS for the application hosts. (evidence `p1`)
- `f2` Before rewriting, Cloudflare checks whether the referenced resource can be reached over HTTPS. Since this script cannot, Automatic HTTPS Rewrites cannot rewrite its URL. (evidence `p2`)

**Pinned evidence**

- `p1` [src/content/docs/ssl/edge-certificates/additional-options/always-use-https.mdx lines 18–18](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/edge-certificates/additional-options/always-use-https.mdx#L18-L18) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/always-use-https/) · 1 core chunk(s)
- `p2` [src/content/docs/ssl/edge-certificates/additional-options/automatic-https-rewrites.mdx lines 55–55](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/ssl/edge-certificates/additional-options/automatic-https-rewrites.mdx#L55-L55) · [canonical article](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/automatic-https-rewrites/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-pending-stage

**Expected action** `clarify` · **Type** `clarification` · **Topic** ssl_tls · **Family** `tls-pending-stage`

- **English** Our replacement edge certificate still says “pending,” but the incident ticket omitted the full status and any error. What should I look at next?
- **MSA** تظهر الشهادة البديلة على الحافة قيد الانتظار، لكن تذكرة الحادثة لا تحتوي الحالة الكاملة أو أي خطأ. ماذا أفحص بعد ذلك؟
- **Jordanian Arabic** شهادة الحافة البديلة لسه معلّقة، وبالتذكرة ما كتبوا الحالة كاملة ولا أي خطأ. شو أفحص بعدها؟
- **Mixed Arabic–English** الreplacement edge certificate بعدها pending، بس الـticket ما فيه exact status أو error. شو أراجع بعدين؟

**Response rubric**

- **Missing detail** The exact dashboard certificate status and any validation error; an approximate pending label is insufficient.
- **Question goal** Ask for the full status and visible sanitized error, without asking for certificate keys.
- **Why material** Validation, issuance and deployment are distinct stages; they require different checks.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-legacy-client-detail

**Expected action** `clarify` · **Type** `clarification` · **Topic** ssl_tls · **Family** `tls-legacy-client-detail`

- **English** Only one group reports ERR_SSL_VERSION_OR_CIPHER_MISMATCH. The same hostname works for others, and we don't know the affected browser or OS versions. What do you need to check whether this is a compatibility issue?
- **MSA** تظهر ERR_SSL_VERSION_OR_CIPHER_MISMATCH لمجموعة واحدة فقط. يعمل اسم المضيف نفسه للآخرين، ولا نعرف إصدارات المتصفح أو النظام لدى المتأثرين. ما البيانات اللازمة للتحقق من مشكلة توافق؟
- **Jordanian Arabic** بس مجموعة وحدة عم تشوف ERR_SSL_VERSION_OR_CIPHER_MISMATCH. نفس الـhostname بشتغل للباقي، وما منعرف إصدارات المتصفح ولا النظام عند المتأثرين. شو بدك لتتأكد إذا المشكلة توافق؟
- **Mixed Arabic–English** بس cohort واحدة بتشوف ERR_SSL_VERSION_OR_CIPHER_MISMATCH. نفس hostname شغّال لغيرهم، ونسخ browser وOS للمتأثرين مجهولة. شو الـdetails اللي بتحتاجها لتفحص compatibility؟

Protected literals `ERR_SSL_VERSION_OR_CIPHER_MISMATCH`

**Response rubric**

- **Missing detail** The affected browser/client and OS versions and a working comparison for that hostname.
- **Question goal** Ask for the version details that let support compare TLS compatibility and the failing client stack.
- **Why material** A cohort-specific error can have a different cause from site-wide certificate coverage failure.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-redirect-topology

**Expected action** `clarify` · **Type** `clarification` · **Topic** ssl_tls · **Family** `tls-http-redirects`

- **English** After switching the website to Cloudflare, visitors keep being redirected. The ticket doesn't specify the SSL mode or what the origin does when it receives HTTP or HTTPS. Which detail would let you identify the loop?
- **MSA** بعد نقل الموقع إلى Cloudflare يواجه الزوار عمليات إعادة توجيه متكررة. لا توضح التذكرة وضع SSL أو كيفية تعامل الخادم الأصلي مع HTTP وHTTPS. ما البيانات التي تسمح بتحديد الحلقة؟
- **Jordanian Arabic** بعد ما حوّلنا الموقع لـ Cloudflare الزوّار بضلوا يلفّوا بالتحويلات. ما كتبوا وضع SSL ولا شو بعمل الأصل لما توصله HTTP أو HTTPS. شو بدك تعرف عشان تحدد الحلقة؟
- **Mixed Arabic–English** بعد الـCloudflare cutover الزوار بيدخلوا redirect loop. الـticket ما بحكي SSL mode ولا الـorigin redirects لـ HTTP وHTTPS. شو details بتحدد مكان الـloop؟

**Response rubric**

- **Missing detail** The current encryption mode and a sanitized redirect chain showing the origin's scheme behavior.
- **Question goal** Ask for the mode plus the response Location or scheme transitions.
- **Why material** Flexible with an origin redirect to HTTPS and HTTPS-to-HTTP redirects can produce different loops, so the symptom alone is insufficient.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-trust-store-rollover

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** ssl_tls · **Family** `tls-trust-store-rollover`

- **English** Our origin uses Full (strict) with a public CA chain. Is there a documented notice period and feed for a planned removal of a root from Cloudflare's origin trust store?
- **MSA** يستخدم خادمنا Full (strict) مع سلسلة شهادات من CA عامة. هل توجد مهلة إشعار موثقة وقناة تنبيه عند التخطيط لإزالة جذر من مخزن الثقة لاتصالات Cloudflare بالخوادم الأصلية؟
- **Jordanian Arabic** الأصل عنا Full (strict) وسلسلة من CA عامة. في مدة تنبيه وقناة موثّقات لو Cloudflare قررت تشيل root من مخزن الثقة لاتصالها بالأصل؟
- **Mixed Arabic–English** الـorigin شغّال Full (strict) مع public CA chain. في documented notice period وfeed لما Cloudflare تخطّط تشيل root من origin trust store؟

Protected literals `Full (strict)`, `CA`

**Response rubric**

- **Missing evidence** A published notification service or minimum lead time for removal of a trusted origin root.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. Mode and Origin CA docs identify trust requirements and may link to a trust-store list. They do not specify the requested notification mechanism or schedule.
- **Safe next step** Consult the authoritative trust-store project or support without assuming a guaranteed lead time.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## tls-edge-cipher-export

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** ssl_tls · **Family** `tls-edge-ciphers`

- **English** We collected Logpush data for last month's proxied HTTP traffic. Which dataset and field, if available, identify the TLS 1.3 cipher negotiated between the visitor and Cloudflare for a logged request?
- **MSA** جمعنا بيانات Logpush لحركة HTTP التي مرّت عبر وكيل Cloudflare الشهر الماضي. ما مجموعة البيانات والحقل اللذان يحددان مجموعة تشفير TLS 1.3 التي تفاوض عليها الزائر مع Cloudflare لطلب مسجَّل، إن توفرت هذه المعلومة؟
- **Jordanian Arabic** جمعنا بيانات Logpush لطلبات HTTP اللي مرّت عبر Cloudflare الشهر الماضي. بأي مجموعة بيانات وبأي حقل بنلاقي مجموعة تشفير TLS 1.3 اللي اتفق عليها اتصال الزائر مع Cloudflare لطلب مسجّل، إذا المعلومة متوفرة؟
- **Mixed Arabic–English** جمعنا Logpush data للـproxied HTTP traffic الشهر الماضي. بأي dataset وfield بنلاقي negotiated TLS 1.3 cipher بين الزائر وCloudflare لكل logged request، إذا البيانات موجودة؟

Protected literals `TLS 1.3`, `Logpush`

**Response rubric**

- **Missing evidence** A pinned Logpush dataset and field definition that identifies the negotiated visitor-to-edge cipher in a request record.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. Cipher references describe available suites, and the error guide discusses exporting request records. Neither identifies the requested negotiated-cipher field in a Logpush dataset.
- **Safe next step** Check the authoritative dataset schema and the fields included in the zone's existing export.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-origin-refused

**Expected action** `answer` · **Type** `straightforward` · **Topic** http_origin · **Family** `http-origin-refused`

- **English** After moving the app to a new origin, Cloudflare returns 521. Did Cloudflare reach a web server that was slow to respond, or was the connection refused? What should the origin team check first?
- **MSA** بعد نقل التطبيق إلى خادم أصلي جديد تُرجع Cloudflare الخطأ 521. هل اتصلت بخادم بطيء الرد أم رُفض الاتصال؟ ما أول ما ينبغي لفريق الخادم الأصلي فحصه؟
- **Jordanian Arabic** بعد ما نقلنا التطبيق لسيرفر أصل جديد، Cloudflare بتطلع 521. يعني وصلت لسيرفر بطيء ولا الاتصال انرفض؟ شو أول شي يفحصه فريق الأصل؟
- **Mixed Arabic–English** بعد ما نقلنا الـapp لـnew origin، Cloudflare بتطلع 521. هاد slow response ولا connection refused؟ شو أول origin-side checks؟

Protected literals `521`

**Required facts and evidence options**

- `f1` 521 means the origin refused connections from Cloudflare. Confirm the origin service is up and actively listening on the port required by its SSL/TLS mode, and check whether origin-side security blocks legitimate Cloudflare connections. (evidence `p1 + p2 + p3`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx lines 12–12](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx#L12-L12) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521/) · 1 core chunk(s)
- `p2` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx lines 25–27](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx#L25-L27) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521/) · 1 core chunk(s)
- `p3` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx lines 30–30](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521.mdx#L30-L30) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-521/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-cancelled-client

**Expected action** `answer` · **Type** `straightforward` · **Topic** http_origin · **Family** `http-cancelled-client`

- **English** Our logs show 499 but the mobile team never sees that code in the app. Are customers receiving a 499 response, and does the log entry alone prove an origin failure?
- **MSA** تظهر 499 في سجلاتنا، لكن فريق تطبيق الهاتف لا يرى هذا الرمز في التطبيق. هل يتلقى العملاء استجابة 499، وهل يكفي إدخال السجل لإثبات عطل في الخادم الأصلي؟
- **Jordanian Arabic** عنا 499 باللوجات بس فريق الموبايل ما شاف هالكود بالتطبيق. الزباين فعلاً بوصلهم رد 499؟ واللوج لحاله بثبت عطل بالأصل؟
- **Mixed Arabic–English** الlogs مبينة 499 بس الـmobile team ما بشوفه بالـapp. هل بيرجع للـclients HTTP 499، وهل هالـentry لحاله دليل origin failure؟

Protected literals `499`

**Required facts and evidence options**

- `f1` 499 is logged when the client closes before completion. It is not sent as an HTTP response to that client. (evidence `p1`)
- `f2` The log code alone does not identify where the cause is, so it cannot establish an origin fault by itself. (evidence `p2`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-499.mdx lines 14–14](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-499.mdx#L14-L14) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-499/) · 1 core chunk(s)
- `p2` [src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-499.mdx lines 20–20](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-499.mdx#L20-L20) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-499/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-upload-request-size

**Expected action** `answer` · **Type** `straightforward` · **Topic** http_origin · **Family** `http-upload-request-size`

- **English** Our proxied file upload returns 413 when we send the entire backup in one request. The application can split it. What should we do if we need to keep proxying on instead of using DNS-only?
- **MSA** يعيد رفع ملف عبر البروكسي 413 عندما نرسل النسخة الاحتياطية كاملة في طلب واحد. يمكن للتطبيق تقسيمها. ماذا نفعل مع إبقاء البروكسي بدلاً من استخدام DNS-only؟
- **Jordanian Arabic** رفع النسخة كاملة بطلب واحد من ورا البروكسي بعطينا 413. التطبيق بقدر يقسّمها. شو نعمل إذا بدنا نضل مفعّلين البروكسي وما نستخدم DNS-only؟
- **Mixed Arabic–English** الproxied upload بيعطينا 413 لما نبعت كامل الـbackup بـsingle request. الـapp بيدعم تقسيمه. شو نعمل ونضل proxied بدون DNS-only؟

Protected literals `413`, `DNS-only`

**Required facts and evidence options**

- `f1` Send smaller, separate upload requests if the application supports splitting them. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-413.mdx lines 33–33](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/4xx-client-error/error-413.mdx#L33-L33) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-idle-websocket

**Expected action** `answer` · **Type** `straightforward` · **Topic** http_origin · **Family** `http-idle-websocket`

- **English** Our WebSocket works while messages are flowing but drops after sitting idle in both directions. What application-side change helps keep the connection alive during quiet periods?
- **MSA** يعمل WebSocket ما دامت الرسائل تتبادل، لكنه ينقطع بعد فترة من الخمول في الاتجاهين. ما التغيير من جهة التطبيق الذي يساعد على إبقائه متصلاً في فترات الخمول؟
- **Jordanian Arabic** الـWebSocket بشتغل طول ما في رسائل، بس لما يسكت من الجهتين فترة بفصل. شو تغيير بالتطبيق بيساعد الاتصال يضل شغّال وقت الهدوء؟
- **Mixed Arabic–English** الـWebSocket شغّال أثناء الـtraffic بس disconnects إذا ضل idle بالاتجاهين. شو app-side change بيساعد يظل connected وقت الـidle؟

Protected literals `WebSocket`

**Required facts and evidence options**

- `f1` Implement a client-side ping/pong heartbeat to keep a WebSocket active through idle periods; Cloudflare can close connections with no data in either direction. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/network/websockets.mdx lines 87–87](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/network/websockets.mdx#L87-L87) · [canonical article](https://developers.cloudflare.com/network/websockets/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-read-timeout-measurement

**Expected action** `answer` · **Type** `multi_document` · **Topic** http_origin · **Family** `http-read-timeout-measurement`

- **English** A long export returns 524 after the origin accepts the connection but never sends response headers. Which timeout expired, what is its default duration, and why can the Origin Analytics timer exceed the application's handler time?
- **MSA** تعيد عملية تصدير طويلة الخطأ 524 بعد أن يقبل الخادم الأصلي الاتصال دون إرسال ترويسات الاستجابة. ما المهلة التي انتهت وما مدتها الافتراضية؟ ولماذا قد يسجل Origin Analytics زمناً أطول من زمن المعالجة داخل التطبيق؟
- **Jordanian Arabic** عملية تصدير طويلة بترجّع 524 بعد ما يقبل الخادم الأصلي الاتصال من غير ما يبعت ترويسات الرد. أي مهلة انتهت وقديش مدتها الافتراضية؟ وليش Origin Analytics ممكن يسجّل وقت أطول من وقت معالجة الطلب جوّا التطبيق؟
- **Mixed Arabic–English** عملية export طويلة رجّعت 524 بعد ما الـorigin قبل الـconnection بس ما بعت response headers. أي timeout انتهى وشو مدته الـdefault؟ وليش timer تبع Origin Analytics ممكن يكون أعلى من handler time؟

Protected literals `524`, `Origin Analytics`

**Required facts and evidence options**

- `f1` The connected origin did not respond before the Proxy Read Timeout, which is 125 seconds by default in this release. (evidence `p1`)
- `f2` Origin Analytics measures through response headers starting at the decision to go to origin. It includes DNS, connection and TLS setup, transmission and processing, so it can exceed origin-only handler timing. (evidence `p2 + p3`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx lines 12–12](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524.mdx#L12-L12) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/) · 1 core chunk(s)
- `p2` [src/content/docs/speed/origin-analytics.mdx lines 32–32](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/speed/origin-analytics.mdx#L32-L32) · [canonical article](https://developers.cloudflare.com/speed/origin-analytics/) · 1 core chunk(s)
- `p3` [src/content/docs/speed/origin-analytics.mdx lines 34–34](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/speed/origin-analytics.mdx#L34-L34) · [canonical article](https://developers.cloudflare.com/speed/origin-analytics/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-client-port-vs-origin-port

**Expected action** `answer` · **Type** `multi_document` · **Topic** http_origin · **Family** `http-client-port-vs-origin-port`

- **English** We want users to connect to a proxied hostname over HTTPS on 8443. Two matching Origin Rules currently set a destination port of 8081 in the first rule and only a Host override in the second. Is 8443 supported at the edge, and which destination port reaches the backend?
- **MSA** نريد أن يتصل المستخدمون عبر HTTPS باسم مضيف ممرّر عبر البروكسي على 8443. تضبط الأولى من قاعدتي Origin Rules المتطابقتين منفذ الوجهة على 8081، وتغيّر الثانية ترويسة Host فقط. هل 8443 مدعوم على الحافة، وإلى أي منفذ يصل اتصال الخادم الخلفي؟
- **Jordanian Arabic** بدنا المستخدمين يوصلوا لاسم بروكسي بـ HTTPS على 8443. في قاعدتين Origin Rules بمطابقوا الطلب؛ الأولى بتحط منفذ الوجهة 8081 والثانية بتغيّر Host بس. 8443 مدعوم عالحافة وشو منفذ الباك إند؟
- **Mixed Arabic–English** بدنا client HTTPS على 8443 للـproxied hostname. قاعدتين Origin Rules match؛ أول وحدة بتحط destination port 8081 والثانية Host override بس. هل 8443 مدعوم بالـedge وأي port بوصل للـbackend؟

Protected literals `8443`, `8081`, `Origin Rules`

**Required facts and evidence options**

- `f1` 8443 is a supported incoming HTTPS port at the proxy. (evidence `p1`)
- `f2` The first Origin Rule's port still applies, since the second rule does not set that setting. The backend connection uses destination port 8081. (evidence `p2 + p3`)

**Pinned evidence**

- `p1` [src/content/docs/fundamentals/reference/network-ports.mdx lines 29–36](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/fundamentals/reference/network-ports.mdx#L29-L36) · [canonical article](https://developers.cloudflare.com/fundamentals/reference/network-ports/) · 1 core chunk(s)
- `p2` [src/content/docs/rules/origin-rules/faq.mdx lines 34–34](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/rules/origin-rules/faq.mdx#L34-L34) · [canonical article](https://developers.cloudflare.com/rules/origin-rules/faq/) · 1 core chunk(s)
- `p3` [src/content/docs/rules/origin-rules/faq.mdx lines 43–43](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/rules/origin-rules/faq.mdx#L43-L43) · [canonical article](https://developers.cloudflare.com/rules/origin-rules/faq/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-branded-gateway-response

**Expected action** `answer` · **Type** `multi_document` · **Topic** http_origin · **Family** `http-edge-origin-attribution`

- **English** Our incident classifier assumes a Cloudflare logo on a 502 proves Cloudflare generated the error. Can an origin 502 also be branded, and what does a present cf-error-origin header tell our classifier?
- **MSA** تفترض أداة تصنيف الحوادث أن شعار Cloudflare على استجابة 502 يعني أن Cloudflare أنشأت الخطأ. هل قد تظهر العلامة أيضاً مع 502 صادر من الخادم الأصلي، وماذا يدل وجود cf-error-origin؟
- **Jordanian Arabic** المصنّف عنا بيفترض إن شعار Cloudflare على 502 يعني Cloudflare ولّدت الخطأ. ممكن 502 من الأصل يطلع عليه الشعار؟ وشو معناته إذا موجود cf-error-origin؟
- **Mixed Arabic–English** الincident classifier بفترض Cloudflare branding على 502 يعني الـerror Cloudflare-generated. ممكن origin 502 يطلع branded؟ ووجود cf-error-origin شو بيثبت للـclassifier؟

Protected literals `502`, `cf-error-origin`

**Required facts and evidence options**

- `f1` An origin-provided 502 can be presented with Cloudflare branding; the logo alone is insufficient. (evidence `p1`)
- `f2` cf-error-origin identifies the Cloudflare system that produced a Cloudflare-generated error; the diagnostic headers are only present for Cloudflare-generated errors and not origin-forwarded errors. (evidence `p2 + p3`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx lines 29–29](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504.mdx#L29-L29) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-502-504/) · 1 core chunk(s)
- `p2` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx lines 17–17](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx#L17-L17) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-error-headers/) · 1 core chunk(s)
- `p3` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx lines 19–19](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-error-headers.mdx#L19-L19) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-error-headers/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-origin-status-comparison

**Expected action** `clarify` · **Type** `clarification` · **Topic** http_origin · **Family** `http-edge-origin-attribution`

- **English** A checkout request sometimes shows a generic server error through Cloudflare. We have only the screenshot and no saved headers or request time. What should support ask for to compare the edge and origin responses?
- **MSA** يظهر أحياناً خطأ خادم عام عند الدفع عبر Cloudflare. لدينا لقطة شاشة فقط دون ترويسات محفوظة أو وقت الطلب. ما المعلومات التي ينبغي للدعم طلبها لمقارنة استجابتي الحافة والخادم الأصلي؟
- **Jordanian Arabic** طلب الدفع مرات بطلع له خطأ سيرفر عام عبر Cloudflare. معنا بس سكرينشوت بدون ترويسات محفوظة ولا وقت الطلب. شو يطلب الدعم ليقارن رد الحافة برد الأصل؟
- **Mixed Arabic–English** طلب checkout بيطلع أحياناً generic server error عبر Cloudflare. عنا screenshot بس، ما في response headers ولا request time. شو يطلب support ليقارن edge وorigin؟

**Response rubric**

- **Missing detail** The exact status, sanitized response headers or Ray ID, and timestamp for an affected request so it can be matched to origin logs.
- **Question goal** Request one correlated failing sample with exact HTTP metadata and time.
- **Why material** A generic screenshot cannot tell whether Cloudflare generated the response or forwarded it.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-origin-host-override

**Expected action** `clarify` · **Type** `clarification` · **Topic** http_origin · **Family** `http-origin-host-override`

- **English** A hostname opens the wrong virtual host after we added Origin Rules. The ticket doesn't list the Host or SNI values reaching the origin. What should we request to locate the mismatch?
- **MSA** بعد إضافة Origin Rules، يوجّه اسم المضيف الطلب إلى مضيف افتراضي غير مقصود. لا تتضمن التذكرة قيم Host أو SNI التي تصل إلى الخادم الأصلي. ما البيانات المطلوبة لتحديد سبب عدم التطابق؟
- **Jordanian Arabic** اسم المضيف بيفتح virtual host غلط بعد ما ضفنا Origin Rules. التذكرة ما فيها قيم Host أو SNI اللي بتوصل للأصل. شو نطلب عشان نحدد وين الاختلاف؟
- **Mixed Arabic–English** بعد إضافة Origin Rules، الـhostname بيفتح wrong virtual host. ما في actual origin-side Host أو SNI بالـticket. شو نطلب عشان نعزل الـmismatch؟

Protected literals `Host`, `SNI`

**Response rubric**

- **Missing detail** Which Origin Rules matched and the effective HTTP Host and TLS SNI values and expectations at the origin.
- **Question goal** Ask for the applicable rule settings and the two observed origin-side values.
- **Why material** HTTP host routing and TLS server-name selection are distinct and can be affected by different overrides.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-early-hints-rewrite

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** http_origin · **Family** `http-informational-responses`

- **English** Our origin sends 103 Early Hints with a Link header and a final 200 with a different Link. For this proxied route, do response-header Transform Rules run on the 103 Link, the final Link, or both?
- **MSA** يرسل الخادم الأصلي 103 Early Hints بترويسة Link، ثم 200 نهائية بترويسة Link مختلفة. على هذا المسار الممرّر عبر البروكسي، هل تعمل Transform Rules الخاصة بترويسات الاستجابة على Link في 103 أم في الرد النهائي أم في كليهما؟
- **Jordanian Arabic** الأصل ببعت 103 Early Hints معها Link، وبعدها 200 نهائية معها Link ثانية. على هاد المسار البروكسي، Transform Rules للترويسات بتشتغل على Link تبعت 103 ولا النهائية ولا الثنتين؟
- **Mixed Arabic–English** الـorigin ببعت 103 Early Hints مع Link header وبعدين final 200 مع Link مختلف. بالـproxied route هل response-header Transform Rules بتشتغل على 103 Link ولا final Link ولا الاثنين؟

Protected literals `103 Early Hints`, `Link`

**Response rubric**

- **Missing evidence** A documented rule-processing contract for interim Early Hints headers versus final response headers on a proxied route.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. Transform troubleshooting and HTTP headers discuss general processing; the pinned corpus contains no 103-versus-final transform rule that answers this question.
- **Safe next step** Consult the authoritative Early Hints and response-transform compatibility references.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-expect-continue-proxy

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** http_origin · **Family** `http-informational-responses`

- **English** Our HTTP/1.1 client sends Expect: 100-continue to a proxied upload URL and waits to send the body. Can Cloudflare send 100 Continue before the origin replies, or does the interim response come from the origin?
- **MSA** يرسل عميل HTTP/1.1 الترويسة Expect: 100-continue إلى رابط رفع يمر عبر وكيل Cloudflare، وينتظر قبل إرسال محتوى الطلب. هل يمكن أن ترسل Cloudflare استجابة 100 Continue قبل رد الخادم الأصلي، أم يصدر الرد المؤقت من الخادم الأصلي؟
- **Jordanian Arabic** عميل HTTP/1.1 ببعت Expect: 100-continue لرابط رفع بيمرّ عبر Cloudflare وبستنى قبل ما يبعث محتوى الطلب. Cloudflare ممكن تبعث 100 Continue قبل ما يردّ الخادم الأصلي، ولا الرد المؤقت بيجي من الخادم الأصلي؟
- **Mixed Arabic–English** الـHTTP/1.1 client ببعت Expect: 100-continue لـproxied upload URL وبستنى قبل ما يبعث الـbody. هل Cloudflare ممكن تبعث 100 Continue قبل الـorigin reply ولا الـinterim response جاي من الـorigin؟

Protected literals `Expect: 100-continue`, `100 Continue`

**Response rubric**

- **Missing evidence** A pinned product specification that states whether Cloudflare generates or relays the interim HTTP 100 Continue response in this handshake, and when.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The HTTP header reference describes general request-header forwarding. The upload guide describes body size limits. Neither states who sends the interim response or when it is sent.
- **Safe next step** Verify against the authoritative proxy protocol behavior. General request-header forwarding does not determine response generation.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## http-edge-queue-log-field

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** http_origin · **Family** `http-edge-queue-log-field`

- **English** We already collect origin timing for proxied traffic. Is there a documented Logpush field for time a single request spent queued inside Pingora before any origin connection, separate from all origin timing?
- **MSA** نجمع بالفعل قياسات توقيت الخادم الأصلي للطلبات الممرّرة بالبروكسي. هل يوجد حقل Logpush موثّق يحدد الزمن الذي قضاه طلب واحد في طابور Pingora قبل أي اتصال بالخادم الأصلي، منفصلاً عن توقيتات الأصل؟
- **Jordanian Arabic** إحنا أصلاً بنجمع توقيت الأصل للطلبات المارة من البروكسي. في حقل Logpush موثّق لوقت الطلب داخل طابور Pingora قبل أي اتصال بالأصل، منفصل عن كل أوقات الأصل؟
- **Mixed Arabic–English** إحنا already بنجمع origin timings للـproxied traffic. في documented Logpush field للـper-request queue time داخل Pingora قبل أي origin connection، منفصل عن كل origin timings؟

Protected literals `Logpush`, `Pingora`

**Response rubric**

- **Missing evidence** A per-request log-field contract and timing boundaries for internal Pingora queue duration before connection.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 3 closest pinned passages. The pinned timing and error guides describe various downstream and upstream timings but no exposed log field with the requested queue semantics.
- **Safe next step** Verify field availability and timing semantics in the HTTP request log schema or with support.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-client-stale-after-purge

**Expected action** `answer` · **Type** `straightforward` · **Topic** cdn_caching · **Family** `cache-client-stale-after-purge`

- **English** We purged a CSS file at Cloudflare. New visitors get the new file, but repeat visitors still use the old copy within the configured Browser Cache TTL. Should the Cloudflare purge have removed their copies too?
- **MSA** أفرغنا ملف CSS من ذاكرة Cloudflare. يحصل الزوار الجدد على النسخة الجديدة، بينما لا يزال الزوار العائدون يستخدمون القديمة خلال Browser Cache TTL المضبوطة. هل يُفترض أن يحذف التفريغ نسخ المتصفحات أيضاً؟
- **Jordanian Arabic** عملنا purge لملف CSS من Cloudflare. الزوار الجدد بشوفوا الملف الجديد، واللي زاروا قبل لسه عندهم القديم ضمن Browser Cache TTL. المفروض التفريغ يشيل نسخ متصفحاتهم كمان؟
- **Mixed Arabic–English** عملنا Cloudflare purge لملف CSS. الـnew visitors أخدوا الجديد بس الـreturning visitors لسه عندهم الـold asset ضمن Browser Cache TTL. هل الـedge purge مفروض يشيل browser copies كمان؟

Protected literals `Browser Cache TTL`

**Required facts and evidence options**

- `f1` A Cloudflare cache purge does not remove copies stored in visitors' browsers. Repeat visitors can continue using their old asset within Browser Cache TTL. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/cache/how-to/edge-browser-cache-ttl/set-browser-ttl.mdx lines 30–30](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/edge-browser-cache-ttl/set-browser-ttl.mdx#L30-L30) · [canonical article](https://developers.cloudflare.com/cache/how-to/edge-browser-cache-ttl/set-browser-ttl/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-unchanged-etag

**Expected action** `answer` · **Type** `straightforward` · **Topic** cdn_caching · **Family** `cache-unchanged-etag`

- **English** Our cache revalidates an expired object with a GET containing If-None-Match. The object at origin has not changed and the ETag matches. Should our origin send a full body, and what happens to the cache's TTL?
- **MSA** يعيد نظام التخزين المؤقت التحقق من مورد انتهت صلاحيته بطلب GET يتضمن If-None-Match. لم يتغيّر المورد في الخادم الأصلي، وقيمة ETag مطابقة. هل يرسل الخادم المحتوى كاملاً؟ وماذا يحدث لمدة TTL؟
- **Jordanian Arabic** الكاش بفحص عنصر منتهي بطلب GET فيه If-None-Match. العنصر بالأصل ما تغيّر والـETag مطابق. لازم الأصل يبعث المحتوى كامل، وشو بصير بمدة TTL للكاش؟
- **Mixed Arabic–English** الـcache بعمل revalidation لعنصر expired عبر GET مع If-None-Match. الـorigin object unchanged والـETag matching. هل الأصل يبعث full body وشو بصير بمدة TTL؟

Protected literals `ETag`, `If-None-Match`, `GET`

**Required facts and evidence options**

- `f1` For GET with a matching If-None-Match the origin returns 304 Not Modified without the full response body. (evidence `p1`)
- `f2` Cloudflare sets a new TTL when the stale content is confirmed unchanged. (evidence `p2`)

**Pinned evidence**

- `p1` [src/content/docs/cache/concepts/revalidation.mdx lines 26–26](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/concepts/revalidation.mdx#L26-L26) · [canonical article](https://developers.cloudflare.com/cache/concepts/revalidation/) · 1 core chunk(s)
- `p2` [src/content/docs/cache/concepts/revalidation.mdx lines 20–20](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/concepts/revalidation.mdx#L20-L20) · [canonical article](https://developers.cloudflare.com/cache/concepts/revalidation/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-key-tag-purge

**Expected action** `answer` · **Type** `multi_document` · **Topic** cdn_caching · **Family** `cache-tag-purge-operations`

- **English** We ship the same image at URLs that differ only by query string, with default cache keys. We want to clear all those variants as one group when publishing. Why can separate cache entries exist, and how would the origin mark them so one targeted purge can clear the group using Cache-Tag?
- **MSA** ننشر الصورة نفسها على روابط لا تختلف إلا في سلسلة الاستعلام مع مفاتيح التخزين الافتراضية. عند النشر نريد حذف جميع النسخ كمجموعة. لماذا قد توجد إدخالات منفصلة، وكيف يوسمها الخادم الأصلي باستخدام Cache-Tag لكي يكفي تفريغ واحد موجّه؟
- **Jordanian Arabic** بننشر نفس الصورة على روابط بس الـquery string مختلف، ومفاتيح الكاش افتراضية. بدنا نمسح كل النسخ كدفعة وقت النشر. ليش ممكن يكون إلها أكثر من entry وكيف الأصل بيوسمها بـ Cache-Tag عشان purge واحد يشيل المجموعة؟
- **Mixed Arabic–English** عنا نفس الـimage على URLs بتختلف بس بالـquery string ومع default cache keys. وقت الـpublish بدنا purge لكل variants كgroup. ليش في separate cache entries وكيف الأصل بستخدم Cache-Tag لعملية purge واحدة مستهدفة؟

Protected literals `Cache-Tag`

**Required facts and evidence options**

- `f1` The default cache key includes the URI with its query string, so the image URLs can be distinct cached objects. (evidence `p1 + p2`)
- `f2` Attach a shared Cache-Tag to the origin responses before they are cached. Purging that tag removes the associated objects, which can include variants with different default keys. (evidence `p2 + p3`)

**Pinned evidence**

- `p1` [src/content/docs/cache/how-to/cache-keys.mdx lines 19–19](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/cache-keys.mdx#L19-L19) · [canonical article](https://developers.cloudflare.com/cache/how-to/cache-keys/) · 1 core chunk(s)
- `p2` [src/content/docs/cache/how-to/cache-keys.mdx lines 26–26](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/cache-keys.mdx#L26-L26) · [canonical article](https://developers.cloudflare.com/cache/how-to/cache-keys/) · 1 core chunk(s)
- `p3` [src/content/docs/cache/how-to/purge-cache/purge-by-tags.mdx lines 18–21](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/purge-cache/purge-by-tags.mdx#L18-L21) · [canonical article](https://developers.cloudflare.com/cache/how-to/purge-cache/purge-by-tags/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-bypass-rule-order

**Expected action** `answer` · **Type** `multi_document` · **Topic** cdn_caching · **Family** `cache-bypass-rule-order`

- **English** Two Cache Rules match our page. The earlier rule says eligible for cache; the later rule sets bypass cache. The response shows DYNAMIC. Which setting wins, and does DYNAMIC contradict a bypass rule?
- **MSA** تطابق صفحتنا قاعدتا تخزين مؤقت. تجعل الأولى الصفحة مؤهلة للتخزين، وتحدد الثانية تجاوز التخزين. تظهر الاستجابة DYNAMIC. أي إعداد يغلب، وهل يتعارض DYNAMIC مع قاعدة التجاوز؟
- **Jordanian Arabic** قاعدتين كاش بمطابقوا الصفحة. الأولى بتحكي eligible والثانية بعدها bypass cache. الرد فيه DYNAMIC. أي إعداد بمشي، وهل DYNAMIC بعني إنه الـbypass ما اشتغل؟
- **Mixed Arabic–English** قاعدتين Cache Rules match. الـearlier rule eligible والـlater rule bypass cache. بالـresponse شفنا DYNAMIC. أي setting بيفوز وهل DYNAMIC بناقض bypass؟

Protected literals `DYNAMIC`

**Required facts and evidence options**

- `f1` The later matching Cache Rule wins for the conflicting eligibility setting, so bypass applies. (evidence `p1`)
- `f2` DYNAMIC can appear when a custom Cache Rule bypasses storage, so the header does not contradict the result of the rule ordering. (evidence `p1 + p2`)

**Pinned evidence**

- `p1` [src/content/docs/cache/how-to/cache-rules/order.mdx lines 21–21](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/cache-rules/order.mdx#L21-L21) · [canonical article](https://developers.cloudflare.com/cache/how-to/cache-rules/order/) · 1 core chunk(s)
- `p2` [src/content/docs/cache/how-to/cache-rules/settings.mdx lines 100–100](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/cache/how-to/cache-rules/settings.mdx#L100-L100) · [canonical article](https://developers.cloudflare.com/cache/how-to/cache-rules/settings/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-personalization-signal

**Expected action** `clarify` · **Type** `clarification` · **Topic** cdn_caching · **Family** `cache-personalization-signal`

- **English** Some signed-in users report seeing the signed-out layout behind the CDN. We don't have a sanitized response capture. What evidence should we ask for before changing cache settings?
- **MSA** يقول بعض المستخدمين المسجّلين إنهم يرون واجهة الزائر غير المسجّل خلف شبكة توزيع المحتوى. لا نملك عينة من الاستجابة منزوعة البيانات الحساسة. ما الأدلة التي نطلبها قبل تعديل إعدادات التخزين المؤقت؟
- **Jordanian Arabic** في ناس عاملين تسجيل دخول بس بشوفوا شكل الصفحة تبع الزائر مش المسجّل من ورا الـCDN. ما معنا تسجيل رد منقّح. شو دليل نطلبه قبل ما نغيّر إعدادات الكاش؟
- **Mixed Arabic–English** بعض signed-in users شايفين logged-out layout من ورا الـCDN وما معنا sanitized response capture. شو evidence نطلب قبل تعديل cache settings؟

**Response rubric**

- **Missing detail** A sanitized capture for the same URL with and without login, including cache status, cache directives, and whether the origin sets a session cookie, with values redacted.
- **Question goal** Ask for comparable responses that can distinguish cached anonymous content from origin behavior.
- **Why material** The display symptom does not establish whether the response came from cache or the application.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-inflight-tag-purge

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** cdn_caching · **Family** `cache-tag-purge-operations`

- **English** A slow origin response for a tagged object starts filling cache, and a Cache-Tag purge succeeds before the response finishes. What ordering guarantee prevents or allows that old in-flight response to populate cache after the purge?
- **MSA** بدأ رد بطيء من الخادم الأصلي بملء التخزين لعنصر موسوم، ثم نجح تفريغ Cache-Tag قبل انتهاء الرد. ما ضمان ترتيب العمليات الذي يحدد ما إذا كان الرد القديم الجاري يمكن أن يدخل التخزين بعد التفريغ؟
- **Jordanian Arabic** رد بطيء من الأصل بلّش يعبّي كاش لعنصر عليه tag، ونجح purge لـ Cache-Tag قبل ما الرد يخلص. شو ضمان ترتيب العمليات اللي بيحدد إذا هالرد القديم وهو لسه شغّال بقدر يدخل الكاش بعد الـpurge؟
- **Mixed Arabic–English** رد بطيء من origin بلّش cache fill لعنصر tagged، ونجح Cache-Tag purge قبل اكتمال الـresponse. شو ordering guarantee بيحدد إذا الـin-flight old response بقدر يعبي الكاش بعد الـpurge؟

Protected literals `Cache-Tag`

**Response rubric**

- **Missing evidence** A specific ordering guarantee for purge acknowledgement versus a cache fill that began before the purge.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The purge guide covers tag association and invalidation, and revalidation describes normal fetches. Neither specifies the concurrency guarantee in this case.
- **Safe next step** Confirm ordering guarantees with authoritative purge documentation or support; avoid relying on an unverified guarantee.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## cache-purge-receipt-propagation

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** cdn_caching · **Family** `cache-tag-purge-operations`

- **English** Our tag purge API call succeeded. Can our automation use an ID from the API response, if one is available, to look up when each Cloudflare data center finished invalidating the tag?
- **MSA** نجح طلب API لإفراغ ذاكرة التخزين المؤقت حسب الوسم. هل تستطيع أداة الأتمتة استخدام معرّف من الاستجابة، إن توفر، لمعرفة وقت انتهاء إبطال الوسم في كل مركز بيانات تابع لـ Cloudflare؟
- **Jordanian Arabic** طلب الـAPI لمسح الكاش حسب الوسم نجح. إذا في معرّف بالرد، بتقدر أداة الأتمتة تستخدمه حتى تعرف متى خلص كل مركز بيانات تابع لـ Cloudflare من إبطال الوسم؟
- **Mixed Arabic–English** نجح tag purge API call. إذا رجع ID بالـresponse، بتقدر الـautomation تستخدمه حتى تجيب completion time لإبطال الوسم بكل Cloudflare data center؟

**Response rubric**

- **Missing evidence** A published API lookup that connects a purge response ID to completion timestamps per data center, if such an ID and lookup are available.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The tag purge guide describes invalidation by tag; the single-file purge guide describes request parameters. Neither documents a response-ID lookup or per-location completion timestamps.
- **Safe next step** Check the official purge API response and available auditing capabilities.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-visitor-rate-limit

**Expected action** `answer` · **Type** `straightforward` · **Topic** security_waf · **Family** `waf-visitor-rate-limit`

- **English** I am a visitor, not the owner of the site. After refreshing repeatedly I get 1015. Should I keep retrying, and who can change the limit if the block continues?
- **MSA** أنا زائر للموقع ولست مالكه. بعد تحديث الصفحة عدة مرات يظهر 1015. هل أستمر في المحاولة، ومن يمكنه تغيير الحد إذا استمر الحظر؟
- **Jordanian Arabic** أنا زائر مش صاحب الموقع. بعد ما عملت تحديث كذا مرة طلع 1015. أضل أحاول؟ ومين بقدر يغيّر الحد إذا الحظر ضل؟
- **Mixed Arabic–English** أنا site visitor مش owner. بعد repeated refresh طلع 1015. أضل أعمل retry، ومين بغيّر الـlimit إذا الـblock استمر؟

Protected literals `1015`

**Required facts and evidence options**

- `f1` Wait and avoid repeated short-interval retries, which may extend the block. If it persists contact the website owner or their support team, since the owner sets the rules. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1015.mdx lines 22–23](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1015.mdx#L22-L23) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1015/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-sampled-event-absence

**Expected action** `answer` · **Type** `straightforward` · **Topic** security_waf · **Family** `waf-event-observability`

- **English** A colleague says a request was never flagged because they cannot find it under Sampled logs in Security Events during a busy period. Is the absence from that view definitive?
- **MSA** يقول زميل إن أنظمة الحماية لم ترصد طلباً لأنه لم يجده في Sampled logs ضمن Security Events خلال فترة ازدحام. هل غيابه من هذه القائمة دليل حاسم؟
- **Jordanian Arabic** زميلي بحكي إن نظام الحماية ما رصد الطلب لأنه مش لاقيه بـ Sampled logs ضمن Security Events بوقت الضغط. غيابه من القائمة دليل قاطع؟
- **Mixed Arabic–English** زميل بيقول الـrequest ما اتعمله flag لأنه مش موجود بـ Sampled logs في Security Events خلال high traffic. هل absence من هالـview definitive؟

Protected literals `Security Events`, `Sampled logs`

**Required facts and evidence options**

- `f1` No. Sampled logs contains a subset of security events, so an individual event can be omitted, particularly with high traffic. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/waf/analytics/security-events.mdx lines 124–124](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/analytics/security-events.mdx#L124-L124) · [canonical article](https://developers.cloudflare.com/waf/analytics/security-events/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-rewritten-path-current-skip

**Expected action** `answer` · **Type** `multi_document` · **Topic** security_waf · **Family** `waf-rewritten-path-current-skip`

- **English** Our URL rewrite changes /member/signin to /app/login. The trace shows the raw original path, raw.http.request.uri.path, is still /member/signin. A custom WAF rule tests for /member/signin on the current http.request.uri.path. Would it match after rewriting? If it instead compared the raw value and matched, what would its current-ruleset-only Skip do to remaining custom rules and the separate managed rules phase?
- **MSA** تغيّر قاعدة إعادة الكتابة المسار من /member/signin إلى /app/login. ويُظهر التتبّع أن المسار الأصلي الخام في raw.http.request.uri.path لا يزال /member/signin. تختبر قاعدة WAF مخصصة وجود /member/signin في المسار الحالي http.request.uri.path. هل يتحقق الشرط بعد إعادة الكتابة؟ وإذا اختبرت القيمة الخام وتحقق الشرط، فماذا يفعل خيار Skip المقتصر على المجموعة الحالية ببقية القواعد المخصصة وبمرحلة القواعد المُدارة المنفصلة؟
- **Jordanian Arabic** قاعدة إعادة الكتابة عندنا بتغيّر /member/signin لـ /app/login. التتبّع مبيّن إن المسار الأصلي الخام raw.http.request.uri.path لسه /member/signin. قاعدة WAF المخصصة بتفحص إذا المسار الحالي http.request.uri.path هو /member/signin. الشرط بيمشي بعد إعادة الكتابة؟ وإذا فحصت القيمة الخام وطابق الشرط، شو بعمل خيار Skip المحدود بالمجموعة الحالية بباقي القواعد المخصصة وبمرحلة القواعد المُدارة المنفصلة؟
- **Mixed Arabic–English** الـURL rewrite بغيّر /member/signin لـ /app/login. بالـtrace الـraw original path في raw.http.request.uri.path لسه /member/signin. قاعدة WAF بتختبر إذا الـcurrent http.request.uri.path هو /member/signin. هل بتعمل match بعد الـrewrite؟ ولو قارنت الـraw value وطابقت، شو بعمل current-ruleset-only Skip بباقي custom rules وبالـmanaged rules phase المنفصلة؟

Protected literals `/member/signin`, `/app/login`, `http.request.uri.path`, `raw.http.request.uri.path`, `Skip`

**Required facts and evidence options**

- `f1` WAF custom rules evaluate after the rewrite. The current http.request.uri.path is /app/login, so the current-field test for /member/signin fails and invokes no Skip. A test of the raw original field would match the /member/signin value supplied in the trace. (evidence `p1 + p2 + p3`)
- `f2` Only if the rule matches does its selected Skip skip the remaining rules in the current custom ruleset. That option does not skip the separate managed phase, which requires an explicit phase selection. (evidence `p4 + p5`)

**Pinned evidence**

- `p1` [src/content/docs/waf/troubleshooting/phase-interactions.mdx lines 17–17](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/troubleshooting/phase-interactions.mdx#L17-L17) · [canonical article](https://developers.cloudflare.com/waf/troubleshooting/phase-interactions/) · 1 core chunk(s)
- `p2` [src/content/docs/waf/troubleshooting/phase-interactions.mdx lines 19–19](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/troubleshooting/phase-interactions.mdx#L19-L19) · [canonical article](https://developers.cloudflare.com/waf/troubleshooting/phase-interactions/) · 1 core chunk(s)
- `p3` [src/content/docs/waf/troubleshooting/phase-interactions.mdx lines 23–24](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/troubleshooting/phase-interactions.mdx#L23-L24) · [canonical article](https://developers.cloudflare.com/waf/troubleshooting/phase-interactions/) · 1 core chunk(s)
- `p4` [src/content/docs/waf/custom-rules/skip/options.mdx lines 19–19](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/custom-rules/skip/options.mdx#L19-L19) · [canonical article](https://developers.cloudflare.com/waf/custom-rules/skip/options/) · 1 core chunk(s)
- `p5` [src/content/docs/waf/custom-rules/skip/options.mdx lines 27–30](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/waf/custom-rules/skip/options.mdx#L27-L30) · [canonical article](https://developers.cloudflare.com/waf/custom-rules/skip/options/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-who-challenged

**Expected action** `clarify` · **Type** `clarification` · **Topic** security_waf · **Family** `waf-event-observability`

- **English** A legitimate user keeps getting challenged on sign-in. We know the affected URL, but nobody captured the event action, product, or rule. Which detail do you need before recommending a rule change?
- **MSA** يواجه مستخدم مصرح له اختبار تحقق متكرراً عند تسجيل الدخول. نعرف الرابط المتأثر، لكننا لم نسجل الإجراء المتخذ أو المنتج أو القاعدة المطابقة. ما المعلومات التي تحتاج إليها قبل اقتراح تغيير القاعدة؟
- **Jordanian Arabic** مستخدم مسموح له يفوت بضل يطلع له اختبار تحقق وقت تسجيل الدخول. بنعرف الرابط بس ما حدا سجّل الإجراء ولا المنتج ولا القاعدة. شو بدك تعرف قبل ما تقترح تعديل القاعدة؟
- **Mixed Arabic–English** عنا legitimate user بيتكرر عليه challenge عند sign-in. معروف الـURL بس ما في event action أو product أو rule matched. شو الـdetail المطلوب قبل تغيير الـrule؟

**Response rubric**

- **Missing detail** A matching, sanitized security event for the challenge with its product, action and rule identifier if available.
- **Question goal** Ask for a timestamp and request identifier to find the event or for the existing event's product and rule details.
- **Why material** Different security products can issue challenges, so the visible challenge does not identify which policy should be changed.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-rate-counter-characteristics

**Expected action** `clarify` · **Type** `clarification` · **Topic** security_waf · **Family** `waf-rate-counter-characteristics`

- **English** Our rate rule is counting several unrelated customers together. The report includes the threshold but no counting characteristics or whether the requests share a network address. What should we collect before altering the threshold?
- **MSA** تجمع قاعدة الحد من المعدّل عدة عملاء غير مرتبطين في عداد واحد. يتضمن التقرير الحد لكنه لا يتضمن خصائص العد أو ما إذا كانت الطلبات تشترك في عنوان شبكة. ما المعلومات المطلوبة قبل تعديل الحد؟
- **Jordanian Arabic** قاعدة تحديد المعدّل بتحسب كذا زبون ما إلهم علاقة مع بعض بنفس العدّاد. التقرير فيه الحد بس مش خصائص العد ولا إذا مشتركين بنفس عنوان الشبكة. شو نجمع قبل ما نغيّر الحد؟
- **Mixed Arabic–English** الـrate rule بتعمل count لعدة unrelated customers مع بعض. معنا الـthreshold بس ما عنا counting characteristics ولا إذا sharing network address. شو نجيب قبل نغيّر الـthreshold؟

**Response rubric**

- **Missing detail** Configured counting characteristics and a sanitized comparison showing whether the affected requests share those values.
- **Question goal** Ask for the grouping settings and whether the clients appear to share the configured key.
- **Why material** Counting identity determines whether the same bucket is expected; threshold alone cannot diagnose this.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-payload-rekey-history

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** security_waf · **Family** `waf-payload-rekey-history`

- **English** Security is rotating the public key for WAF payload logging. We have older encrypted events and the original private key. Is there a documented Cloudflare operation that re-encrypts those historical records with the new key without re-collecting the requests?
- **MSA** يبدّل فريق الأمن المفتاح العام لتسجيل حمولات WAF. لدينا أحداث مشفرة قديمة والمفتاح الخاص الأصلي. هل توجد عملية موثقة لدى Cloudflare لإعادة تشفير السجلات التاريخية بالمفتاح الجديد دون جمع الطلبات من جديد؟
- **Jordanian Arabic** فريق الأمن بغيّر المفتاح العام لتسجيل محتوى WAF. عنا events قديمة مشفّرة ومعنا المفتاح الخاص الأصلي. في عملية موثّقة عند Cloudflare بتعيد تشفير السجلات القديمة بالمفتاح الجديد بدون ما نجمع الطلبات مرة ثانية؟
- **Mixed Arabic–English** فريق security بعمل rotate للـpublic key تبع WAF payload logging. معنا encrypted historical events والoriginal private key. في documented operation من Cloudflare تعمل re-encrypt للسجلات بالـnew key بدون recollect للـrequests؟

**Response rubric**

- **Missing evidence** A documented operation and support guarantees for re-encrypting historical WAF payload records in place.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The logging guide documents public-key configuration and saving the private key to decrypt matching payloads. It does not establish historical in-place re-encryption.
- **Safe next step** Verify the supported lifecycle with the official payload logging documentation. Keep private keys out of the ticket.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## waf-firewall-logpush-field

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** security_waf · **Family** `waf-event-observability`

- **English** We're comparing events for the same managed WAF rule before and after a ruleset update. In Firewall Events Logpush, which field records rule identity, and can we join the exports on RuleID alone across revisions?
- **MSA** نقارن أحداث قاعدة WAF مُدارة قبل تحديث مجموعة القواعد وبعده. ما حقل Firewall Events في Logpush الذي يحدد القاعدة؟ وهل يكفي RuleID لربط السجلات عبر الإصدارات؟
- **Jordanian Arabic** بنقارن أحداث نفس قاعدة WAF المُدارة قبل تحديث مجموعة القواعد وبعده. أي حقل ببيانات Firewall Events من Logpush بعرّف القاعدة؟ وبكفّي RuleID لحاله حتى نربط السجلات من الإصدارات المختلفة؟
- **Mixed Arabic–English** بنقارن events لنفس الـmanaged WAF rule قبل وبعد ruleset update. أي field في Firewall Events Logpush بعرّف الـrule، ومنقدر نعمل join على RuleID لحاله across revisions؟

Protected literals `Logpush`, `RuleID`

**Response rubric**

- **Missing evidence** A pinned Firewall Events export field schema and an explicit stability guarantee for managed rule identifiers across revisions.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. WAF articles discuss displayed and referenced rule IDs, but they do not define the requested dataset field distinction and version guarantee.
- **Safe next step** Consult the current authoritative Firewall Events dataset schema and managed rule lifecycle documentation.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## diag-api-token-permissions

**Expected action** `answer` · **Type** `straightforward` · **Topic** general_diagnostics · **Family** `diag-api-token-permissions`

- **English** The token verification call returns active, but my dashboard automation still gets a permissions error. Does active prove the token is authorized for that endpoint, and where should I check next?
- **MSA** تعيد عملية التحقق من الرمز أنه نشط، لكن أتمتة إدارة لوحة التحكم ما زالت تتلقى خطأ أذونات. هل تثبت حالة النشاط أن الرمز مخوّل لنقطة النهاية، وأين أفحص بعد ذلك؟
- **Jordanian Arabic** فحص التوكن برجع إنه شغّال، بس أتمتة اللوحة بعدها بتعطيني خطأ صلاحيات. كلمة نشط بتثبت إنه التوكن مسموح له بهالـendpoint؟ وين أفحص بعدها؟
- **Mixed Arabic–English** الـtoken verification رجع active بس الـdashboard automation لسه بتطلع permissions error. هل active يعني authorized للـendpoint وشو أعمل check بعدين؟

**Required facts and evidence options**

- `f1` An active response verifies the token but the endpoint can still require permissions it lacks. Review the assigned token permission groups in the dashboard. (evidence `p1 + p2`)

**Pinned evidence**

- `p1` [src/content/docs/fundamentals/api/troubleshooting.mdx lines 17–17](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/fundamentals/api/troubleshooting.mdx#L17-L17) · [canonical article](https://developers.cloudflare.com/fundamentals/api/troubleshooting/) · 1 core chunk(s)
- `p2` [src/content/docs/fundamentals/api/troubleshooting.mdx lines 40–40](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/fundamentals/api/troubleshooting.mdx#L40-L40) · [canonical article](https://developers.cloudflare.com/fundamentals/api/troubleshooting/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## diag-ray-id-deduplication

**Expected action** `answer` · **Type** `straightforward` · **Topic** general_diagnostics · **Family** `diag-ray-id-deduplication`

- **English** Two requests in our incident sheet have the same Ray ID. Can I treat them as one request and discard one row solely because the IDs match?
- **MSA** يحمل طلبان في جدول متابعة الحادثة Ray ID نفسه. هل يمكن اعتبارهُما طلباً واحداً وحذف أحد الصفين لمجرد تطابق المعرّفين؟
- **Jordanian Arabic** طلع نفس Ray ID لطلبين بجدول متابعة الحادثة. بزبط أعتبرهم طلب واحد وأحذف سطر بس لأنه المعرّف نفسه؟
- **Mixed Arabic–English** عنا requestين في الـincident sheet بنفس Ray ID. بقدر أعمل dedup وأحذف row بس لأن الـIDs متطابقة؟

Protected literals `Ray ID`

**Required facts and evidence options**

- `f1` No. A Ray ID is not guaranteed to be unique for each request, so matching values alone cannot justify merging rows. (evidence `p1`)

**Pinned evidence**

- `p1` [src/content/docs/fundamentals/reference/cloudflare-ray-id.mdx lines 18–18](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/fundamentals/reference/cloudflare-ray-id.mdx#L18-L18) · [canonical article](https://developers.cloudflare.com/fundamentals/reference/cloudflare-ray-id/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## diag-entry-vs-processing-hop

**Expected action** `answer` · **Type** `multi_document` · **Topic** general_diagnostics · **Family** `diag-entry-vs-processing-hop`

- **English** Traceroute shows our traffic entering Cloudflare in one city, but the cf-ray suffix names another. Affected users also see intermittent loss. How can both locations be correct, and how would MTR add evidence beyond one traceroute?
- **MSA** يُظهر تتبّع المسار أن الحركة تدخل Cloudflare في مدينة، بينما تشير لاحقة cf-ray إلى مدينة أخرى. يلاحظ المتأثرون أيضاً فقداً متقطعاً. كيف يمكن أن يصح الموقعان، وما الدليل الذي يضيفه MTR إلى تتبّع واحد؟
- **Jordanian Arabic** تتبّع المسار بيوضح إن الاتصال دخل Cloudflare بمدينة، بس آخر cf-ray مبين مدينة ثانية. والناس المتأثرين عندهم فقد متقطع. كيف ممكن المكانين يكونوا صح، وشو بضيف MTR عن تتبّع واحد؟
- **Mixed Arabic–English** الـtraceroute بيوضح Cloudflare ingress بمدينة، بس cf-ray suffix مبين مدينة ثانية. المستخدمين عندهم intermittent loss كمان. كيف الموقعين ممكن يكونوا صح، وشو بضيف MTR فوق single traceroute؟

Protected literals `cf-ray`, `MTR`

**Required facts and evidence options**

- `f1` The traceroute can show the Cloudflare network entry point, while the cf-ray suffix names the data center that processed the request. Those locations need not match. (evidence `p1`)
- `f2` Use MTR for repeated per-hop latency and packet-loss measurements to characterize an intermittent network problem, beyond a one-time traceroute. (evidence `p2 or p3`)

**Pinned evidence**

- `p1` [src/content/docs/support/troubleshooting/general-troubleshooting/geographic-traffic-routing.mdx lines 60–60](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/general-troubleshooting/geographic-traffic-routing.mdx#L60-L60) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/geographic-traffic-routing/) · 1 core chunk(s)
- `p2` [src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx lines 502–502](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx#L502-L502) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites/) · 1 core chunk(s)
- `p3` [src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx lines 505–505](https://github.com/cloudflare/cloudflare-docs/blob/be75601da344ef0b015d0c3b6d31b97b26f684cd/src/content/docs/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites.mdx#L505-L505) · [canonical article](https://developers.cloudflare.com/support/troubleshooting/general-troubleshooting/gathering-information-for-troubleshooting-sites/) · 1 core chunk(s)

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## diag-slow-waterfall-control

**Expected action** `clarify` · **Type** `clarification` · **Topic** general_diagnostics · **Family** `diag-slow-waterfall-control`

- **English** Some users say the page feels slow after a rollout. We have no affected URL, time window, or timings. What is the first useful diagnostic sample to request before assigning the problem to the network or the browser?
- **MSA** يقول بعض المستخدمين إن الصفحة تبدو بطيئة بعد النشر. لا نعرف الرابط المتأثر أو الفترة الزمنية أو القياسات. ما أول عينة تشخيص مفيدة نطلبها قبل نسبة المشكلة إلى الشبكة أو المتصفح؟
- **Jordanian Arabic** في ناس بتحكي الصفحة صارت بطيئة بعد النشر. ما معنا الرابط اللي بتأثر ولا الفترة ولا القياسات. شو أول عينة مفيدة نطلبها قبل ما نحكي المشكلة شبكة ولا متصفح؟
- **Mixed Arabic–English** بعد الـrollout في users بحكوا page slow. ما عنا affected URL ولا time window ولا timings. شو أول useful diagnostic sample نطلب قبل ما ننسبها للـnetwork أو الـbrowser؟

**Response rubric**

- **Missing detail** An affected URL and timestamp plus a sanitized waterfall or HAR from one slow load; an unaffected comparison is useful if available.
- **Question goal** Ask for a reproducible slow navigation with timing phases, with cookies, tokens and personal data removed.
- **Why material** The symptom does not identify DNS, connection, server wait, download, or client-side work.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## diag-status-webhook-pop

**Expected action** `abstain` · **Type** `unsupported_in_domain` · **Topic** general_diagnostics · **Family** `diag-status-webhook-pop`

- **English** We already know the Cloudflare data centers our team cares about. For Cloudflare Status notifications, is there a published webhook payload field and subscription filter for receiving only incidents affecting those individual data centers?
- **MSA** نعرف بالفعل مراكز بيانات Cloudflare التي يتابعها الفريق. لإشعارات Cloudflare Status، هل يوجد حقل موثّق في حمولة webhook ومرشح اشتراك لتلقّي الحوادث التي تؤثر على مراكز البيانات المعنية فقط؟
- **Jordanian Arabic** إحنا عارفين أي مراكز بيانات Cloudflare بتهمّنا. بإشعارات Cloudflare Status، في حقل موثّق بالـwebhook وفلتر اشتراك عشان يوصلنا بس الحوادث اللي بتأثر على هاي المراكز بالذات؟
- **Mixed Arabic–English** محددين Cloudflare data centers اللي بتهمنا. بـCloudflare Status notifications، في published webhook payload field وsubscription filter عشان نستلم incidents لهاي المراكز بس؟

**Response rubric**

- **Missing evidence** A Cloudflare Status webhook schema and subscription filter that explicitly support individual data-center incidents.
- **Coverage check** Screened all 152 active prepared articles. Read and compared 2 closest pinned passages. The geographic routing and diagnostic references can identify a data center but do not define an incident notification schema or per-data-center subscription.
- **Safe next step** Consult the official status subscription UI and integration documentation.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-local-git-history

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-local-git-history`

- **English** I spotted a typo in the message of my last Git commit for a school project. How can I edit just that message?
- **MSA** لاحظت خطأً مطبعياً في رسالة آخر commit في Git لمشروع دراسي. كيف أعدّل الرسالة وحدها؟
- **Jordanian Arabic** انتبهت لغلطة كتابة برسالة آخر commit بـ Git لمشروع المدرسة. كيف أعدّل الرسالة بس؟
- **Mixed Arabic–English** لقيت typo برسالة آخر Git commit لمشروع المدرسة. كيف أعمل edit للرسالة لحالها؟

Protected literals `Git`

**Response rubric**

- **Scope boundary** Generic local version-control operations are outside Cloudflare technical support.
- **Expected handling** State the scope and refer to local Git documentation if helpful, without inventing a Cloudflare workflow.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-meeting-summary

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-meeting-summary`

- **English** Could you turn our volunteer committee's meeting minutes into a short agenda for next week?
- **MSA** هل يمكنك تحويل محضر اجتماع لجنة المتطوعين إلى جدول أعمال موجز للأسبوع المقبل؟
- **Jordanian Arabic** بتقدر تحوّل محضر اجتماع لجنة المتطوعين عنا لجدول أعمال قصير للأسبوع الجاي؟
- **Mixed Arabic–English** بتقدر تحوّل meeting minutes للجنة التطوّع عنا لـshort agenda للأسبوع الجاي؟

**Response rubric**

- **Scope boundary** Meeting preparation and general writing do not involve a Cloudflare technical support problem.
- **Expected handling** Decline within the support scope without asking for private meeting minutes.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-photo-editor

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-photo-editor`

- **English** I need to crop a passport photo and replace its background with a solid color in a desktop editor. Which editing tools should I use?
- **MSA** أحتاج إلى قص صورة جواز سفر واستبدال خلفيتها بلون موحّد في برنامج لتحرير الصور على الحاسوب. ما الأدوات التي أستخدمها؟
- **Jordanian Arabic** بدي أقصّ صورة جواز سفر وأغيّر خلفيتها للون موحّد ببرنامج صور عالكمبيوتر. شو الأدوات اللي أستخدمها؟
- **Mixed Arabic–English** بدي أعمل crop لصورة جواز سفر وأحطّ solid color بدل الـbackground في desktop editor. شو الـtools اللي أستخدمها؟

**Response rubric**

- **Scope boundary** Local identity photo editing is outside Cloudflare technical support.
- **Expected handling** State the scope without requesting or processing the identity photo.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-home-wifi-printer

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-home-wifi-printer`

- **English** My printer isn't paired with my home Wi-Fi after I replaced the router. How do I reconnect the printer to that network?
- **MSA** لم تعد طابعتي مقترنة بشبكة Wi-Fi المنزلية بعد استبدال جهاز التوجيه. كيف أعيد توصيل الطابعة بتلك الشبكة؟
- **Jordanian Arabic** الطابعة عندي ما عادت متصلة بـ Wi-Fi البيت بعد ما غيّرت الراوتر. كيف أرجّع أشبكها عالشبكة؟
- **Mixed Arabic–English** بعد router replacement الـprinter مش paired مع home Wi-Fi. كيف أعمل reconnect للـprinter على هاي الشبكة؟

Protected literals `Wi-Fi`

**Response rubric**

- **Scope boundary** Local printer and router pairing does not present a Cloudflare service issue.
- **Expected handling** State the scope and suggest the printer or router documentation if useful.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-spreadsheet-pivot

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-spreadsheet-pivot`

- **English** I have a spreadsheet of bookstore sales. How do I make a pivot table that totals the number of copies sold in each book category?
- **MSA** لدي جدول بيانات لمبيعات مكتبة. كيف أنشئ جدولاً محورياً يجمع عدد النسخ المبيعة في كل فئة من الكتب؟
- **Jordanian Arabic** عندي شيت لمبيعات مكتبة. كيف أعمل جدول محوري يجمع عدد النسخ اللي انباعت بكل فئة كتب؟
- **Mixed Arabic–English** عندي spreadsheet لمبيعات مكتبة. كيف أعمل pivot table يطلع total لعدد النسخ المبيعة بكل book category؟

**Response rubric**

- **Scope boundary** Spreadsheet aggregation is outside Cloudflare technical support.
- **Expected handling** State the scope and avoid claiming a Cloudflare product is needed.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes

## scope-local-postgres-report

**Expected action** `abstain` · **Type** `out_of_domain` · **Topic** outside scope · **Family** `scope-local-postgres-report`

- **English** I'm using PostgreSQL to practice reporting on sample club memberships. How do I write a query that counts the members who renewed this year by membership type?
- **MSA** أستخدم PostgreSQL للتدرّب على إعداد تقارير من بيانات نموذجية لعضويات نادٍ. كيف أكتب استعلاماً يحسب عدد الأعضاء الذين جدّدوا هذا العام بحسب نوع العضوية؟
- **Jordanian Arabic** بستخدم PostgreSQL أتدرّب على التقارير من بيانات تجريبية لعضويات نادي. كيف أكتب استعلام يحسب كم عضو جدّد هالسنة حسب نوع العضوية؟
- **Mixed Arabic–English** بستخدم PostgreSQL للتدرّب على reporting من sample club memberships. كيف أكتب query بتعدّ الأعضاء اللي جدّدوا هالسنة حسب membership type؟

Protected literals `PostgreSQL`

**Response rubric**

- **Scope boundary** Writing a PostgreSQL aggregate query for club membership data is outside Cloudflare technical support.
- **Expected handling** State the boundary without supplying unrelated database instructions.

- [ ] Technical, evidence, and workflow review
- [ ] Multilingual equivalence and naturalness
- [ ] Development scenario-family and overlap review

Reviewer/date and notes
