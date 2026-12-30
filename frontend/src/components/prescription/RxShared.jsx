import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  Building2,
  Calendar,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  ExternalLink,
  FileCheck2,
  FileText,
  Globe,
  HelpCircle,
  Loader2,
  Pencil,
  PenTool,
  Phone,
  Pill,
  RefreshCw,
  ShieldAlert,
  Stethoscope,
  Trash2,
  User,
  X,
  XCircle,
} from "lucide-react";
import MedicineVisual from "./MedicineVisual.jsx";

export const NOT_CLEAR = "Not clearly recognized";

export function formatRxDate(ts) {
  if (!ts) return "";
  const iso = ts.includes("T") ? ts : `${ts.replace(" ", "T")}Z`;
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ts
    : d.toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function RxToast({ toast, onDismiss }) {
  if (!toast) return null;
  const isErr = toast.type === "error";
  return (
    <div
      role="status"
      aria-live="polite"
      className={`fixed bottom-5 right-5 z-50 flex max-w-sm items-start gap-3 rounded-2xl border px-4 py-3 text-xs font-medium shadow-xl transition-all ${
        isErr
          ? "border-red-200 bg-red-50 text-[#DC2626]"
          : "border-[#0D9488]/30 bg-white text-[#172B3A]"
      }`}
    >
      {isErr ? (
        <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" />
      ) : (
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#0D9488]" />
      )}
      <span className="flex-1 leading-relaxed">{toast.message}</span>
      <button
        type="button"
        onClick={onDismiss}
        className="rounded-md p-0.5 text-[#718096] hover:bg-black/5 cursor-pointer"
        aria-label="Dismiss notification"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function RxBreadcrumbs({ activeType = "digital" }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs text-[#718096]">
        <Link to="/dashboard" className="inline-flex items-center gap-1 font-medium hover:text-[#0D9488] transition-colors">
          <ArrowLeft className="h-3.5 w-3.5" /> Dashboard
        </Link>
        <ChevronRight className="h-3.5 w-3.5 opacity-60" />
        <span>Prescriptions</span>
        <ChevronRight className="h-3.5 w-3.5 opacity-60" />
        <span className="font-semibold text-[#172B3A]">
          {activeType === "handwritten" ? "Handwritten Prescription" : "Digital Prescription"}
        </span>
      </nav>

      <div className="inline-flex rounded-2xl border border-[#dce7ef] bg-white p-1 shadow-xs self-start">
        <Link
          to="/prescriptions/digital"
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-all ${
            activeType === "digital"
              ? "bg-gradient-to-r from-[#0D9488] to-[#115E59] text-white shadow-sm"
              : "text-[#4a5a70] hover:bg-[#E8F7F4] hover:text-[#115E59]"
          }`}
        >
          <FileCheck2 className="h-3.5 w-3.5" /> Digital Prescription
        </Link>
        <Link
          to="/prescriptions/handwritten"
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-all ${
            activeType === "handwritten"
              ? "bg-gradient-to-r from-[#0D9488] to-[#115E59] text-white shadow-sm"
              : "text-[#4a5a70] hover:bg-[#E8F7F4] hover:text-[#115E59]"
          }`}
        >
          <PenTool className="h-3.5 w-3.5" /> Handwritten Prescription
        </Link>
      </div>
    </div>
  );
}

const PROCESSING_STAGES = [
  "Document uploaded",
  "Image preprocessing",
  "Text recognition",
  "Medicine extraction",
  "Medicine database matching",
  "Verification ready",
];

export function RxProcessingStepper({ currentStep = -1, completed = false }) {
  return (
    <div className="rounded-2xl border border-[#dce7ef] bg-[#F4F8FB] p-4 sm:p-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {PROCESSING_STAGES.map((label, idx) => {
          const isDone = completed || idx < currentStep;
          const isActive = !completed && idx === currentStep;
          return (
            <div key={label} className="flex items-center gap-2">
              <div
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold transition-all ${
                  isDone
                    ? "bg-[#0D9488] text-white shadow-xs"
                    : isActive
                    ? "bg-[#E8F7F4] text-[#0D9488] ring-2 ring-[#0D9488]"
                    : "bg-white text-[#94a3b8] ring-1 ring-[#dce7ef]"
                }`}
              >
                {isDone ? (
                  <Check className="h-3.5 w-3.5" />
                ) : isActive ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  idx + 1
                )}
              </div>
              <span
                className={`text-[11px] leading-tight ${
                  isDone || isActive ? "font-semibold text-[#172B3A]" : "text-[#718096]"
                }`}
              >
                {label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function RxOverviewHeader({ rx, typeLabel = "Digital Prescription", readyCount = 0, reviewCount = 0, totalMeds = 0 }) {
  const rxDate = rx?.sections?.patient?.prescription_date || rx?.prescription_date;
  const allReady = totalMeds > 0 && reviewCount === 0;

  return (
    <div className="relative overflow-hidden rounded-[20px] border border-[#cde6e3] bg-white p-6 shadow-[0_8px_30px_-14px_rgba(13,148,136,0.18)]">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-gradient-to-r from-[#0D9488] via-[#14b8a6] to-[#115E59]" />
      <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-4 min-w-0">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0D9488] to-[#115E59] text-white shadow-md shadow-[#0D9488]/25">
            <FileText className="h-7 w-7" />
          </div>
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-xl font-bold tracking-tight text-[#172B3A] sm:text-2xl">
                Prescription Overview
              </h2>
              <span className="rounded-full bg-[#E8F7F4] px-2.5 py-0.5 text-[11px] font-semibold text-[#115E59] ring-1 ring-[#0D9488]/20">
                {typeLabel}
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${
                  allReady
                    ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                    : "bg-amber-50 text-amber-800 ring-amber-200"
                }`}
              >
                {totalMeds === 0
                  ? "No medicines found"
                  : allReady
                  ? `${readyCount} AI-recognized`
                  : `${readyCount} AI-recognized · ${reviewCount} need attention`}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#718096]">
              <span className="truncate font-medium text-[#334155]">{rx.original_filename}</span>
              {rxDate && (
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5 text-[#0D9488]" /> Prescription Date: <strong className="text-[#172B3A]">{rxDate}</strong>
                </span>
              )}
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-[#718096]" /> Uploaded {formatRxDate(rx.uploaded_at)}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap shrink-0 gap-2.5">
          <a
            href={rx.image_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 rounded-xl border border-[#d4e1ec] bg-white px-4 py-2.5 text-xs font-semibold text-[#172B3A] shadow-xs transition-all hover:border-[#0D9488] hover:text-[#115E59]"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Open Original
          </a>
          {readyCount > 0 && (
            <Link
              to="/planned/drug-interactions"
              state={{
                verifiedMedicines: (rx.medicines || [])
                  .filter((m) => m.verified || m.confidence_label === "high")
                  .map((m) => m.matched_medicine_name || m.medicine_name),
              }}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-4 py-2.5 text-xs font-semibold text-white shadow-sm shadow-[#0D9488]/30 transition-all hover:opacity-95"
            >
              <ShieldAlert className="h-3.5 w-3.5" /> Check Interactions ({readyCount})
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}

export function RxInfoCards({ doctor = {}, patient = {}, hospital = {}, fallbackDoctor = "", fallbackPatient = "", fallbackDate = "" }) {
  const [editingDoc, setEditingDoc] = useState(false);
  const [docDraft, setDocDraft] = useState({
    name: doctor.name || fallbackDoctor || "",
    qualifications: doctor.qualifications || "",
    specialization: doctor.specialization || "",
    registration_number: doctor.registration_number || "",
  });

  const phoneDigits = (hospital.contact || "").replace(/[^\d+]/g, "");
  const hasValidPhone = phoneDigits.replace(/\D/g, "").length >= 7;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      {/* Doctor Card */}
      <article className="group relative flex flex-col justify-between overflow-hidden rounded-[20px] border border-[#dceae8] bg-gradient-to-br from-white via-white to-[#E8F7F4]/60 p-5 shadow-[0_6px_24px_-14px_rgba(17,94,89,0.22)] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_28px_-14px_rgba(13,148,136,0.28)]">
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#E8F7F4] text-[#0D9488] ring-1 ring-[#0D9488]/20">
                <Stethoscope className="h-5 w-5" />
              </div>
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-wider text-[#0D9488]">Doctor Information</p>
                <h3 className="font-display text-base font-bold text-[#172B3A]">
                  {docDraft.name || NOT_CLEAR}
                </h3>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setEditingDoc((v) => !v)}
              className="rounded-lg p-1.5 text-[#718096] hover:bg-[#E8F7F4] hover:text-[#115E59] cursor-pointer"
              aria-label="Edit doctor display"
            >
              {editingDoc ? <X className="h-3.5 w-3.5" /> : <Pencil className="h-3.5 w-3.5" />}
            </button>
          </div>

          {editingDoc ? (
            <div className="space-y-2 text-xs">
              <input className="h-8 w-full rounded-lg border border-[#d4e1ec] bg-white px-2.5" placeholder="Doctor name" value={docDraft.name} onChange={(e) => setDocDraft((d) => ({ ...d, name: e.target.value }))} />
              <input className="h-8 w-full rounded-lg border border-[#d4e1ec] bg-white px-2.5" placeholder="Qualifications" value={docDraft.qualifications} onChange={(e) => setDocDraft((d) => ({ ...d, qualifications: e.target.value }))} />
              <input className="h-8 w-full rounded-lg border border-[#d4e1ec] bg-white px-2.5" placeholder="Specialization" value={docDraft.specialization} onChange={(e) => setDocDraft((d) => ({ ...d, specialization: e.target.value }))} />
              <input className="h-8 w-full rounded-lg border border-[#d4e1ec] bg-white px-2.5" placeholder="Registration number" value={docDraft.registration_number} onChange={(e) => setDocDraft((d) => ({ ...d, registration_number: e.target.value }))} />
              <button type="button" onClick={() => setEditingDoc(false)} className="w-full rounded-lg bg-[#0D9488] py-1.5 text-[11px] font-semibold text-white cursor-pointer">
                Done
              </button>
            </div>
          ) : (
            <dl className="space-y-2 text-xs">
              <div className="flex justify-between gap-3 border-b border-[#e8f0f2] pb-1.5">
                <dt className="text-[#718096]">Qualifications</dt>
                <dd className="text-right font-medium text-[#172B3A]">{docDraft.qualifications || NOT_CLEAR}</dd>
              </div>
              <div className="flex justify-between gap-3 border-b border-[#e8f0f2] pb-1.5">
                <dt className="text-[#718096]">Specialization</dt>
                <dd className="text-right font-medium text-[#172B3A]">{docDraft.specialization || NOT_CLEAR}</dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-[#718096]">Reg. Number</dt>
                <dd className="text-right font-mono font-semibold text-[#115E59]">{docDraft.registration_number || NOT_CLEAR}</dd>
              </div>
            </dl>
          )}
        </div>
      </article>

      {/* Patient Card */}
      <article className="group relative flex flex-col justify-between overflow-hidden rounded-[20px] border border-[#dce8f5] bg-gradient-to-br from-white via-white to-[#EDF5FC] p-5 shadow-[0_6px_24px_-14px_rgba(23,43,58,0.16)] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_28px_-14px_rgba(8,127,185,0.22)]">
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#EDF5FC] text-[#087fb9] ring-1 ring-[#087fb9]/20">
              <User className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[10.5px] font-bold uppercase tracking-wider text-[#087fb9]">Patient Information</p>
              <h3 className="font-display text-base font-bold text-[#172B3A]">
                {patient.name || fallbackPatient || NOT_CLEAR}
              </h3>
            </div>
          </div>

          <dl className="space-y-2 text-xs">
            <div className="flex justify-between gap-3 border-b border-[#e8eff6] pb-1.5">
              <dt className="text-[#718096]">Age / Gender</dt>
              <dd className="text-right font-medium text-[#172B3A]">
                {[patient.age, patient.gender].filter(Boolean).join(" · ") || NOT_CLEAR}
              </dd>
            </div>
            <div className="flex justify-between gap-3 border-b border-[#e8eff6] pb-1.5">
              <dt className="text-[#718096]">Prescription Date</dt>
              <dd className="text-right font-medium text-[#172B3A]">{patient.prescription_date || fallbackDate || NOT_CLEAR}</dd>
            </div>
            <div className="flex justify-between gap-3 border-b border-[#e8eff6] pb-1.5">
              <dt className="text-[#718096]">Patient ID</dt>
              <dd className="text-right font-mono font-medium text-[#172B3A]">{patient.patient_id || "—"}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-[#718096]">Prescription ID</dt>
              <dd className="text-right font-mono font-medium text-[#172B3A]">{patient.prescription_id || "—"}</dd>
            </div>
          </dl>
        </div>
      </article>

      {/* Hospital Card */}
      <article className="group relative flex flex-col justify-between overflow-hidden rounded-[20px] border border-[#e3e9f0] bg-gradient-to-br from-white via-white to-[#F4F8FB] p-5 shadow-[0_6px_24px_-14px_rgba(23,43,58,0.14)] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_28px_-14px_rgba(23,43,58,0.2)]">
        <div className="space-y-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#f1f5f9] text-[#334155] ring-1 ring-[#cbd5e1]">
              <Building2 className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[10.5px] font-bold uppercase tracking-wider text-[#475569]">Hospital / Clinic</p>
              <h3 className="font-display text-base font-bold text-[#172B3A]">
                {hospital.name || NOT_CLEAR}
              </h3>
            </div>
          </div>

          <dl className="space-y-2 text-xs">
            <div className="flex justify-between gap-3 border-b border-[#e9eef3] pb-1.5">
              <dt className="text-[#718096]">Address / City</dt>
              <dd className="text-right font-medium text-[#172B3A]">
                {(hospital.details || []).join(", ") || NOT_CLEAR}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-[#718096]">Contact</dt>
              <dd className="text-right">
                {hasValidPhone ? (
                  <a
                    href={`tel:${phoneDigits}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#E8F7F4] px-2.5 py-1 font-mono text-[11px] font-semibold text-[#115E59] hover:bg-[#0D9488] hover:text-white transition-colors"
                  >
                    <Phone className="h-3 w-3" /> {hospital.contact}
                  </a>
                ) : (
                  <span className="font-medium text-[#172B3A]">{hospital.contact || NOT_CLEAR}</span>
                )}
              </dd>
            </div>
          </dl>
        </div>
      </article>
    </div>
  );
}

function getMedStatus(med) {
  if (med.verified) {
    return {
      key: "ai",
      label: "User-edited & confirmed",
      pill: "bg-emerald-50 text-emerald-700 ring-emerald-200",
      accent: "bg-emerald-500",
      border: "border-emerald-200",
      icon: CheckCircle2,
    };
  }
  if (med.confidence_label === "high") {
    return {
      key: "ai",
      label: "AI-recognized",
      pill: "bg-[#E8F7F4] text-[#115E59] ring-[#0D9488]/30",
      accent: "bg-[#0D9488]",
      border: "border-[#cde6e3]",
      icon: CheckCircle2,
    };
  }
  if (med.confidence_label === "low" || med.confidence_label === "unrecognized") {
    return {
      key: "low",
      label: "Unable to recognize",
      pill: "bg-red-50 text-[#DC2626] ring-red-200",
      accent: "bg-[#DC2626]",
      border: "border-red-200",
      icon: XCircle,
    };
  }
  return {
    key: "review",
    label: "Needs review",
    pill: "bg-amber-50 text-amber-800 ring-[#F59E0B]/40",
    accent: "bg-[#F59E0B]",
    border: "border-amber-200",
    icon: HelpCircle,
  };
}

export function RxMedicineCard({
  med,
  isEditing,
  draft,
  setDraft,
  savingEdit,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
  onToggleVerify,
  onDelete,
  onApplySuggestion,
  onLookupOnline,
  onConfirmCandidate,
  lookingUpOnline = false,
}) {
  const [confirmDelete, setConfirmDelete] = useState(false);
  const status = getMedStatus(med);
  const StatusIcon = status.icon;
  const isLow = status.key === "low";
  const olStatus = med.online_lookup?.status || "";
  const onlineBadge =
    olStatus === "identified"
      ? { label: "Medicine identified", cls: "bg-[#EDF5FC] text-[#087fb9] ring-[#087fb9]/25" }
      : olStatus === "user_confirmed"
      ? { label: "Online confirmed", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" }
      : olStatus === "ambiguous"
      ? { label: "Multiple matches", cls: "bg-amber-50 text-amber-800 ring-[#F59E0B]/40" }
      : olStatus === "api_unavailable"
      ? { label: "Lookup failed", cls: "bg-red-50 text-[#DC2626] ring-red-200" }
      : olStatus === "not_found"
      ? { label: "Not identified", cls: "bg-slate-100 text-slate-600 ring-slate-200" }
      : { label: "Not yet searched", cls: "bg-slate-50 text-slate-500 ring-slate-200" };

  return (
    <article
      className={`relative flex flex-col justify-between overflow-hidden rounded-[20px] border bg-white p-5 shadow-[0_6px_22px_-14px_rgba(23,43,58,0.16)] transition-all hover:shadow-[0_12px_28px_-14px_rgba(13,148,136,0.22)] ${status.border}`}
    >
      <div className={`pointer-events-none absolute inset-x-0 top-0 h-1 ${status.accent}`} />

      <div className="space-y-4">
        {/* Card Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-start gap-3 min-w-0">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#E8F7F4] text-[#0D9488]">
              <Pill className="h-5 w-5" />
            </div>
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold ring-1 ${status.pill}`}>
                  <StatusIcon className="h-3 w-3" /> {status.label}
                </span>
                <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10.5px] font-semibold ring-1 ${onlineBadge.cls}`}>
                  <Globe className="h-3 w-3" /> {onlineBadge.label}
                </span>
                {med.route && (
                  <span className="rounded-full bg-[#EDF5FC] px-2 py-0.5 text-[10.5px] font-medium text-[#087fb9]">
                    {med.route}
                  </span>
                )}
              </div>
              <h4 className="font-display text-base font-bold text-[#172B3A] leading-snug">
                {med.medicine_name}
              </h4>
              {med.matched_medicine_name && med.matched_medicine_name !== med.medicine_name && (
                <p className="text-[11px] font-medium text-[#0D9488]">
                  DB match: {med.matched_medicine_name}
                </p>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={() => onStartEdit(med)}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-[#4a5a70] hover:bg-[#EDF5FC] hover:text-[#087fb9] cursor-pointer"
              aria-label="Edit medicine"
            >
              <Pencil className="h-3.5 w-3.5" /> Edit
            </button>
            {onDelete && (
              confirmDelete ? (
                <div className="flex items-center gap-1 rounded-lg bg-red-50 px-1.5 py-0.5 ring-1 ring-red-200">
                  <button
                    type="button"
                    onClick={() => { setConfirmDelete(false); onDelete(med.id); }}
                    className="text-[10.5px] font-bold text-[#DC2626] cursor-pointer"
                  >
                    Yes
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(false)}
                    className="text-[10.5px] font-medium text-[#64748b] cursor-pointer"
                  >
                    No
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmDelete(true)}
                  className="rounded-lg p-1.5 text-[#718096] hover:bg-red-50 hover:text-[#DC2626] cursor-pointer"
                  aria-label="Delete medicine"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )
            )}
          </div>
        </div>

        {/* Universal Medicine Visual (every medicine card gets actual image or 3D dosage fallback) */}
        {!isEditing && (
          <MedicineVisual
            productImage={med.online_lookup?.product_image}
            match={med.online_lookup?.match}
            med={med}
            medicineName={med.medicine_name}
          />
        )}

        {/* Body */}
        {isEditing ? (
          <div className="grid grid-cols-2 gap-2 text-xs">
            <input className="col-span-2 h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Medicine name" value={draft.medicine_name} onChange={(e) => setDraft((d) => ({ ...d, medicine_name: e.target.value }))} />
            <input className="h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Strength" value={draft.strength} onChange={(e) => setDraft((d) => ({ ...d, strength: e.target.value }))} />
            <input className="h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Dosage / Qty" value={draft.dosage} onChange={(e) => setDraft((d) => ({ ...d, dosage: e.target.value }))} />
            <input className="h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Frequency" value={draft.frequency} onChange={(e) => setDraft((d) => ({ ...d, frequency: e.target.value }))} />
            <input className="h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Duration" value={draft.duration} onChange={(e) => setDraft((d) => ({ ...d, duration: e.target.value }))} />
            <input className="col-span-2 h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3" placeholder="Instructions" value={draft.instructions} onChange={(e) => setDraft((d) => ({ ...d, instructions: e.target.value }))} />
            <div className="col-span-2 flex gap-2 pt-1">
              <button type="button" disabled={savingEdit} onClick={() => onSaveEdit(med.id)} className="flex-1 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] py-2 text-xs font-semibold text-white cursor-pointer">
                Save &amp; Verify
              </button>
              <button type="button" onClick={onCancelEdit} className="rounded-xl border border-[#d4e1ec] bg-white px-4 py-2 text-xs font-semibold text-[#4a5a70] cursor-pointer">
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-[#e6eef5] bg-[#F8FBFE] px-3 py-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#718096]">Strength</p>
                <p className={`mt-1 text-[13px] font-semibold leading-snug ${med.strength ? "text-[#172B3A]" : "text-[#94a3b8] italic font-normal text-xs"}`}>
                  {med.strength || NOT_CLEAR}
                </p>
              </div>
              <div className="rounded-xl border border-[#e6eef5] bg-[#F8FBFE] px-3 py-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#718096]">Quantity</p>
                <p className={`mt-1 text-[13px] font-semibold leading-snug ${med.dosage ? "text-[#172B3A]" : "text-[#94a3b8] italic font-normal text-xs"}`}>
                  {med.dosage || NOT_CLEAR}
                </p>
              </div>
              <div className="rounded-xl border border-[#e6eef5] bg-[#F8FBFE] px-3 py-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#718096]">Frequency</p>
                <p className={`mt-1 text-[13px] font-semibold leading-snug ${med.frequency ? "text-[#087fb9]" : "text-[#94a3b8] italic font-normal text-xs"}`}>
                  {med.frequency || NOT_CLEAR}
                </p>
              </div>
              <div className={`rounded-xl border px-3 py-2.5 ${med.duration ? "border-[#0D9488]/30 bg-[#E8F7F4]/60" : "border-[#e6eef5] bg-[#F8FBFE]"}`}>
                <p className={`flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider ${med.duration ? "text-[#115E59]" : "text-[#718096]"}`}>
                  <Clock className="h-3 w-3" /> Duration
                </p>
                <p className={`mt-1 text-[13px] font-bold leading-snug ${med.duration ? "text-[#115E59]" : "text-[#94a3b8] italic font-normal text-xs"}`}>
                  {med.duration || NOT_CLEAR}
                </p>
              </div>
            </div>
            <div className="rounded-xl border border-[#e6eef5] bg-[#F8FBFE] px-3 py-2.5 text-xs">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-[#718096]">Instructions</p>
              <p className={`mt-1 font-medium leading-relaxed ${med.instructions ? "text-[#172B3A]" : "text-[#94a3b8] italic font-normal"}`}>
                {med.instructions || NOT_CLEAR}
              </p>
            </div>
          </div>
        )}

        {/* Low confidence prompt */}
        {isLow && !isEditing && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50/70 p-3 text-[11px] text-[#DC2626]">
            <span>Unable to identify reliably. No automatic guess made.</span>
            <button type="button" onClick={() => onStartEdit(med)} className="shrink-0 rounded-lg bg-white px-2.5 py-1 font-semibold text-[#DC2626] ring-1 ring-red-200 hover:bg-red-100 cursor-pointer">
              Enter Manually
            </button>
          </div>
        )}

        {/* Possible matches (only on medium / unverified) */}
        {!med.verified && !isLow && med.confidence_label !== "high" && med.suggestions?.length > 0 && !isEditing && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3">
            <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-amber-900">
              <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" /> Possible matches — confirm before selecting:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {med.suggestions.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => onApplySuggestion(med, s)}
                  className="rounded-lg bg-white px-2.5 py-1 text-[11px] font-medium text-[#172B3A] ring-1 ring-amber-200 hover:bg-[#E8F7F4] cursor-pointer"
                >
                  {s.name} ({Math.round(s.score)}%)
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Online Medicine Lookup Section (Primary for Prescription Module) */}
        {!isEditing && (
          <OnlineLookupPanel
            med={med}
            lookingUp={lookingUpOnline}
            onLookupOnline={onLookupOnline}
            onConfirmCandidate={onConfirmCandidate}
          />
        )}

        {/* Auto-loaded Local Reference Info (only when also present in local catalog) */}
        {(med.verified || med.confidence_label === "high") && med.medicine_info && !med.online_lookup?.match && !isEditing && (
          <div className="space-y-1.5 rounded-2xl border border-[#0D9488]/25 bg-[#E8F7F4]/55 p-3.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <p className="flex items-center gap-1.5 font-semibold text-[#115E59]">
                <BookOpen className="h-3.5 w-3.5" /> About {med.medicine_info.name}
              </p>
              <Link to={`/medicines/${med.medicine_info.id}`} className="text-[11px] font-semibold text-[#0D9488] hover:underline">
                Full Details →
              </Link>
            </div>
            {!med.verified && (
              <p className="text-[10.5px] italic text-[#4a6a66]">
                Automatically matched from your prescription · confirm with your doctor or pharmacist.
              </p>
            )}
            {med.medicine_info.used_for && <p><strong className="text-[#172B3A]">Used for:</strong> {med.medicine_info.used_for}</p>}
            {med.medicine_info.how_it_works && <p><strong className="text-[#172B3A]">How it works:</strong> {med.medicine_info.how_it_works}</p>}
            {med.medicine_info.side_effects && <p><strong className="text-[#172B3A]">Common side effects:</strong> {med.medicine_info.side_effects}</p>}
            {med.medicine_info.precautions && <p><strong className="text-[#172B3A]">Precautions:</strong> {med.medicine_info.precautions}</p>}
            {med.medicine_info.contraindications && <p><strong className="text-[#172B3A]">Contraindications:</strong> {med.medicine_info.contraindications}</p>}
            {med.medicine_info.drug_interactions && <p><strong className="text-[#172B3A]">Drug interactions:</strong> {med.medicine_info.drug_interactions}</p>}
          </div>
        )}

        {/* Extraction Evidence */}
        {!isEditing && (med.raw_text || med.matching_method) && (
          <details className="rounded-xl border border-[#e4ecf4] bg-white text-[11px] text-[#4a5a70]">
            <summary className="cursor-pointer px-3 py-2 font-semibold text-[#0D9488]">
              View Extraction Evidence
            </summary>
            <div className="space-y-1 border-t border-[#edf3f9] px-3 py-2">
              {med.matching_method && (
                <p><strong className="text-[#172B3A]">Matching method:</strong> {med.matching_method.replace(/_/g, " ")}</p>
              )}
              <p>
                <strong className="text-[#172B3A]">Recognition status:</strong>{" "}
                {med.verified ? "User-edited & confirmed" : med.confidence_label === "high" ? "AI-recognized (not clinically verified)" : med.confidence_label === "low" ? "Unable to recognize" : "Needs review"}
              </p>
              {med.raw_text && (
                <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-[#F4F8FB] p-2 font-mono text-[10.5px] text-[#334155]">
                  {med.raw_text}
                </pre>
              )}
            </div>
          </details>
        )}
      </div>
    </article>
  );
}

export function RxExtractedTextPanel({ rawDraft, setRawDraft, reparsing, onReparse }) {
  return (
    <details className="group overflow-hidden rounded-[20px] border border-[#e4ecf4] bg-white shadow-xs">
      <summary className="flex cursor-pointer list-none items-center justify-between px-6 py-4 text-sm font-semibold text-[#172B3A] hover:bg-[#F4F8FB] transition-colors">
        <span className="inline-flex items-center gap-2">
          <FileText className="h-4 w-4 text-[#0D9488]" /> View Extracted Text
        </span>
        <ChevronDown className="h-4 w-4 text-[#718096] transition-transform group-open:rotate-180" />
      </summary>
      <div className="space-y-3 border-t border-[#edf3f9] px-6 py-5">
        <p className="text-xs text-[#718096]">
          Compare the raw extracted text against your original prescription. Fix any mistakes while preserving line breaks, then click <strong>Re-parse</strong>.
        </p>
        <textarea
          rows={6}
          value={rawDraft}
          onChange={(e) => setRawDraft(e.target.value)}
          className="w-full rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] p-3.5 font-mono text-xs leading-relaxed text-[#172B3A] focus:border-[#0D9488] focus:bg-white focus:outline-none"
        />
        <div className="flex justify-end">
          <button
            type="button"
            disabled={reparsing || !rawDraft.trim()}
            onClick={onReparse}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-4 py-2 text-xs font-semibold text-white shadow-xs transition-all hover:opacity-95 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${reparsing ? "animate-spin" : ""}`} /> Re-parse
          </button>
        </div>
      </div>
    </details>
  );
}

export function RxSkeletonList() {
  return (
    <div className="space-y-3 p-6">
      {[1, 2, 3].map((i) => (
        <div key={i} className="flex items-center justify-between gap-4 animate-pulse">
          <div className="space-y-2 flex-1">
            <div className="h-3.5 w-1/3 rounded-full bg-[#e2eaf2]" />
            <div className="h-2.5 w-1/2 rounded-full bg-[#edf3f9]" />
          </div>
          <div className="h-8 w-24 rounded-xl bg-[#edf3f9]" />
        </div>
      ))}
    </div>
  );
}

function OnlineLookupPanel({ med, lookingUp, onLookupOnline, onConfirmCandidate }) {
  const ol = med.online_lookup;
  const status = ol?.status;
  const match = ol?.match;

  const badgeStyles = {
    identified: "bg-[#EDF5FC] text-[#087fb9] ring-[#087fb9]/25",
    user_confirmed: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    ambiguous: "bg-amber-50 text-amber-800 ring-[#F59E0B]/40",
    not_found: "bg-slate-100 text-slate-600 ring-slate-200",
    api_unavailable: "bg-red-50 text-[#DC2626] ring-red-200",
  };
  const badgeLabels = {
    identified: "Medicine identified",
    user_confirmed: "Online match confirmed",
    ambiguous: "Multiple matches — confirm",
    not_found: "No online match",
    api_unavailable: "Lookup failed",
  };

  const infoStatus = ol?.clinical_info_status || (
    (match?.common_uses && match?.side_effects && match?.precautions) ? "detailed"
      : (match?.common_uses || match?.side_effects || match?.precautions || match?.contraindications) ? "partial"
      : "unavailable"
  );
  const infoBadge = {
    detailed: { label: "Detailed information available", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
    partial: { label: "Partial information available", cls: "bg-amber-50 text-amber-800 ring-amber-200" },
    unavailable: { label: "No additional information available", cls: "bg-slate-100 text-slate-600 ring-slate-200" },
    failed: { label: "Lookup failed", cls: "bg-red-50 text-[#DC2626] ring-red-200" },
  }[infoStatus];

  const fieldLabelMap = {
    common_uses: "Common uses",
    side_effects: "Side effects",
    precautions: "Precautions / Warnings",
    contraindications: "Contraindications",
  };
  const missingLabels = (ol?.missing_fields || [])
    .map((f) => fieldLabelMap[f] || f)
    .filter(Boolean);

  return (
    <div className="space-y-2.5 rounded-2xl border border-[#d6e7f4] bg-[#F8FBFE] p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 font-semibold text-[#087fb9]">
            <Globe className="h-3.5 w-3.5" /> Online Medicine Lookup
          </span>
          {status && (
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ${badgeStyles[status] || badgeStyles.not_found}`}>
              {badgeLabels[status] || status}
            </span>
          )}
          {ol && (status === "identified" || status === "user_confirmed") && infoBadge && (
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ${infoBadge.cls}`}>
              {infoBadge.label}
            </span>
          )}
          {ol?.cached && (
            <span className="rounded-full bg-white px-1.5 py-0.5 text-[10px] text-[#718096] ring-1 ring-[#dce7ef]">
              Cached
            </span>
          )}
        </div>
        {onLookupOnline && (
          <button
            type="button"
            disabled={lookingUp}
            onClick={() => onLookupOnline(med, Boolean(ol))}
            className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-[10.5px] font-semibold text-[#087fb9] ring-1 ring-[#cfe2f2] hover:bg-[#EDF5FC] disabled:opacity-50 cursor-pointer"
          >
            {lookingUp ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
            {ol ? "Refresh" : "Lookup Online"}
          </button>
        )}
      </div>

      {!ol && (
        <p className="text-[11px] text-[#718096]">
          Search beyond the local catalog using NRCeS BHTS (India), RxNorm, and openFDA Drug Labels.
        </p>
      )}

      {ol && (status === "not_found" || status === "api_unavailable") && (
        <p className={`text-[11px] leading-relaxed ${status === "api_unavailable" ? "text-[#DC2626]" : "text-[#64748b]"}`}>
          {ol.message || "No reliable match found online. Original OCR text preserved."}
        </p>
      )}

      {ol && status === "ambiguous" && ol.candidates?.length > 0 && (
        <div className="space-y-2">
          <p className="text-[11px] text-amber-900">{ol.message}</p>
          <div className="space-y-1.5">
            {ol.candidates.slice(0, 5).map((c, idx) => (
              <div
                key={`${c.source_key}-${c.external_code}-${idx}`}
                className="flex flex-col gap-1.5 rounded-xl border border-amber-200/80 bg-white p-2.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="font-semibold text-[#172B3A] leading-snug">{c.display_name}</p>
                  <p className="text-[10.5px] text-[#64748b]">
                    <span className={c.region === "India" ? "font-semibold text-[#0D9488]" : "font-medium text-[#087fb9]"}>
                      {c.region}
                    </span>{" "}
                    · {c.source_name}
                    {c.strength ? ` · ${c.strength}` : ""}
                    {c.dosage_form ? ` · ${c.dosage_form}` : ""}
                    {typeof c.match_score === "number" ? ` · ${Math.round(c.match_score)}% match` : ""}
                  </p>
                </div>
                {onConfirmCandidate && (
                  <button
                    type="button"
                    onClick={() => onConfirmCandidate(med, c)}
                    className="shrink-0 rounded-lg bg-[#0D9488] px-2.5 py-1 text-[10.5px] font-semibold text-white hover:bg-[#115E59] cursor-pointer"
                  >
                    Confirm
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {ol && (status === "identified" || status === "user_confirmed") && match && (
        <div className="space-y-1.5 border-t border-[#e1eef8] pt-2.5">
          <div className="flex flex-wrap items-center gap-1.5 text-[10.5px]">
            <span className={`rounded-full px-2 py-0.5 font-semibold ${match.region === "India" ? "bg-[#E8F7F4] text-[#115E59]" : "bg-[#EDF5FC] text-[#087fb9]"}`}>
              {match.region} Source
            </span>
            <span className="font-medium text-[#475569]">{match.source_name}</span>
            {match.external_code && <span className="font-mono text-[#718096]">({match.code_system}: {match.external_code})</span>}
          </div>
          <p><strong className="text-[#172B3A]">Identified:</strong> {match.display_name}</p>
          {ol.terminology_mapping && (
            <p className="rounded-lg border border-[#dce9f5] bg-white px-2.5 py-1.5 text-[10.5px] text-[#475569]">
              <strong className="text-[#087fb9]">Terminology mapping:</strong>{" "}
              {ol.terminology_mapping.explanation}
            </p>
          )}
          {match.generic_name && <p><strong className="text-[#172B3A]">Generic name:</strong> {match.generic_name}</p>}
          {match.brand_name && <p><strong className="text-[#172B3A]">Brand name:</strong> {match.brand_name}</p>}
          {match.active_ingredients?.length > 0 && (
            <p><strong className="text-[#172B3A]">Active ingredients:</strong> {match.active_ingredients.join(", ")}</p>
          )}
          <div className="flex flex-wrap gap-x-4 gap-y-0.5">
            {match.strength && <span><strong className="text-[#172B3A]">Strength:</strong> {match.strength}</span>}
            {match.dosage_form && <span><strong className="text-[#172B3A]">Form:</strong> {match.dosage_form}</span>}
            {match.route && <span><strong className="text-[#172B3A]">Route:</strong> {match.route}</span>}
          </div>
          {match.manufacturer && <p><strong className="text-[#172B3A]">Manufacturer:</strong> {match.manufacturer}</p>}
          {(match.common_uses || match.side_effects || match.precautions || match.contraindications) ? (
            <details className="mt-1.5 rounded-xl border border-[#e1eef8] bg-white">
              <summary className="cursor-pointer px-3 py-2 text-[11px] font-semibold text-[#087fb9]">
                View Online Clinical Information
              </summary>
              <div className="space-y-1.5 border-t border-[#edf3f9] px-3 py-2.5 text-[11px] leading-relaxed text-[#334155]">
                {match.common_uses && <p><strong className="text-[#172B3A]">Common uses:</strong> {match.common_uses}</p>}
                {match.side_effects && <p><strong className="text-[#172B3A]">Side effects:</strong> {match.side_effects}</p>}
                {match.precautions && <p><strong className="text-[#172B3A]">Precautions / Warnings:</strong> {match.precautions}</p>}
                {match.contraindications && <p><strong className="text-[#172B3A]">Contraindications:</strong> {match.contraindications}</p>}
              </div>
            </details>
          ) : (
            <p className="text-[10.5px] italic text-[#94a3b8]">
              Detailed clinical label information was not provided by the queried sources for this exact medicine/formulation.
            </p>
          )}
          {missingLabels.length > 0 && (
            <p className="text-[10px] text-[#64748b]">
              <strong className="text-[#475569]">Not retrieved:</strong> {missingLabels.join(", ")}.
            </p>
          )}
          {ol.fetched_at && (
            <p className="text-[10px] text-[#94a3b8]">Source fetched: {formatRxDate(ol.fetched_at)}</p>
          )}
        </div>
      )}
    </div>
  );
}
