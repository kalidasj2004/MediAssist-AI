import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertOctagon,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  FileText,
  HelpCircle,
  Info,
  Pencil,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import LoadingSpinner from "../components/LoadingSpinner.jsx";
import {
  AiReportSummaryCard,
  CategoryAccordion,
  RelationshipsPanel,
  ReportComparisonPanel,
} from "../components/report/ReportIntelligencePanels.jsx";
import VisualTestResultCharts, { exportInfographicPng } from "../components/report/VisualTestResultCharts.jsx";
import { api } from "../services/api.js";

const ACCEPTED_EXT = ["pdf", "jpg", "jpeg", "png"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

const PIPELINE_STEPS = [
  "Uploading document",
  "Reading PDF / image",
  "Extracting tests & values",
  "Validating & analyzing",
  "Generating alerts & visuals",
];

function formatDate(ts) {
  if (!ts) return "";
  const iso = ts.includes("T") ? ts : `${ts.replace(" ", "T")}Z`;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatBytes(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getAlertVisual(alertLevel) {
  switch (alertLevel) {
    case "normal":
      return {
        label: "NORMAL",
        icon: CheckCircle2,
        badge: "bg-emerald-50 text-emerald-700 ring-emerald-200",
        border: "border-emerald-200/80",
        bg: "bg-emerald-50/20",
        iconColor: "text-emerald-600",
        marker: "bg-emerald-600",
      };
    case "attention":
      return {
        label: "ATTENTION",
        icon: AlertTriangle,
        badge: "bg-amber-50 text-amber-800 ring-amber-300",
        border: "border-amber-300/80",
        bg: "bg-amber-50/25",
        iconColor: "text-amber-600",
        marker: "bg-amber-500",
      };
    case "critical":
      return {
        label: "CRITICAL – REQUIRES ATTENTION",
        icon: AlertOctagon,
        badge: "bg-red-50 text-red-700 ring-red-300",
        border: "border-red-300",
        bg: "bg-red-50/35",
        iconColor: "text-red-600",
        marker: "bg-red-600",
      };
    case "no_range":
      return {
        label: "REFERENCE RANGE UNAVAILABLE",
        icon: Info,
        badge: "bg-[#EDF5FC] text-[#087fb9] ring-[#c4e0f2]",
        border: "border-[#c4e0f2]",
        bg: "bg-[#F4F8FB]",
        iconColor: "text-[#087fb9]",
        marker: "bg-[#087fb9]",
      };
    default:
      return {
        label: "NEEDS REVIEW",
        icon: HelpCircle,
        badge: "bg-slate-100 text-[#4a5a70] ring-slate-300",
        border: "border-slate-200",
        bg: "bg-slate-50/60",
        iconColor: "text-[#718096]",
        marker: "bg-slate-500",
      };
  }
}

/** Clean SVG Donut Breakdown Chart reflecting ACTUAL extracted report counts */
function BreakdownDonutChart({ summary }) {
  const total = summary?.total_tests || 0;
  if (total === 0) return null;

  const segments = [
    { label: "Within Range", count: summary.normal_count, color: "#10b981" },
    {
      label: "Attention (Out of Range)",
      count: Math.max(0, summary.above_count + summary.below_count - summary.critical_count),
      color: "#f59e0b",
    },
    { label: "Potentially Critical", count: summary.critical_count, color: "#ef4444" },
    { label: "Needs Verification", count: summary.verification_count, color: "#94a3b8" },
  ].filter((s) => s.count > 0);

  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <div className="relative h-36 w-36 shrink-0">
        <svg viewBox="0 0 140 140" className="h-full w-full -rotate-90" aria-label="Report result distribution chart">
          <circle cx="70" cy="70" r={radius} fill="none" stroke="#edf3f9" strokeWidth="18" />
          {segments.map((seg) => {
            const len = (seg.count / total) * circumference;
            const dashOffset = -offset;
            offset += len;
            return (
              <circle
                key={seg.label}
                cx="70"
                cy="70"
                r={radius}
                fill="none"
                stroke={seg.color}
                strokeWidth="18"
                strokeDasharray={`${len} ${circumference}`}
                strokeDashoffset={dashOffset}
              />
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-display text-2xl font-bold text-[#172b45]">{total}</span>
          <span className="text-[10px] font-semibold uppercase tracking-wider text-[#718096]">
            Tests
          </span>
        </div>
      </div>

      <ul className="w-full space-y-2 text-xs">
        {segments.map((seg) => (
          <li key={seg.label} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-2 text-[#4a5a70]">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: seg.color }}
              />
              {seg.label}
            </span>
            <span className="font-semibold text-[#172b45]">
              {seg.count} ({Math.round((seg.count / total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Pictorial Reference Range Bar for a single extracted test */
function VisualRangeBar({ valueNum, refLow, refHigh, alertLevel }) {
  if (valueNum === null || valueNum === undefined || (refLow === null && refHigh === null)) {
    return null;
  }

  let displayMin = 0;
  let displayMax = 100;
  let greenStart = 25;
  let greenEnd = 75;

  if (refLow !== null && refHigh !== null && refHigh > refLow) {
    const span = refHigh - refLow;
    displayMin = refLow - span * 0.6;
    displayMax = refHigh + span * 0.6;
    greenStart = ((refLow - displayMin) / (displayMax - displayMin)) * 100;
    greenEnd = ((refHigh - displayMin) / (displayMax - displayMin)) * 100;
  } else if (refHigh !== null) {
    const upper = refHigh > 0 ? refHigh : 10;
    displayMin = 0;
    displayMax = upper * 1.6;
    greenStart = 0;
    greenEnd = (upper / displayMax) * 100;
  } else if (refLow !== null) {
    const lower = refLow > 0 ? refLow : 10;
    displayMin = 0;
    displayMax = lower * 2;
    greenStart = (lower / displayMax) * 100;
    greenEnd = 100;
  }

  const rawPct = ((valueNum - displayMin) / (displayMax - displayMin)) * 100;
  const clampedPct = Math.max(3, Math.min(97, rawPct));
  const visual = getAlertVisual(alertLevel);

  return (
    <div className="mt-3">
      <div className="relative h-2.5 w-full rounded-full bg-amber-100 overflow-hidden">
        <div
          className="absolute top-0 bottom-0 bg-emerald-200/90"
          style={{ left: `${greenStart}%`, width: `${Math.max(0, greenEnd - greenStart)}%` }}
        />
        <span
          className={`absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white shadow-sm ${visual.marker}`}
          style={{ left: `${clampedPct}%` }}
          title={`Measured value: ${valueNum}`}
        />
      </div>
      <div className="mt-1 flex items-center justify-between text-[10.5px] text-[#718096]">
        <span>{refLow !== null ? `Low < ${refLow}` : "Lower"}</span>
        <span className="font-medium text-emerald-700">Report Normal Range</span>
        <span>{refHigh !== null ? `High > ${refHigh}` : "Higher"}</span>
      </div>
    </div>
  );
}

/** Normalized horizontal chart comparing actual values across all numeric ranged tests */
function ParameterOverviewChart({ results }) {
  const plottable = (results || []).filter(
    (r) => r.value_num !== null && (r.ref_low !== null || r.ref_high !== null)
  );
  if (plottable.length === 0) return null;

  return (
    <div className="space-y-3">
      {plottable.slice(0, 12).map((r) => {
        const v = getAlertVisual(r.alert_level);
        return (
          <div key={r.id}>
            <div className="flex items-center justify-between text-xs mb-1">
              <span className="truncate font-medium text-[#172b45] max-w-[60%]">
                {r.test_name}
              </span>
              <span className="text-[#4a5a70] font-semibold">
                {r.value_raw} {r.unit}
              </span>
            </div>
            <VisualRangeBar
              valueNum={r.value_num}
              refLow={r.ref_low}
              refHigh={r.ref_high}
              alertLevel={r.alert_level}
            />
            <span className={`sr-only`}>{v.label}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function MedicalReportsPage() {
  const fileInputRef = useRef(null);
  const [dragActive, setDragActive] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [activeStep, setActiveStep] = useState(0);
  const [error, setError] = useState("");
  const [wrongDocRedirect, setWrongDocRedirect] = useState("");

  const [activeReport, setActiveReport] = useState(null);
  const [savedReports, setSavedReports] = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [expandedIds, setExpandedIds] = useState({});
  const [showRawText, setShowRawText] = useState(false);

  // Optional inline correction state for uncertain extracted values ONLY
  const [editingResult, setEditingResult] = useState(null);
  const [editDraft, setEditDraft] = useState({ value_raw: "", unit: "", ref_text: "" });
  const [savingEdit, setSavingEdit] = useState(false);

  const loadReports = useCallback(async () => {
    setLoadingList(true);
    try {
      const data = await api.getReports();
      setSavedReports(data.reports || []);
    } catch (err) {
      setError(err.message || "Could not load saved medical reports.");
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const autoExpandAbnormal = (report) => {
    const next = {};
    (report?.results || []).forEach((r) => {
      if (r.alert_level !== "normal") next[r.id] = true;
    });
    setExpandedIds(next);
  };

  const processUploadedFile = async (file) => {
    if (!file) return;
    setError("");
    setWrongDocRedirect("");
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!ACCEPTED_EXT.includes(ext)) {
      setError("Unsupported file format. Please upload a PDF, JPG, JPEG, or PNG report.");
      return;
    }
    if (file.size > MAX_SIZE_BYTES) {
      setError("The uploaded file exceeds the 10 MB size limit.");
      return;
    }

    setProcessing(true);
    setActiveStep(0);
    setShowRawText(false);

    // Advance visual progress indicator cleanly during upload & extraction
    const timer = window.setInterval(() => {
      setActiveStep((prev) => (prev < PIPELINE_STEPS.length - 1 ? prev + 1 : prev));
    }, 380);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const data = await api.uploadAndAnalyzeReport(formData);
      setActiveStep(PIPELINE_STEPS.length - 1);
      setActiveReport(data.report);
      autoExpandAbnormal(data.report);
      await loadReports();
    } catch (err) {
      setError(err.message || "Could not process the uploaded medical report.");
      setWrongDocRedirect(err.data?.redirect_to || "");
    } finally {
      window.clearInterval(timer);
      setProcessing(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const openSavedReport = async (id) => {
    setError("");
    try {
      const data = await api.getReportById(id);
      setActiveReport(data.report);
      autoExpandAbnormal(data.report);
      setShowRawText(false);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err.message || "Could not open report.");
    }
  };

  const handleDeleteReport = async (id) => {
    setError("");
    try {
      await api.deleteReport(id);
      if (activeReport?.id === id) setActiveReport(null);
      await loadReports();
    } catch (err) {
      setError(err.message || "Could not delete report.");
    }
  };

  const startCorrection = (item) => {
    setEditingResult(item.id);
    setEditDraft({
      value_raw: item.value_raw === "—" ? "" : item.value_raw,
      unit: item.unit || "",
      ref_text: item.ref_text === "Not supplied" ? "" : item.ref_text,
    });
  };

  const saveCorrection = async (resultId) => {
    if (!activeReport) return;
    setSavingEdit(true);
    setError("");
    try {
      const data = await api.correctReportResult(activeReport.id, resultId, editDraft);
      setActiveReport(data.report);
      setEditingResult(null);
      await loadReports();
    } catch (err) {
      setError(err.message || "Could not re-analyze corrected value.");
    } finally {
      setSavingEdit(false);
    }
  };

  const summary = activeReport?.summary;

  return (
    <Layout
      title="Medical Reports"
      subtitle="Upload a PDF or image lab report for automatic extraction, health alerts, and visual analysis"
    >
      <div className="space-y-6">
        <DisclaimerBanner text="Medical Safety Notice: All results are extracted automatically from your uploaded report and compared strictly against the reference ranges printed in that report. MediAssist AI never invents values, diagnoses diseases, or prescribes treatments." />

        {/* 1. Automated Upload Dropzone (ONLY user input required) */}
        <section className="surface p-6 sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-lg font-bold text-[#172b45]">
                Upload Medical Report
              </h2>
              <p className="mt-0.5 text-xs text-[#718096]">
                Upload a digital PDF, scanned PDF, JPG, JPEG, or PNG report (max 10 MB). Analysis begins automatically.
              </p>
            </div>
          </div>

          {error && (
            <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700 space-y-2.5">
              <p>{error}</p>
              {wrongDocRedirect && (
                <div className="flex flex-wrap gap-2">
                  <Link
                    to={wrongDocRedirect}
                    className="inline-flex items-center rounded-lg bg-[#087fb9] px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-[#066ea0] transition-colors"
                  >
                    Go to Prescription Analysis
                  </Link>
                  <Link
                    to="/dashboard"
                    className="inline-flex items-center rounded-lg border border-red-200 bg-white px-3 py-1.5 text-[11px] font-semibold text-[#172b45] hover:bg-slate-50 transition-colors"
                  >
                    Return to Dashboard
                  </Link>
                </div>
              )}
            </div>
          )}

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              if (!processing) processUploadedFile(e.dataTransfer.files?.[0]);
            }}
            className={`mt-5 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
              dragActive
                ? "border-[#087fb9] bg-[#eaf4fb]"
                : "border-[#cfe1f1] bg-[#f8fbff] hover:border-[#087fb9]"
            }`}
          >
            {processing ? (
              /* 2. Live Processing Progress Indicator */
              <div className="w-full max-w-md space-y-4">
                <LoadingSpinner label="Analyzing your uploaded report automatically..." />
                <ul className="space-y-2 text-left text-xs">
                  {PIPELINE_STEPS.map((step, idx) => (
                    <li
                      key={step}
                      className={`flex items-center gap-2.5 ${
                        idx <= activeStep ? "text-[#087fb9] font-semibold" : "text-[#8c9db2]"
                      }`}
                    >
                      <CheckCircle2
                        className={`h-4 w-4 shrink-0 ${
                          idx < activeStep
                            ? "text-[#079d91]"
                            : idx === activeStep
                              ? "text-[#087fb9] animate-pulse"
                              : "text-slate-300"
                        }`}
                      />
                      <span>{step}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <>
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#eaf4fb] text-[#087fb9]">
                  <UploadCloud className="h-7 w-7" />
                </div>
                <p className="mt-4 font-display text-base font-bold text-[#172b45]">
                  Drag &amp; drop your medical report here
                </p>
                <p className="mt-1 max-w-md text-xs text-[#718096]">
                  No manual typing required. Digital PDFs are read directly; scanned PDFs and photos are processed automatically when OCR is available.
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  onChange={(e) => processUploadedFile(e.target.files?.[0])}
                  className="hidden"
                  id="medical-report-upload"
                />
                <label htmlFor="medical-report-upload" className="btn-primary mt-5">
                  <UploadCloud className="h-4 w-4" />
                  Browse Files
                </label>
                <p className="mt-3 text-[11px] text-[#8c9db2]">
                  Accepted: PDF, JPG, JPEG, PNG · Up to 10 MB
                </p>
              </>
            )}
          </div>
        </section>

        {/* Active Automated Report Analysis */}
        {activeReport && summary && (
          <div className="space-y-6">
            {/* 3. Extracted Report Details + Actions */}
            <section className="surface p-6">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#edf3f9] pb-4">
                <div>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#e7f6f4] px-2.5 py-0.5 text-[11px] font-semibold text-[#079d91]">
                    <FileText className="h-3.5 w-3.5" />
                    Automated Analysis Result
                  </span>
                  <h2 className="mt-2 font-display text-2xl font-bold text-[#172b45]">
                    {activeReport.title}
                  </h2>
                  <p className="mt-1 text-xs text-[#718096]">
                    {[
                      activeReport.original_filename,
                      formatBytes(activeReport.file_size_bytes),
                      activeReport.lab_name,
                      activeReport.report_date,
                      activeReport.patient_age ? `Age ${activeReport.patient_age}` : null,
                      activeReport.patient_sex,
                      activeReport.fasting_status && activeReport.fasting_status !== "unknown"
                        ? `Fasting: ${activeReport.fasting_status}`
                        : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>

                {/* 8 & 9. View Original + Download Analyzed Summary */}
                <div className="flex flex-wrap gap-2">
                  {activeReport.file_url && (
                    <a
                      href={activeReport.file_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn-secondary text-xs py-2"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      View Original
                    </a>
                  )}
                  {activeReport.results?.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        exportInfographicPng(
                          activeReport.title,
                          activeReport.report_date,
                          activeReport.results
                        )
                      }
                      className="btn-primary text-xs py-2"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download PNG Summary
                    </button>
                  )}
                  <a
                    href={activeReport.download_url}
                    className="btn-secondary text-xs py-2"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download TXT
                  </a>
                </div>
              </div>

              {/* Extraction status message */}
              {activeReport.extraction_message && (
                <div
                  className={`mt-4 flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs leading-relaxed ${
                    activeReport.extraction_status === "extracted"
                      ? "border-[#bde6e1] bg-[#e7f6f4] text-[#0b5c55]"
                      : "border-amber-200 bg-amber-50 text-amber-900"
                  }`}
                >
                  <Info className="mt-0.5 h-4 w-4 shrink-0" />
                  <p>{activeReport.extraction_message}</p>
                </div>
              )}

              {/* 4. Automatic Result Summary Cards */}
              <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <div className="rounded-xl bg-[#f4f8fc] p-3.5 border border-[#e4ecf4]">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-[#718096]">
                    Total Tests
                  </p>
                  <p className="mt-1 font-display text-2xl font-bold text-[#172b45]">
                    {summary.total_tests}
                  </p>
                </div>
                <div className="rounded-xl bg-emerald-50/70 p-3.5 border border-emerald-200">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">
                    Within Range
                  </p>
                  <p className="mt-1 font-display text-2xl font-bold text-emerald-700">
                    {summary.normal_count}
                  </p>
                </div>
                <div className="rounded-xl bg-amber-50/70 p-3.5 border border-amber-200">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-amber-800">
                    Above Range
                  </p>
                  <p className="mt-1 font-display text-2xl font-bold text-amber-700">
                    {summary.above_count}
                  </p>
                </div>
                <div className="rounded-xl bg-amber-50/70 p-3.5 border border-amber-200">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-amber-800">
                    Below Range
                  </p>
                  <p className="mt-1 font-display text-2xl font-bold text-amber-700">
                    {summary.below_count}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-100/80 p-3.5 border border-slate-200">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-[#4a5a70]">
                    Verify
                  </p>
                  <p className="mt-1 font-display text-2xl font-bold text-[#4a5a70]">
                    {summary.verification_count}
                  </p>
                </div>
                <div
                  className={`rounded-xl p-3.5 border ${
                    summary.critical_count > 0
                      ? "bg-red-50 border-red-300"
                      : "bg-[#f4f8fc] border-[#e4ecf4]"
                  }`}
                >
                  <p
                    className={`text-[11px] font-semibold uppercase tracking-wide ${
                      summary.critical_count > 0 ? "text-red-700" : "text-[#718096]"
                    }`}
                  >
                    Critical
                  </p>
                  <p
                    className={`mt-1 font-display text-2xl font-bold ${
                      summary.critical_count > 0 ? "text-red-700" : "text-[#172b45]"
                    }`}
                  >
                    {summary.critical_count}
                  </p>
                </div>
              </div>

              {/* 5. Important Warnings */}
              {summary.total_tests > 0 && (
                <div className="mt-5 rounded-xl border border-[#e4ecf4] bg-[#f8fbff] p-4">
                  <h3 className="font-display text-sm font-bold text-[#172b45]">
                    Important Findings
                  </h3>
                  {summary.important_findings?.length ? (
                    <ul className="mt-2.5 space-y-2">
                      {summary.important_findings.map((finding, idx) => {
                        const v = getAlertVisual(finding.alert_level);
                        const Icon = v.icon;
                        return (
                          <li
                            key={`${finding.test_name}-${idx}`}
                            className="flex items-start gap-2.5 text-sm text-[#334155]"
                          >
                            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${v.iconColor}`} />
                            <span>{finding.summary}</span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <p className="mt-1.5 text-sm text-emerald-700">
                      All extracted test results fall within their supplied reference ranges.
                    </p>
                  )}
                </div>
              )}

              {/* Optional toggle to inspect raw extracted text */}
              {activeReport.raw_extracted_text && (
                <div className="mt-4">
                  <button
                    type="button"
                    onClick={() => setShowRawText((p) => !p)}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#087fb9] hover:text-[#066a9b] cursor-pointer"
                  >
                    {showRawText ? "Hide" : "View"} Raw Extracted Document Text
                    {showRawText ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </button>
                  {showRawText && (
                    <pre className="mt-2 max-h-52 overflow-auto rounded-xl border border-[#e4ecf4] bg-[#f4f8fc] p-3 text-xs text-[#334155] whitespace-pre-wrap">
                      {activeReport.raw_extracted_text}
                    </pre>
                  )}
                </div>
              )}
            </section>

            {/* 6. Pictorial Representation (NO human body visualization) */}
            {summary.total_tests > 0 && (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <section className="surface p-6 lg:col-span-5">
                  <h3 className="font-display text-base font-bold text-[#172b45]">
                    Overall Result Breakdown
                  </h3>
                  <p className="mt-0.5 text-xs text-[#718096]">
                    Distribution calculated from your uploaded report
                  </p>
                  <div className="mt-5">
                    <BreakdownDonutChart summary={summary} />
                  </div>
                </section>

                <section className="surface p-6 lg:col-span-7">
                  <h3 className="font-display text-base font-bold text-[#172b45]">
                    Visual Reference-Range Comparison
                  </h3>
                  <p className="mt-0.5 text-xs text-[#718096]">
                    Each marker shows your extracted value relative to the report&apos;s normal zone
                  </p>
                  <div className="mt-4 max-h-72 overflow-y-auto pr-1">
                    <ParameterOverviewChart results={activeReport.results} />
                  </div>
                </section>
              </div>
            )}

            {/* 6b. Visual Test Result Charts (3-zone horizontal bars + PNG export) */}
            <VisualTestResultCharts
              reportTitle={activeReport.title}
              reportDate={activeReport.report_date}
              results={activeReport.results}
            />

            {/* 6c. AI Medical Report Summary, Related Parameter Insights & Category Grouping */}
            <AiReportSummaryCard aiSummary={activeReport.ai_summary} />

            <RelationshipsPanel relationships={activeReport.relationships} />

            <CategoryAccordion categories={activeReport.categories} />

            {/* 7. Detailed Extracted Results + Safe Explanations + Optional Correction */}
            {activeReport.results?.length > 0 && (
              <section className="space-y-3">
                <h3 className="font-display text-base font-bold text-[#172b45]">
                  Extracted Test Results &amp; Safe Guidance
                </h3>
                {activeReport.results.map((item) => {
                  const visual = getAlertVisual(item.alert_level);
                  const Icon = visual.icon;
                  const isExpanded = Boolean(expandedIds[item.id]);
                  const isEditing = editingResult === item.id;
                  const g = item.guidance || {};

                  return (
                    <article
                      key={item.id}
                      className={`rounded-2xl border ${visual.border} ${visual.bg} p-5`}
                    >
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="flex items-start gap-3">
                          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white border border-[#e4ecf4] shadow-xs">
                            <Icon className={`h-5 w-5 ${visual.iconColor}`} />
                          </div>
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <h4 className="font-display text-base font-bold text-[#172b45]">
                                {item.test_name}
                              </h4>
                              <span
                                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10.5px] font-bold ring-1 ${visual.badge}`}
                              >
                                {item.direction === "above" && <ArrowUp className="h-3 w-3" />}
                                {item.direction === "below" && <ArrowDown className="h-3 w-3" />}
                                {visual.label}
                              </span>
                              {item.lab_flag && (
                                <span className="rounded-full bg-white px-2 py-0.5 text-[10.5px] font-semibold text-[#4a5a70] ring-1 ring-[#dce7f2]">
                                  Lab Flag: {item.lab_flag}
                                </span>
                              )}
                              {item.confidence === "low" && (
                                <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10.5px] font-semibold text-amber-800">
                                  Low Confidence · Review
                                </span>
                              )}
                            </div>

                            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-[#334155]">
                              <span>
                                Extracted value:{" "}
                                <strong className="text-[#172b45]">
                                  {item.value_raw} {item.unit}
                                </strong>
                              </span>
                              <span className="text-[#718096]">
                                · Reference range:{" "}
                                {item.ref_text &&
                                !["not supplied", "reference range not supplied", "reference range unavailable"].includes(
                                  item.ref_text.toLowerCase()
                                )
                                  ? `${item.ref_text}${item.unit ? ` ${item.unit}` : ""}`
                                  : "Reference range unavailable"}
                              </span>
                              {item.ref_source === "reference_database" && (
                                <span
                                  title={item.ref_source_detail || "Local medical reference database"}
                                  className="rounded-full bg-[#E8F7F4] px-2 py-0.5 text-[10px] font-semibold text-[#115E59] ring-1 ring-[#0D9488]/20"
                                >
                                  Medical Reference Database
                                </span>
                              )}
                              {item.ref_source === "uploaded_report" && (
                                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-[#64748b]">
                                  Uploaded Report
                                </span>
                              )}
                            </p>
                            {g.normal_message && (
                              <p className="mt-1 text-xs font-medium text-emerald-700">
                                {g.normal_message}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex shrink-0 flex-wrap gap-2">
                          {(item.needs_verification || item.confidence === "low") && (
                            <button
                              type="button"
                              onClick={() => startCorrection(item)}
                              className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-xs font-semibold text-[#4a5a70] ring-1 ring-[#dce7f2] hover:bg-[#f4f8fc] cursor-pointer"
                            >
                              <Pencil className="h-3 w-3" />
                              Correct
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedIds((prev) => ({
                                ...prev,
                                [item.id]: !prev[item.id],
                              }))
                            }
                            className="inline-flex items-center gap-1 rounded-lg bg-white px-3 py-1.5 text-xs font-semibold text-[#087fb9] ring-1 ring-[#dce7f2] hover:bg-[#eaf4fb] cursor-pointer"
                          >
                            {isExpanded ? "Hide Guidance" : "What Should You Do?"}
                            {isExpanded ? (
                              <ChevronUp className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronDown className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </div>
                      </div>

                      {/* Optional inline correction ONLY when user clicks Correct on an uncertain row */}
                      {isEditing && (
                        <div className="mt-4 rounded-xl border border-[#dce7f2] bg-white p-3.5">
                          <div className="mb-2 flex items-center justify-between text-xs font-semibold text-[#172b45]">
                            <span>Correct uncertain extracted value</span>
                            <button
                              type="button"
                              onClick={() => setEditingResult(null)}
                              className="text-[#718096] hover:text-[#172b45] cursor-pointer"
                            >
                              <X className="h-4 w-4" />
                            </button>
                          </div>
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                            <input
                              type="text"
                              placeholder="Value"
                              value={editDraft.value_raw}
                              onChange={(e) =>
                                setEditDraft((d) => ({ ...d, value_raw: e.target.value }))
                              }
                              className="h-9 rounded-lg border border-[#dce7f2] bg-[#f4f8fc] px-3 text-xs"
                            />
                            <input
                              type="text"
                              placeholder="Unit"
                              value={editDraft.unit}
                              onChange={(e) =>
                                setEditDraft((d) => ({ ...d, unit: e.target.value }))
                              }
                              className="h-9 rounded-lg border border-[#dce7f2] bg-[#f4f8fc] px-3 text-xs"
                            />
                            <input
                              type="text"
                              placeholder="Ref range"
                              value={editDraft.ref_text}
                              onChange={(e) =>
                                setEditDraft((d) => ({ ...d, ref_text: e.target.value }))
                              }
                              className="h-9 rounded-lg border border-[#dce7f2] bg-[#f4f8fc] px-3 text-xs"
                            />
                            <button
                              type="button"
                              disabled={savingEdit}
                              onClick={() => saveCorrection(item.id)}
                              className="btn-primary h-9 text-xs"
                            >
                              {savingEdit ? "Updating..." : "Re-Analyze"}
                            </button>
                          </div>
                        </div>
                      )}

                      <VisualRangeBar
                        valueNum={item.value_num}
                        refLow={item.ref_low}
                        refHigh={item.ref_high}
                        alertLevel={item.alert_level}
                      />

                      {isExpanded && (
                        <div className="mt-4 rounded-xl border border-[#e4ecf4] bg-white p-4 sm:p-5 space-y-4 text-sm">
                          <h5 className="font-display text-sm font-bold text-[#172b45]">
                            What Should You Do?
                          </h5>
                          {g.what_happened && (
                            <div>
                              <p className="text-xs font-bold uppercase tracking-wider text-[#087fb9]">
                                A. What happened?
                              </p>
                              <p className="mt-1 text-[#334155]">{g.what_happened}</p>
                            </div>
                          )}
                          <div>
                            <p className="text-xs font-bold uppercase tracking-wider text-[#079d91]">
                              B. What does it mean?
                            </p>
                            <p className="mt-1 text-[#334155]">{g.what_it_means}</p>
                          </div>
                          {g.possible_reasons?.length > 0 && (
                            <div>
                              <p className="text-xs font-bold uppercase tracking-wider text-amber-700">
                                C. Possible reasons (possibilities, not diagnoses)
                              </p>
                              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[#4a5a70]">
                                {g.possible_reasons.map((r) => (
                                  <li key={r}>{r}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                          {g.what_you_can_do?.length > 0 && (
                            <div>
                              <p className="text-xs font-bold uppercase tracking-wider text-[#087fb9]">
                                D. What can you do?
                              </p>
                              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[#334155]">
                                {g.what_you_can_do.map((a) => (
                                  <li key={a}>{a}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                          <div
                            className={`rounded-xl p-3.5 text-xs leading-relaxed ${
                              item.alert_level === "critical"
                                ? "border border-red-300 bg-red-50 text-red-900 font-medium"
                                : "border border-[#e4ecf4] bg-[#f8fbff] text-[#334155]"
                            }`}
                          >
                            <p className="text-[11px] font-bold uppercase tracking-wider mb-1">
                              E. When should you seek medical help?
                            </p>
                            <p>{g.when_to_seek_help}</p>
                          </div>
                          {g.context_notes?.length > 0 && (
                            <div className="rounded-lg bg-[#f4f8fc] px-3 py-2 text-[11.5px] text-[#4a5a70]">
                              <strong className="text-[#172b45]">Context note:</strong>{" "}
                              {g.context_notes.join(" ")}
                            </div>
                          )}
                          <p className="text-[11px] text-[#8c9db2] border-t border-[#edf3f9] pt-2">
                            {g.educational_note} · <span>{g.source_note}</span>
                          </p>
                        </div>
                      )}
                    </article>
                  );
                })}
              </section>
            )}
          </div>
        )}

        {/* Report Comparison & Health Trends */}
        <ReportComparisonPanel reports={savedReports} currentReportId={activeReport?.id} />

        {/* Saved Medical Reports History */}
        <section className="surface overflow-hidden">
          <div className="border-b border-[#edf3f9] px-6 py-4">
            <h3 className="font-display text-base font-bold text-[#172b45]">
              Saved Medical Reports ({savedReports.length})
            </h3>
            <p className="text-xs text-[#718096]">
              Previously uploaded reports stored privately in your account
            </p>
          </div>

          {loadingList ? (
            <LoadingSpinner label="Loading saved reports..." />
          ) : savedReports.length === 0 ? (
            <div className="px-6 py-10 text-center text-sm text-[#718096]">
              No medical reports uploaded yet. Upload a PDF or image report above to begin automatic analysis.
            </div>
          ) : (
            <ul className="divide-y divide-[#edf3f9]">
              {savedReports.map((rep) => (
                <li
                  key={rep.id}
                  className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center sm:justify-between hover:bg-[#f8fbff]"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#172b45]">{rep.title}</p>
                    <p className="text-xs text-[#718096]">
                      {formatDate(rep.created_at)}
                      {rep.original_filename ? ` · ${rep.original_filename}` : ""}
                      {` · ${rep.summary.total_tests} tests`}
                      {rep.summary.critical_count > 0 && (
                        <span className="ml-2 font-semibold text-red-600">
                          · {rep.summary.critical_count} critical
                        </span>
                      )}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openSavedReport(rep.id)}
                      className="btn-secondary py-1.5 px-3 text-xs"
                    >
                      Open Analysis
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteReport(rep.id)}
                      className="rounded-lg p-2 text-[#718096] hover:bg-red-50 hover:text-red-600 cursor-pointer"
                      aria-label={`Delete ${rep.title}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </Layout>
  );
}
