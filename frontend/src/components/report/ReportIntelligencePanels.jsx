import { useState } from "react";
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowDownRight,
  ArrowRightLeft,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  GitCompareArrows,
  HelpCircle,
  Layers,
  MessageSquareText,
  Minus,
  Sparkles,
} from "lucide-react";
import { api } from "../../services/api.js";

export function AiReportSummaryCard({ aiSummary }) {
  if (!aiSummary) return null;
  return (
    <section className="relative overflow-hidden rounded-[20px] border border-[#cde6e3] bg-white p-6 shadow-[0_8px_28px_-14px_rgba(13,148,136,0.18)]">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-gradient-to-r from-[#0D9488] via-[#14b8a6] to-[#115E59]" />
      <div className="flex items-start gap-3.5">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0D9488] to-[#115E59] text-white shadow-sm">
          <Sparkles className="h-5 w-5" />
        </div>
        <div className="space-y-1">
          <h3 className="font-display text-lg font-bold text-[#172B3A]">AI Medical Report Summary</h3>
          <p className="text-xs text-[#718096]">Plain-English overview generated strictly from your extracted results</p>
        </div>
      </div>

      <p className="mt-4 rounded-2xl bg-[#F4F8FB] p-4 text-sm leading-relaxed text-[#172B3A]">
        {aiSummary.overview}
      </p>

      {aiSummary.abnormal_findings?.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-[#718096]">
            Results Outside Supplied Reference Ranges
          </p>
          <div className="flex flex-wrap gap-2">
            {aiSummary.abnormal_findings.map((f, idx) => (
              <span
                key={`${f.test_name}-${idx}`}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ${
                  f.alert_level === "critical"
                    ? "bg-red-50 text-[#DC2626] ring-red-200"
                    : "bg-amber-50 text-amber-800 ring-[#F59E0B]/40"
                }`}
              >
                {f.alert_level === "critical" ? (
                  <AlertOctagon className="h-3.5 w-3.5" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" />
                )}
                {f.test_name}: {f.value}
              </span>
            ))}
          </div>
        </div>
      )}

      {aiSummary.doctor_questions?.length > 0 && (
        <div className="mt-5 rounded-2xl border border-[#cde6e3] bg-[#E8F7F4]/55 p-4">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-[#115E59]">
            <MessageSquareText className="h-4 w-4" /> Understanding Your Results · Questions for Your Doctor
          </p>
          <ul className="space-y-1.5 text-xs text-[#172B3A]">
            {aiSummary.doctor_questions.map((q, i) => (
              <li key={i} className="flex items-start gap-2">
                <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0D9488]" />
                <span>{q}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-3 text-[11px] italic text-[#718096]">{aiSummary.disclaimer}</p>
    </section>
  );
}

export function RelationshipsPanel({ relationships = [] }) {
  if (!relationships || relationships.length === 0) return null;
  return (
    <section className="space-y-3">
      <div className="flex items-center gap-2">
        <Activity className="h-4 w-4 text-[#0D9488]" />
        <h3 className="font-display text-base font-bold text-[#172B3A]">
          Related Parameter Insights ({relationships.length})
        </h3>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {relationships.map((rel) => (
          <article
            key={rel.key}
            className="rounded-[20px] border border-[#dce7ef] bg-white p-5 shadow-xs space-y-2.5"
          >
            <div className="flex items-start justify-between gap-2">
              <h4 className="font-display text-sm font-bold text-[#172B3A]">{rel.title}</h4>
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-[10.5px] font-semibold ring-1 ${
                  rel.abnormal_tests?.length > 0
                    ? "bg-amber-50 text-amber-800 ring-[#F59E0B]/40"
                    : rel.sufficient_data
                    ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                    : "bg-slate-100 text-[#64748b] ring-slate-200"
                }`}
              >
                {rel.abnormal_tests?.length > 0
                  ? `${rel.abnormal_tests.length} out of range`
                  : rel.sufficient_data
                  ? "Within range"
                  : "Single test"}
              </span>
            </div>
            <p className="text-xs leading-relaxed text-[#475569]">{rel.explanation}</p>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {rel.tests_found.map((t) => (
                <span
                  key={t}
                  className="rounded-lg bg-[#EDF5FC] px-2 py-0.5 text-[10.5px] font-medium text-[#087fb9]"
                >
                  {t}
                </span>
              ))}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

export function CategoryAccordion({ categories = [] }) {
  if (!categories || categories.length === 0) return null;
  return (
    <section className="space-y-3">
      <div className="flex items-center gap-2">
        <Layers className="h-4 w-4 text-[#0D9488]" />
        <h3 className="font-display text-base font-bold text-[#172B3A]">
          Tests Grouped by Medical Category ({categories.length})
        </h3>
      </div>

      <div className="space-y-3">
        {categories.map((cat, idx) => {
          const outOfRange = cat.above_count + cat.below_count;
          const normalPct = cat.total ? Math.round((cat.normal_count / cat.total) * 100) : 0;
          return (
            <details
              key={cat.key}
              open={idx === 0 || outOfRange > 0 || cat.critical_count > 0}
              className="group overflow-hidden rounded-[20px] border border-[#dce7ef] bg-white shadow-xs"
            >
              <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-3 px-5 py-4 hover:bg-[#F4F8FB] transition-colors">
                <div className="flex items-center gap-3">
                  <span className="font-display text-sm font-bold text-[#172B3A]">{cat.title}</span>
                  <span className="rounded-full bg-[#EDF5FC] px-2 py-0.5 text-[10.5px] font-bold text-[#087fb9]">
                    {cat.total} test{cat.total === 1 ? "" : "s"}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[10.5px] font-semibold">
                  {cat.normal_count > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-700 ring-1 ring-emerald-200">
                      <CheckCircle2 className="h-3 w-3" /> {cat.normal_count} Normal
                    </span>
                  )}
                  {outOfRange > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-amber-800 ring-1 ring-[#F59E0B]/40">
                      <AlertTriangle className="h-3 w-3" /> {outOfRange} Out of range
                    </span>
                  )}
                  {cat.critical_count > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[#DC2626] ring-1 ring-red-200">
                      <AlertOctagon className="h-3 w-3" /> {cat.critical_count} Critical
                    </span>
                  )}
                  {cat.range_unavailable_count > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#EDF5FC] px-2 py-0.5 text-[#087fb9] ring-1 ring-[#c4e0f2]">
                      {cat.range_unavailable_count} No Range
                    </span>
                  )}
                  {cat.verification_count > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[#475569] ring-1 ring-slate-200">
                      <HelpCircle className="h-3 w-3" /> {cat.verification_count} Needs Review
                    </span>
                  )}
                  <ChevronDown className="h-4 w-4 text-[#718096] transition-transform group-open:rotate-180" />
                </div>
              </summary>

              <div className="border-t border-[#edf3f9] p-5 space-y-3">
                {/* Category mini distribution bar */}
                <div className="flex items-center gap-3 text-[11px] text-[#718096]">
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#EDF5FC]">
                    <div
                      className="h-full rounded-full bg-[#0D9488] transition-all"
                      style={{ width: `${normalPct}%` }}
                    />
                  </div>
                  <span className="font-semibold text-[#172B3A]">{normalPct}% within range</span>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#edf3f9] text-[10.5px] uppercase tracking-wider text-[#718096]">
                        <th className="py-2 pr-3">Test</th>
                        <th className="py-2 pr-3">Result</th>
                        <th className="py-2 pr-3">Reference Range</th>
                        <th className="py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#f1f5f9]">
                      {cat.tests.map((t) => (
                        <tr key={t.id}>
                          <td className="py-2.5 pr-3 font-semibold text-[#172B3A]">{t.test_name}</td>
                          <td className="py-2.5 pr-3 font-mono text-[#172B3A]">
                            {t.value_raw || "—"} {t.unit || ""}
                          </td>
                          <td className="py-2.5 pr-3 text-[#718096]">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span>{t.ref_text || "Not supplied"}</span>
                              {t.ref_source === "reference_database" && (
                                <span
                                  title={t.ref_source_detail || "Local medical reference database"}
                                  className="inline-flex rounded-full bg-[#E8F7F4] px-2 py-0.5 text-[9.5px] font-semibold text-[#115E59] ring-1 ring-[#0D9488]/20"
                                >
                                  Medical reference DB
                                </span>
                              )}
                              {t.ref_source === "uploaded_report" && (
                                <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[9.5px] font-medium text-[#64748b]">
                                  Uploaded report
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="py-2.5">
                            <span
                              className={`inline-flex rounded-full px-2 py-0.5 text-[10.5px] font-semibold ring-1 ${
                                t.alert_level === "critical"
                                  ? "bg-red-50 text-[#DC2626] ring-red-200"
                                  : t.comparison_status === "within_range" || t.comparison_status === "normal"
                                  ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                                  : t.comparison_status === "above_range" || t.comparison_status === "below_range"
                                  ? "bg-amber-50 text-amber-800 ring-[#F59E0B]/40"
                                  : t.comparison_status === "reference_range_unavailable"
                                  ? "bg-[#EDF5FC] text-[#087fb9] ring-[#c4e0f2]"
                                  : "bg-slate-100 text-[#475569] ring-slate-200"
                              }`}
                            >
                              {t.alert_level === "critical"
                                ? "Critical"
                                : t.comparison_status === "within_range" || t.comparison_status === "normal"
                                ? "Within Range"
                                : t.comparison_status === "above_range"
                                ? "Above Range"
                                : t.comparison_status === "below_range"
                                ? "Below Range"
                                : t.comparison_status === "reference_range_unavailable"
                                ? "Reference Range Unavailable"
                                : "Needs Review"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </details>
          );
        })}
      </div>
    </section>
  );
}

export function ReportComparisonPanel({ reports = [], currentReportId = null }) {
  const [prevId, setPrevId] = useState("");
  const [currId, setCurrId] = useState(currentReportId ? String(currentReportId) : "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [data, setData] = useState(null);

  if (reports.length < 2) return null;

  const handleCompare = async () => {
    if (!prevId || !currId) return setError("Select both a previous report and a current report.");
    if (prevId === currId) return setError("Choose two different reports to compare.");
    setLoading(true);
    setError("");
    try {
      const res = await api.compareReports(prevId, currId);
      setData(res);
    } catch (err) {
      setError(err.message || "Could not compare selected reports.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="rounded-[20px] border border-[#dce7ef] bg-white p-6 shadow-xs space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#EDF5FC] text-[#087fb9]">
            <GitCompareArrows className="h-5 w-5" />
          </div>
          <div>
            <h3 className="font-display text-base font-bold text-[#172B3A]">Report Comparison &amp; Health Trends</h3>
            <p className="text-xs text-[#718096]">Compare matching laboratory tests with identical units across two reports</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <select
          value={prevId}
          onChange={(e) => setPrevId(e.target.value)}
          className="h-10 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3 text-xs font-medium text-[#172B3A]"
        >
          <option value="">Select Previous Report...</option>
          {reports.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title} ({r.report_date || r.created_at.slice(0, 10)})
            </option>
          ))}
        </select>

        <select
          value={currId}
          onChange={(e) => setCurrId(e.target.value)}
          className="h-10 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3 text-xs font-medium text-[#172B3A]"
        >
          <option value="">Select Current Report...</option>
          {reports.map((r) => (
            <option key={r.id} value={r.id}>
              {r.title} ({r.report_date || r.created_at.slice(0, 10)})
            </option>
          ))}
        </select>

        <button
          type="button"
          disabled={loading}
          onClick={handleCompare}
          className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-4 text-xs font-semibold text-white shadow-xs transition-all hover:opacity-95 disabled:opacity-50 cursor-pointer"
        >
          <ArrowRightLeft className="h-3.5 w-3.5" /> {loading ? "Comparing..." : "Compare Reports"}
        </button>
      </div>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#DC2626]">{error}</p>}

      {data && (
        <div className="space-y-3 pt-2">
          {data.comparisons.length === 0 ? (
            <p className="rounded-xl bg-[#F4F8FB] p-4 text-xs text-[#718096]">
              No matching laboratory tests with identical units were found between these two reports.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#edf3f9] text-[10.5px] uppercase tracking-wider text-[#718096]">
                    <th className="py-2 pr-3">Test</th>
                    <th className="py-2 pr-3">Previous ({data.previous_report.report_date?.slice(0, 10)})</th>
                    <th className="py-2 pr-3">Current ({data.current_report.report_date?.slice(0, 10)})</th>
                    <th className="py-2 pr-3">Change</th>
                    <th className="py-2">Ref. Ranges</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f1f5f9]">
                  {data.comparisons.map((row) => (
                    <tr key={row.test_name}>
                      <td className="py-2.5 pr-3 font-semibold text-[#172B3A]">{row.test_name}</td>
                      <td className="py-2.5 pr-3 font-mono text-[#475569]">{row.previous_value} {row.unit}</td>
                      <td className="py-2.5 pr-3 font-mono font-semibold text-[#172B3A]">{row.current_value} {row.unit}</td>
                      <td className="py-2.5 pr-3">
                        <span className="inline-flex items-center gap-1 font-semibold text-[#115E59]">
                          {row.trend === "increased" ? (
                            <ArrowUpRight className="h-3.5 w-3.5 text-[#0D9488]" />
                          ) : row.trend === "decreased" ? (
                            <ArrowDownRight className="h-3.5 w-3.5 text-[#087fb9]" />
                          ) : (
                            <Minus className="h-3.5 w-3.5 text-[#94a3b8]" />
                          )}
                          {row.difference !== null ? `${row.difference > 0 ? "+" : ""}${row.difference}` : "—"}
                          {row.percent_change !== null ? ` (${row.percent_change > 0 ? "+" : ""}${row.percent_change}%)` : ""}
                        </span>
                      </td>
                      <td className="py-2.5 text-[11px] text-[#718096]">
                        Prev: {row.previous_ref} · Curr: {row.current_ref}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data.skipped_unit_mismatch?.length > 0 && (
            <p className="text-[11px] text-amber-800">
              Skipped due to differing units: {data.skipped_unit_mismatch.join(", ")}
            </p>
          )}
          <p className="text-[11px] italic text-[#718096]">{data.note}</p>
        </div>
      )}
    </section>
  );
}
