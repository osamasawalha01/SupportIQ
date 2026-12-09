import type { ReactNode } from 'react'
import type { DashboardReceiptViews, DashboardStatus, Fraction, OperationalMeasurement } from './api/generated/dashboard/types.gen'
import type { DashboardSection, Locale } from './navigation'
import { ownerCopy } from './owner-copy'

type Row = [string, ReactNode]
const slices = ['overall', 'straightforward', 'multi_document', 'en', 'msa', 'ar_jo', 'ar_en_mixed'] as const

export function OwnerMetrics({ locale, page, view, status, operation }: {
  locale: Locale; page: DashboardSection; view?: DashboardReceiptViews; status?: DashboardStatus; operation?: OperationalMeasurement;
}) {
  const copy = ownerCopy[locale]
  const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 })
  const ratio = (value: Fraction) => <bdi dir="ltr">{number.format(value.numerator)} / {number.format(value.denominator)} · {number.format(100 * value.numerator / value.denominator)}%</bdi>
  const code = (value: string) => <bdi dir="ltr" className="break-all font-mono text-sm">{value}</bdi>

  if (page === 'overview') {
    return <section className="owner-card" aria-label={copy.operational}>
      <h2 className="text-lg font-semibold">{copy.operational}</h2>
      <dl className="mt-4 space-y-3">
        {status && <div><dt className="text-ink-muted">{copy.persistence}</dt><dd>{copy[status.persistence]}</dd></div>}
        {operation && <>
          <div><dt className="text-ink-muted">{copy.cohort}</dt><dd><bdi dir="ltr">{operation.cohort.week_start_utc}</bdi></dd></div>
          <div><dt className="text-ink-muted">{copy.noEvidence}</dt><dd data-operational-state={operation.state}>
            {operation.state === 'visible' && operation.value ? <>{ratio(operation.value)}<p className="text-sm text-ink-muted">{copy.observations}</p></> : copy[operation.state]}
          </dd></div>
        </>}
      </dl>
    </section>
  }

  if (!view) return null
  const missing = <p className="owner-card" role="status">{copy.unavailable}</p>
  if (page === 'retrieval-quality') {
    const item = view.retrieval
    if (!('kind' in item)) return missing
    return <>
      <p className="text-sm text-ink-muted">{copy.historical}</p>
      <div className="owner-card overflow-x-auto">
        <table className="owner-table">
          <caption>{copy.coverage}</caption>
          <thead><tr><th scope="col">{copy.population}</th><th scope="col">{copy.baseline} <bdi>{number.format(item.baseline_budget)}</bdi></th>
            <th scope="col">{copy.promoted} <bdi>{number.format(item.promoted_budget)}</bdi></th></tr></thead>
          <tbody>{slices.map((slice) => {
            const measured = item.coverage[slice]
            return <tr key={slice}><th scope="row">{copy[slice]}</th>
              <td>{measured ? ratio(measured.baseline) : copy.unavailable}</td>
              <td>{measured ? ratio(measured.promoted) : copy.unavailable}</td></tr>
          })}</tbody>
        </table>
        <p className="mt-3 text-sm text-ink-muted">{copy.coverageNote}</p>
      </div>
      <MetricRows heading={copy.historical} rows={[
        [copy.availability, ratio(item.promoted_evidence_availability)],
        [copy.scenarios, number.format(item.scenario_groups)], [copy.families, number.format(item.scenario_families)],
        [copy.paired, <bdi>{item.paired_gains} / {item.paired_losses}</bdi>],
        [`${copy.latency} (${item.baseline_budget})`, <bdi>{number.format(item.baseline_latency.warm_http_p95_ms)} ms · {item.baseline_latency.warm_requests}/{item.baseline_latency.requests}</bdi>],
        [`${copy.latency} (${item.promoted_budget})`, <bdi>{number.format(item.promoted_latency.warm_http_p95_ms)} ms · {item.promoted_latency.warm_requests}/{item.promoted_latency.requests}</bdi>],
      ]} />
      <Provenance name={copy.provenance} rows={[[copy.benchmark, code(item.benchmark_version)], [copy.release, code(item.release_id)],
        [copy.benchmarkHash, code(item.benchmark_sha256)], [copy.scorer, code(item.scorer_version)], [copy.baselineProfile, code(item.baseline_profile_sha256)],
        [copy.receipt, code(item.receipt_sha256)], [copy.comparison, code(item.comparison_sha256)], [copy.profile, code(item.promoted_profile_sha256)]]} />
    </>
  }
  if (page === 'knowledge-review') {
    const item = view.grouping
    if (!('kind' in item)) return missing
    return <>
      <p className="text-sm text-ink-muted">{copy.rejected} · {copy.pending}</p>
      <MetricRows heading={copy.synthetic} rows={[[copy.samples, number.format(item.observations)], [copy.merge, ratio(item.precision)],
        [copy.recall, ratio(item.eligible_pair_recall)], [copy.falseMerges, number.format(item.false_merges)],
        [copy.groupTime, <bdi>{number.format(item.grouping_seconds)} s · {number.format(item.benchmark_rows)}</bdi>],
        [copy.workingSet, <bdi>{number.format(item.additional_working_set_mib_upper_bound)} MiB</bdi>]]} />
      <Provenance name={copy.provenance} rows={[[copy.synthetic, code(item.acceptance_sha256)], [copy.population, code(item.dataset_freeze_sha256)],
        [copy.groupTime, code(item.performance_sha256)]]} />
    </>
  }

  return <>
    {'kind' in view.corpus ? <>
      <MetricRows heading={copy.manifest} rows={[[copy.articles, number.format(view.corpus.articles)], [copy.chunks, number.format(view.corpus.chunks)],
        [copy.restrictedArticles, ratio(view.corpus.restricted_articles)], [copy.restrictedChunks, ratio(view.corpus.restricted_chunks)]]} />
      <Provenance name={copy.provenance} rows={[[copy.release, code(view.corpus.release_id)], [copy.revision, code(view.corpus.upstream_commit)],
        [copy.receipt, code(view.corpus.manifest_sha256)]]} />
    </> : missing}
    <p className="text-sm text-ink-muted">{copy.disabledGeneration} · {copy.unavailableMetrics} · {copy.deferred} · {copy.pending}</p>
    {[view.local_generation, view.groq_generation].map((study, index) => 'kind' in study
      ? <div key={study.study} className="space-y-3"><MetricRows heading={copy.drafts} rows={study.drafts.map((draft) => [draft.model,
        <>{ratio(draft.correctness)}{!draft.complete_arm && <span className="ms-2 text-ink-muted">{copy.incomplete}</span>}</>])} />
        <Provenance name={copy.provenance} rows={[[copy.receipt, code(study.receipt_sha256)]]} /></div>
      : <p key={index} className="owner-card" role="status">{copy.unavailable}</p>)}
  </>
}

function MetricRows({ heading, rows }: { heading: string; rows: Row[] }) {
  return <section className="owner-card"><h2 className="text-lg font-semibold">{heading}</h2><Rows rows={rows} /></section>
}

function Provenance({ name, rows }: { name: string; rows: Row[] }) {
  return <details className="owner-card"><summary className="cursor-pointer font-medium">{name}</summary><Rows rows={rows} /></details>
}

function Rows({ rows }: { rows: Row[] }) {
  return <dl className="mt-3 grid gap-3 sm:grid-cols-2">{rows.map(([label, value]) =>
    <div key={label} className="min-w-0"><dt className="text-sm text-ink-muted"><bdi>{label}</bdi></dt><dd className="mt-1">{value}</dd></div>,
  )}</dl>
}
