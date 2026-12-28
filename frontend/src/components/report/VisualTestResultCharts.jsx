import { useMemo, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  Download,
  HelpCircle,
  Info,
} from "lucide-react";

function computeMarkerPosition(value, low, high) {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  const hasLow = low !== null && low !== undefined;
  const hasHigh = high !== null && high !== undefined;
  if (!hasLow && !hasHigh) return null;

  if (hasLow && hasHigh && high > low) {
    const span = high - low;
    if (value < low) {
      const ratio = Math.min(1, (low - value) / Math.max(span, Math.abs(low) * 0.25, 0.001));
      return Math.max(4, 33.33 - ratio * 28);
    }
    if (value > high) {
      const ratio = Math.min(1, (value - high) / Math.max(span, Math.abs(high) * 0.25, 0.001));
      return Math.min(96, 66.66 + ratio * 28);
    }
    const inner = (value - low) / span;
    return 33.33 + inner * 33.33;
  }

  if (hasHigh && !hasLow) {
    if (value <= high) {
      const ratio = high > 0 ? Math.max(0, Math.min(1, value / high)) : 0.5;
      return 33.33 + ratio * 33.33;
    }
    const over = Math.min(1, (value - high) / Math.max(high * 0.5, 1));
    return Math.min(96, 66.66 + over * 28);
  }

  if (hasLow && !hasHigh) {
    if (value >= low) {
      return 50;
    }
    const under = Math.min(1, (low - value) / Math.max(Math.abs(low) * 0.5, 1));
    return Math.max(4, 33.33 - under * 28);
  }
  return null;
}

function fmtNum(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return "";
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(2)));
}

function getBoundaryDiffText(item) {
  const val = item.value_num;
  const low = item.ref_low;
  const high = item.ref_high;
  const unit = item.unit ? ` ${item.unit}` : "";
  if (val === null || val === undefined) return "Numeric value unavailable";
  if (low === null && high === null) return "Reference range not available";

  if (low !== null && val < low) {
    return `${fmtNum(low - val)}${unit} below the lower limit (${fmtNum(low)}${unit})`;
  }
  if (high !== null && val > high) {
    return `${fmtNum(val - high)}${unit} above the upper limit (${fmtNum(high)}${unit})`;
  }

  const dists = [];
  if (low !== null) dists.push(`${fmtNum(val - low)}${unit} from lower limit`);
  if (high !== null) dists.push(`${fmtNum(high - val)}${unit} from upper limit`);
  return `Within range · ${dists.join(" · ")}`;
}

function getVisualStyle(item) {
  if (item.alert_level === "critical") {
    return {
      label: "Critical",
      badge: "bg-red-50 text-[#DC2626] ring-red-200",
      marker: "bg-[#DC2626] ring-red-200",
      hex: "#DC2626",
      icon: AlertOctagon,
    };
  }
  if (item.comparison_status === "within_range" || item.comparison_status === "normal") {
    return {
      label: "Within Range",
      badge: "bg-[#E8F7F4] text-[#115E59] ring-[#0D9488]/30",
      marker: "bg-[#0D9488] ring-[#0D9488]/30",
      hex: "#0D9488",
      icon: CheckCircle2,
    };
  }
  if (item.comparison_status === "below_range") {
    return {
      label: "Below Range",
      badge: "bg-amber-50 text-amber-800 ring-[#F59E0B]/40",
      marker: "bg-[#F59E0B] ring-amber-200",
      hex: "#F59E0B",
      icon: AlertTriangle,
    };
  }
  if (item.comparison_status === "above_range") {
    return {
      label: "Above Range",
      badge: "bg-amber-50 text-amber-800 ring-[#F59E0B]/40",
      marker: "bg-[#F59E0B] ring-amber-200",
      hex: "#F59E0B",
      icon: AlertTriangle,
    };
  }
  if (item.comparison_status === "reference_range_unavailable") {
    return {
      label: "Range Unavailable",
      badge: "bg-[#EDF5FC] text-[#087fb9] ring-[#c4e0f2]",
      marker: "bg-[#087fb9] ring-blue-200",
      hex: "#087fb9",
      icon: Info,
    };
  }
  return {
    label: "Needs Review",
    badge: "bg-slate-100 text-[#475569] ring-slate-200",
    marker: "bg-slate-500 ring-slate-200",
    hex: "#64748B",
    icon: HelpCircle,
  };
}

function severityRank(item) {
  if (item.alert_level === "critical") return 0;
  if (item.comparison_status === "above_range" || item.comparison_status === "below_range") return 1;
  if (item.comparison_status === "unable_to_determine") return 2;
  if (item.comparison_status === "reference_range_unavailable") return 3;
  return 4;
}

export function exportInfographicPng(reportTitle, reportDate, items) {
  const width = 960;
  const headerH = 120;
  const cardH = 104;
  const gap = 14;
  const footerH = 66;
  const height = headerH + items.length * (cardH + gap) + footerH;
  const dpr = 2;

  const canvas = document.createElement("canvas");
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);

  // Background
  ctx.fillStyle = "#F4F8FB";
  ctx.fillRect(0, 0, width, height);

  // Header band
  const grad = ctx.createLinearGradient(0, 0, width, 0);
  grad.addColorStop(0, "#0D9488");
  grad.addColorStop(1, "#115E59");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, width, 96);

  ctx.fillStyle = "#FFFFFF";
  ctx.font = "bold 24px system-ui, -apple-system, sans-serif";
  ctx.fillText("MediAssist AI  •  Visual Test Result Charts", 36, 46);
  ctx.font = "14px system-ui, -apple-system, sans-serif";
  ctx.fillStyle = "#D5F5F0";
  ctx.fillText(`${reportTitle || "Medical Report"}${reportDate ? `  •  ${reportDate}` : ""}  •  ${items.length} test(s)`, 36, 74);

  let y = headerH;
  items.forEach((item) => {
    const st = getVisualStyle(item);
    // Card background
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#DCE7EF";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(32, y, width - 64, cardH, 14);
    ctx.fill();
    ctx.stroke();

    // Test name & value
    ctx.fillStyle = "#172B3A";
    ctx.font = "bold 16px system-ui, -apple-system, sans-serif";
    ctx.fillText(item.test_name, 52, y + 30);

    const valText = `${item.value_raw || "—"}${item.unit ? ` ${item.unit}` : ""}`;
    ctx.fillStyle = "#172B3A";
    ctx.font = "bold 17px system-ui, -apple-system, sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(`${valText}  [${st.label}]`, width - 52, y + 30);
    ctx.textAlign = "left";

    // Bar
    const bx = 52;
    const by = y + 48;
    const bw = width - 104;
    const bh = 14;
    const third = bw / 3;

    ctx.fillStyle = "#FEF3C7";
    ctx.fillRect(bx, by, third, bh);
    ctx.fillStyle = "#CCFBF1";
    ctx.fillRect(bx + third, by, third, bh);
    ctx.fillStyle = "#FEF3C7";
    ctx.fillRect(bx + third * 2, by, third, bh);

    // Zone dividers
    ctx.fillStyle = "#94A3B8";
    ctx.fillRect(bx + third, by - 2, 1.5, bh + 4);
    ctx.fillRect(bx + third * 2, by - 2, 1.5, bh + 4);

    // Marker
    const pos = computeMarkerPosition(item.value_num, item.ref_low, item.ref_high);
    if (pos !== null) {
      const mx = bx + (pos / 100) * bw;
      ctx.fillStyle = st.hex;
      ctx.beginPath();
      ctx.arc(mx, by + bh / 2, 9, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 2.5;
      ctx.stroke();
    }

    // Labels
    ctx.fillStyle = "#64748B";
    ctx.font = "12px system-ui, -apple-system, sans-serif";
    const refLabel = item.ref_text ? `Ref: ${item.ref_text}${item.unit ? ` ${item.unit}` : ""}` : "Ref: Unavailable";
    ctx.fillText(`${refLabel}   •   ${getBoundaryDiffText(item)}`, 52, y + 86);

    y += cardH + gap;
  });

  // Footer disclaimer
  ctx.fillStyle = "#64748B";
  ctx.font = "11px system-ui, -apple-system, sans-serif";
  ctx.fillText(
    "Educational visualization only — reference ranges are not diagnostic thresholds. Discuss all findings with a qualified healthcare professional.",
    36,
    height - 28
  );

  const link = document.createElement("a");
  const safeName = (reportTitle || "mediassist_report").replace(/[^a-z0-9]+/gi, "_").toLowerCase();
  link.download = `${safeName}_visual_charts.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

export default function VisualTestResultCharts({ reportTitle, reportDate, results = [] }) {
  const [filter, setFilter] = useState("all");
  const [sortByConcern, setSortByConcern] = useState(true);

  const counts = useMemo(() => {
    return {
      all: results.length,
      within: results.filter((r) => r.comparison_status === "within_range" || r.comparison_status === "normal").length,
      below: results.filter((r) => r.comparison_status === "below_range").length,
      above: results.filter((r) => r.comparison_status === "above_range").length,
    };
  }, [results]);

  const displayed = useMemo(() => {
    const filtered = results.filter((r) => {
      if (filter === "within") return r.comparison_status === "within_range" || r.comparison_status === "normal";
      if (filter === "below") return r.comparison_status === "below_range";
      if (filter === "above") return r.comparison_status === "above_range";
      return true;
    });
    if (!sortByConcern) return filtered;
    return [...filtered].sort((a, b) => severityRank(a) - severityRank(b));
  }, [results, filter, sortByConcern]);

  if (!results || results.length === 0) return null;

  return (
    <section className="space-y-4">
      {/* Header + Controls */}
      <div className="rounded-[20px] border border-[#dce7ef] bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#E8F7F4] text-[#0D9488]">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div>
              <h3 className="font-display text-lg font-bold text-[#172B3A]">Visual Test Result Charts</h3>
              <p className="text-xs text-[#718096]">
                Three-zone horizontal bars showing where each extracted result sits relative to its reference range
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => exportInfographicPng(reportTitle, reportDate, displayed)}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-4 py-2 text-xs font-semibold text-white shadow-xs transition-all hover:opacity-95 cursor-pointer self-start"
          >
            <Download className="h-3.5 w-3.5" /> Download PNG Infographic
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {[
              { id: "all", label: `All Tests (${counts.all})` },
              { id: "within", label: `Within Range (${counts.within})` },
              { id: "below", label: `Below Range (${counts.below})` },
              { id: "above", label: `Above Range (${counts.above})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                  filter === tab.id
                    ? "bg-[#0D9488] text-white shadow-xs"
                    : "bg-[#F4F8FB] text-[#475569] hover:bg-[#E8F7F4] hover:text-[#115E59]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setSortByConcern((v) => !v)}
            className="rounded-xl border border-[#d4e1ec] bg-white px-3 py-1.5 text-xs font-semibold text-[#172B3A] hover:border-[#0D9488] cursor-pointer"
          >
            Sort: {sortByConcern ? "Most concerning first" : "Report order"}
          </button>
        </div>
      </div>

      {/* Cards Grid */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {displayed.map((item) => {
          const st = getVisualStyle(item);
          const StatusIcon = st.icon;
          const pos = computeMarkerPosition(item.value_num, item.ref_low, item.ref_high);
          const diffText = getBoundaryDiffText(item);
          const g = item.guidance || {};

          return (
            <article
              key={item.id || `${item.test_name}-${item.value_raw}`}
              className="rounded-[20px] border border-[#dce7ef] bg-white p-5 shadow-xs space-y-3.5 transition-all hover:shadow-[0_10px_24px_-14px_rgba(13,148,136,0.2)]"
            >
              {/* Top Row */}
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h4 className="font-display text-sm font-bold text-[#172B3A]">{item.test_name}</h4>
                    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold ring-1 ${st.badge}`}>
                      <StatusIcon className="h-3 w-3" /> {st.label}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#718096]">
                    Reference range:{" "}
                    <strong className="text-[#334155]">
                      {item.ref_text || "Unavailable"}
                      {item.ref_text && item.ref_low !== null && item.unit ? ` ${item.unit}` : ""}
                    </strong>
                    {item.ref_source === "reference_database" && (
                      <span className="ml-1.5 rounded-full bg-[#E8F7F4] px-2 py-0.5 text-[9.5px] font-semibold text-[#115E59]">
                        Reference DB
                      </span>
                    )}
                    {item.ref_source === "uploaded_report" && (
                      <span className="ml-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-[9.5px] font-medium text-[#64748b]">
                        Uploaded Report
                      </span>
                    )}
                  </p>
                </div>

                <div className="text-right shrink-0">
                  <p className="font-display text-2xl font-bold leading-none text-[#172B3A]">
                    {item.value_raw || "—"}
                  </p>
                  {item.unit && <p className="mt-1 text-[11px] font-medium text-[#718096]">{item.unit}</p>}
                </div>
              </div>

              {/* Three-Zone Horizontal Bar */}
              {pos !== null ? (
                <div className="space-y-1.5 pt-1">
                  <div className="relative flex h-4 w-full overflow-visible rounded-full">
                    <div className="h-full w-1/3 rounded-l-full bg-amber-100" />
                    <div className="h-full w-1/3 border-x border-white bg-[#CCFBF1]" />
                    <div className="h-full w-1/3 rounded-r-full bg-amber-100" />

                    {/* Marker */}
                    <div
                      style={{ left: `${pos}%` }}
                      className={`absolute top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white shadow-md ring-2 ${st.marker}`}
                      title={`Patient value: ${item.value_raw} ${item.unit || ""}`}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] font-medium text-[#718096]">
                    <span>Below Range{item.ref_low !== null ? ` (< ${fmtNum(item.ref_low)})` : ""}</span>
                    <span className="text-[#115E59] font-semibold">Normal Range</span>
                    <span>Above Range{item.ref_high !== null ? ` (> ${fmtNum(item.ref_high)})` : ""}</span>
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-[#F4F8FB] px-3 py-2 text-[11px] text-[#64748B]">
                  Visual range bar unavailable — no compatible reference range supplied.
                </div>
              )}

              {/* Boundary difference */}
              <p className="text-xs font-medium text-[#334155]">{diffText}</p>

              {/* Expandable Plain-English Explanation */}
              <details className="rounded-xl border border-[#e4ecf4] bg-[#F4F8FB]/70 text-xs">
                <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2 font-semibold text-[#0D9488]">
                  <span>Understand this test</span>
                  <ChevronDown className="h-3.5 w-3.5" />
                </summary>
                <div className="space-y-1.5 border-t border-[#e4ecf4] px-3 py-2.5 text-[#334155]">
                  {g.what_it_means && (
                    <p><strong className="text-[#172B3A]">What it measures:</strong> {g.what_it_means}</p>
                  )}
                  {g.what_happened && (
                    <p><strong className="text-[#172B3A]">What it means here:</strong> {g.what_happened}</p>
                  )}
                  {g.possible_reasons?.length > 0 && (
                    <p><strong className="text-[#172B3A]">Possible reasons:</strong> {g.possible_reasons.join(" ")}</p>
                  )}
                  <p className="pt-1 text-[10.5px] italic text-[#718096]">
                    Reference ranges are not diagnostic thresholds. Discuss findings with a qualified healthcare professional.
                  </p>
                </div>
              </details>
            </article>
          );
        })}
      </div>
    </section>
  );
}
