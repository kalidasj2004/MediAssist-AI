import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FileCheck2,
  FileText,
  Globe,
  Info,
  Plus,
  Search,
  ShieldAlert,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import {
  RxBreadcrumbs,
  RxExtractedTextPanel,
  RxInfoCards,
  RxMedicineCard,
  RxOverviewHeader,
  RxProcessingStepper,
  RxSkeletonList,
  RxToast,
  formatRxDate,
} from "../components/prescription/RxShared.jsx";
import { api } from "../services/api.js";

const ACCEPTED_EXT = ["pdf", "jpg", "jpeg", "png"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024;
const EMPTY_MED = { medicine_name: "", strength: "", dosage: "", frequency: "", duration: "", instructions: "" };

function formatBytes(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function DigitalPrescriptionPage() {
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [processingStep, setProcessingStep] = useState(-1);
  const [toast, setToast] = useState(null);

  const [activeRx, setActiveRx] = useState(null);
  const [rawDraft, setRawDraft] = useState("");
  const [reparsing, setReparsing] = useState(false);
  const [savedList, setSavedList] = useState([]);
  const [loadingList, setLoadingList] = useState(true);

  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState(EMPTY_MED);
  const [savingEdit, setSavingEdit] = useState(false);

  const [showAddForm, setShowAddForm] = useState(false);
  const [newMed, setNewMed] = useState(EMPTY_MED);
  const [addingMed, setAddingMed] = useState(false);
  const [lookupBusyId, setLookupBusyId] = useState(null);
  const [lookupAllBusy, setLookupAllBusy] = useState(false);

  const showToast = useCallback((message, type = "success") => {
    setToast({ message, type });
    window.setTimeout(() => setToast(null), 4000);
  }, []);

  const loadList = useCallback(async () => {
    setLoadingList(true);
    try {
      const data = await api.getPrescriptions("digital");
      setSavedList(data.prescriptions || []);
    } catch (err) {
      showToast(err.message || "Could not load digital prescriptions.", "error");
    } finally {
      setLoadingList(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  const selectFile = (file) => {
    if (!file) return;
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!ACCEPTED_EXT.includes(ext)) return showToast("Choose a PDF, JPG, JPEG, or PNG file.", "error");
    if (file.size > MAX_SIZE_BYTES) return showToast("File exceeds the 10 MB size limit.", "error");
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(file.type.startsWith("image/") ? URL.createObjectURL(file) : "");
  };

  const clearSelection = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleAnalyze = async () => {
    if (!selectedFile) return;
    setProcessing(true);
    setProcessingStep(2); // Real active server request: OCR + extraction + matching
    try {
      const fd = new FormData();
      fd.append("file", selectedFile);
      const data = await api.uploadDigitalPrescription(fd);
      setActiveRx(data.prescription);
      setRawDraft(data.prescription?.ocr_text || "");
      setSearchQuery("");
      setStatusFilter("all");
      setProcessingStep(5);
      showToast(data.message || "Prescription analyzed successfully.");
      clearSelection();
      await loadList();
    } catch (err) {
      showToast(err.message || "Could not process the digital prescription.", "error");
      setProcessingStep(-1);
    } finally {
      setProcessing(false);
    }
  };

  const handleReparse = async () => {
    if (!activeRx || !rawDraft.trim()) return;
    setReparsing(true);
    try {
      const data = await api.reparsePrescriptionText(activeRx.id, rawDraft);
      setActiveRx(data.prescription);
      showToast("Re-parsed extracted text cleanly.");
    } catch (err) {
      showToast(err.message || "Could not re-parse corrected text.", "error");
    } finally {
      setReparsing(false);
    }
  };

  const openSaved = async (id) => {
    setEditingId(null);
    setShowAddForm(false);
    setSearchQuery("");
    setStatusFilter("all");
    try {
      const data = await api.getPrescriptionById(id);
      setActiveRx(data.prescription);
      setRawDraft(data.prescription?.ocr_text || "");
      setProcessingStep(5);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      showToast(err.message || "Could not open prescription.", "error");
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.deletePrescription(id);
      if (activeRx?.id === id) setActiveRx(null);
      showToast("Prescription deleted.");
      await loadList();
    } catch (err) {
      showToast(err.message || "Could not delete prescription.", "error");
    }
  };

  const startEdit = (med) => {
    setEditingId(med.id);
    setDraft({
      medicine_name: med.medicine_name === "Medicine not recognized" ? "" : med.medicine_name || "",
      strength: med.strength || "",
      dosage: med.dosage || "",
      frequency: med.frequency || "",
      duration: med.duration || "",
      instructions: med.instructions || "",
    });
  };

  const saveEdit = async (medId) => {
    if (!activeRx || !draft.medicine_name.trim()) {
      return showToast("Please enter a valid medicine name.", "error");
    }
    setSavingEdit(true);
    try {
      const data = await api.updatePrescriptionMedicine(activeRx.id, medId, { ...draft, verified: true });
      setActiveRx(data.prescription);
      setEditingId(null);
      showToast("Medicine updated and verified.");
    } catch (err) {
      showToast(err.message || "Could not save changes.", "error");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteMed = async (medId) => {
    if (!activeRx) return;
    try {
      const data = await api.deletePrescriptionMedicine(activeRx.id, medId);
      setActiveRx(data.prescription);
      showToast("Medicine removed from prescription.");
    } catch (err) {
      showToast(err.message || "Could not remove medicine entry.", "error");
    }
  };

  const handleAddMed = async (e) => {
    e.preventDefault();
    if (!activeRx || !newMed.medicine_name.trim()) return;
    setAddingMed(true);
    try {
      const data = await api.addPrescriptionMedicine(activeRx.id, { ...newMed, verified: true });
      setActiveRx(data.prescription);
      setNewMed(EMPTY_MED);
      setShowAddForm(false);
      showToast("Medicine added and verified.");
    } catch (err) {
      showToast(err.message || "Could not add medicine.", "error");
    } finally {
      setAddingMed(false);
    }
  };

  const applySuggestion = async (med, s) => {
    try {
      const data = await api.updatePrescriptionMedicine(activeRx.id, med.id, {
        medicine_name: s.name,
        matched_medicine_id: s.id,
        verified: false,
      });
      setActiveRx(data.prescription);
      showToast(`Selected "${s.name}". Please review and verify.`);
    } catch (err) {
      showToast(err.message || "Could not apply suggestion.", "error");
    }
  };

  const toggleVerify = async (med) => {
    try {
      const data = await api.updatePrescriptionMedicine(activeRx.id, med.id, { verified: !med.verified });
      setActiveRx(data.prescription);
      showToast(!med.verified ? `${med.medicine_name} verified.` : "Verification removed.");
    } catch (err) {
      showToast(err.message || "Could not update verification status.", "error");
    }
  };

  const handleLookupOnline = async (med, force = false) => {
    if (!activeRx) return;
    setLookupBusyId(med.id);
    try {
      const data = await api.lookupPrescriptionMedicineOnline(activeRx.id, med.id, force);
      setActiveRx(data.prescription);
      showToast(data.message || "Online lookup updated.");
    } catch (err) {
      showToast(err.message || "Online lookup failed.", "error");
    } finally {
      setLookupBusyId(null);
    }
  };

  const handleLookupAllOnline = async () => {
    if (!activeRx) return;
    setLookupAllBusy(true);
    try {
      const data = await api.lookupAllPrescriptionMedicinesOnline(activeRx.id, true);
      setActiveRx(data.prescription);
      showToast(data.message || "Online lookup complete.");
    } catch (err) {
      showToast(err.message || "Online lookup failed.", "error");
    } finally {
      setLookupAllBusy(false);
    }
  };

  const handleConfirmCandidate = async (med, candidate) => {
    if (!activeRx) return;
    try {
      const data = await api.confirmOnlineCandidate(activeRx.id, med.id, candidate);
      setActiveRx(data.prescription);
      showToast(`Confirmed "${candidate.display_name}".`);
    } catch (err) {
      showToast(err.message || "Could not confirm online match.", "error");
    }
  };

  const meds = activeRx?.medicines || [];
  const readyCount = meds.filter((m) => m.verified || m.confidence_label === "high").length;
  const reviewCount = meds.length - readyCount;
  const onlineIdentifiedCount = meds.filter((m) => m.online_lookup?.status === "identified" || m.online_lookup?.status === "user_confirmed").length;
  const readyPct = meds.length ? Math.round((readyCount / meds.length) * 100) : 0;

  const filteredMeds = useMemo(() => {
    return meds.filter((m) => {
      const q = searchQuery.trim().toLowerCase();
      if (q && !(m.medicine_name || "").toLowerCase().includes(q) && !(m.matched_medicine_name || "").toLowerCase().includes(q)) {
        return false;
      }
      if (statusFilter === "verified") return m.verified || m.confidence_label === "high";
      if (statusFilter === "low") return !m.verified && (m.confidence_label === "low" || m.confidence_label === "unrecognized");
      if (statusFilter === "review") return !m.verified && m.confidence_label === "medium";
      return true;
    });
  }, [meds, searchQuery, statusFilter]);

  const sections = activeRx?.sections || {};
  const otherInfo = sections.other_info || [];
  const unrecognized = sections.unrecognized_lines || [];
  const interactionCheck = activeRx?.interaction_check || { warnings: [], checked_count: 0 };

  return (
    <Layout title="Digital Prescription" subtitle="Structured analysis for printed prescriptions and digital PDFs">
      <div className="space-y-6">
        <RxBreadcrumbs activeType="digital" />

        <DisclaimerBanner text="Always verify recognized prescription details against the original document. MediAssist AI never changes prescribed dosages or replaces your doctor or pharmacist." />

        {/* Upload Zone */}
        <section className="rounded-[20px] border border-[#dce7ef] bg-white p-6 shadow-[0_6px_24px_-14px_rgba(23,43,58,0.14)] sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-lg font-bold text-[#172B3A]">Upload Digital or Printed Prescription</h2>
              <p className="mt-0.5 text-xs text-[#718096]">Supported: PDF, JPG, JPEG, PNG (max 10 MB)</p>
            </div>
          </div>

          <div
            onDragOver={(e) => { e.preventDefault(); setDragActive(true); }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => { e.preventDefault(); setDragActive(false); if (!processing) selectFile(e.dataTransfer.files?.[0]); }}
            className={`mt-5 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition-all ${
              dragActive ? "border-[#0D9488] bg-[#E8F7F4]" : "border-[#b8d8d4] bg-[#F4F8FB] hover:border-[#0D9488]"
            }`}
          >
            {processing ? (
              <div className="w-full max-w-4xl space-y-4">
                <p className="text-sm font-semibold text-[#115E59]">Analyzing your prescription...</p>
                <RxProcessingStepper currentStep={processingStep} />
              </div>
            ) : selectedFile ? (
              <div className="w-full max-w-lg space-y-4">
                <div className="overflow-hidden rounded-2xl border border-[#dce7ef] bg-white p-3 shadow-xs">
                  {previewUrl ? (
                    <img src={previewUrl} alt="Preview" className="mx-auto max-h-56 rounded-xl object-contain" />
                  ) : (
                    <div className="flex items-center justify-center gap-3 py-6 text-left">
                      <FileText className="h-10 w-10 text-[#0D9488]" />
                      <div>
                        <p className="text-sm font-semibold text-[#172B3A]">{selectedFile.name}</p>
                        <p className="text-xs text-[#718096]">PDF · {formatBytes(selectedFile.size)}</p>
                      </div>
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={handleAnalyze}
                    className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-6 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#0D9488]/25 transition-all hover:opacity-95 cursor-pointer"
                  >
                    <FileCheck2 className="h-4 w-4" /> Analyze Prescription
                  </button>
                  <button type="button" onClick={clearSelection} className="btn-secondary">
                    <X className="h-4 w-4" /> Remove
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E8F7F4] text-[#0D9488] ring-1 ring-[#0D9488]/20">
                  <UploadCloud className="h-7 w-7" />
                </div>
                <p className="mt-4 font-display text-base font-bold text-[#172B3A]">
                  Drag &amp; drop a digital prescription
                </p>
                <p className="mt-1 text-xs text-[#718096]">Automatically separates doctor, patient, hospital &amp; medicines</p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  onChange={(e) => selectFile(e.target.files?.[0])}
                  className="hidden"
                  id="digital-rx-file"
                />
                <label
                  htmlFor="digital-rx-file"
                  className="mt-5 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#0D9488]/25 transition-all hover:opacity-95 cursor-pointer"
                >
                  <UploadCloud className="h-4 w-4" /> Browse File
                </label>
              </>
            )}
          </div>
        </section>

        {/* Results */}
        {activeRx && (
          <div className="space-y-6">
            <RxOverviewHeader rx={activeRx} typeLabel="Digital Prescription" readyCount={readyCount} reviewCount={reviewCount} totalMeds={meds.length} />

            <RxProcessingStepper completed />

            <RxInfoCards
              doctor={sections.doctor}
              patient={sections.patient}
              hospital={sections.hospital}
              fallbackDoctor={activeRx.doctor_name}
              fallbackPatient={activeRx.patient_name}
              fallbackDate={activeRx.prescription_date}
            />

            {/* Identified Medicines Section */}
            <section className="space-y-4">
              <div className="rounded-[20px] border border-[#e4ecf4] bg-white p-5 shadow-xs space-y-4">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h3 className="font-display text-lg font-bold text-[#172B3A]">Identified Medicines</h3>
                      <span className="rounded-full bg-[#EDF5FC] px-2.5 py-0.5 text-xs font-bold text-[#087fb9]">
                        {meds.length} total
                      </span>
                    </div>
                    <p className="text-xs text-[#718096]">
                      {readyCount} AI-recognized · {onlineIdentifiedCount} identified online · {reviewCount} need attention ({readyPct}% AI extraction)
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#718096]" />
                      <input
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Search medicines..."
                        className="h-9 w-48 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] pl-8 pr-3 text-xs text-[#172B3A] focus:border-[#0D9488] focus:bg-white focus:outline-none"
                      />
                    </div>
                    <select
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                      className="h-9 rounded-xl border border-[#d4e1ec] bg-[#F4F8FB] px-3 text-xs font-medium text-[#172B3A] focus:border-[#0D9488] focus:outline-none"
                    >
                      <option value="all">All Status</option>
                      <option value="verified">AI-recognized</option>
                      <option value="review">Needs Review</option>
                      <option value="low">Unable to Recognize</option>
                    </select>
                    <button
                      type="button"
                      disabled={lookupAllBusy || meds.length === 0}
                      onClick={handleLookupAllOnline}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#cfe2f2] bg-[#EDF5FC] px-3.5 py-2 text-xs font-semibold text-[#087fb9] hover:bg-[#dcecf8] disabled:opacity-50 cursor-pointer"
                    >
                      <Globe className="h-3.5 w-3.5" /> {lookupAllBusy ? "Looking up..." : "Lookup All Online"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowAddForm((v) => !v)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-4 py-2 text-xs font-semibold text-white shadow-xs transition-all hover:opacity-95 cursor-pointer"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Medicine
                    </button>
                  </div>
                </div>

                <div className="h-2 w-full overflow-hidden rounded-full bg-[#EDF5FC]">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[#0D9488] to-[#14b8a6] transition-all duration-300"
                    style={{ width: `${readyPct}%` }}
                  />
                </div>
              </div>

              {showAddForm && (
                <form onSubmit={handleAddMed} className="grid grid-cols-1 gap-3 rounded-[20px] border border-[#cde6e3] bg-[#E8F7F4]/40 p-5 text-xs sm:grid-cols-3">
                  <input required className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3 sm:col-span-2" placeholder="Medicine name *" value={newMed.medicine_name} onChange={(e) => setNewMed((d) => ({ ...d, medicine_name: e.target.value }))} />
                  <input className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3" placeholder="Strength (e.g. 500 mg)" value={newMed.strength} onChange={(e) => setNewMed((d) => ({ ...d, strength: e.target.value }))} />
                  <input className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3" placeholder="Dosage (e.g. 1 tab)" value={newMed.dosage} onChange={(e) => setNewMed((d) => ({ ...d, dosage: e.target.value }))} />
                  <input className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3" placeholder="Frequency (e.g. 1-0-1)" value={newMed.frequency} onChange={(e) => setNewMed((d) => ({ ...d, frequency: e.target.value }))} />
                  <input className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3" placeholder="Duration (e.g. 5 days)" value={newMed.duration} onChange={(e) => setNewMed((d) => ({ ...d, duration: e.target.value }))} />
                  <input className="h-9 rounded-xl border border-[#d4e1ec] bg-white px-3 sm:col-span-2" placeholder="Instructions (e.g. After food)" value={newMed.instructions} onChange={(e) => setNewMed((d) => ({ ...d, instructions: e.target.value }))} />
                  <div className="flex gap-2">
                    <button type="submit" disabled={addingMed} className="flex-1 rounded-xl bg-[#0D9488] py-2 font-semibold text-white cursor-pointer">Save &amp; Verify</button>
                    <button type="button" onClick={() => setShowAddForm(false)} className="rounded-xl border border-[#d4e1ec] bg-white px-3 py-2 font-semibold text-[#4a5a70] cursor-pointer">Cancel</button>
                  </div>
                </form>
              )}

              {filteredMeds.length === 0 ? (
                <div className="rounded-[20px] border border-[#e4ecf4] bg-white p-10 text-center text-xs text-[#718096]">
                  {meds.length === 0
                    ? "No medicines were identified. Use Add Medicine or open View Extracted Text to edit."
                    : "No medicines match your current search or filter."}
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {filteredMeds.map((med) => (
                    <RxMedicineCard
                      key={med.id}
                      med={med}
                      isEditing={editingId === med.id}
                      draft={draft}
                      setDraft={setDraft}
                      savingEdit={savingEdit}
                      onStartEdit={startEdit}
                      onCancelEdit={() => setEditingId(null)}
                      onSaveEdit={saveEdit}
                      onToggleVerify={toggleVerify}
                      onDelete={handleDeleteMed}
                      onApplySuggestion={applySuggestion}
                      onLookupOnline={handleLookupOnline}
                      onConfirmCandidate={handleConfirmCandidate}
                      lookingUpOnline={lookupBusyId === med.id}
                    />
                  ))}
                </div>
              )}
            </section>

            {/* Potential Drug Interaction Check (AI-recognized & user-confirmed medicines) */}
            {readyCount >= 2 && (
              <section className="rounded-[20px] border border-[#dce7ef] bg-white p-5 shadow-xs space-y-3">
                <h3 className="flex items-center gap-2 font-display text-base font-bold text-[#172B3A]">
                  <ShieldAlert className="h-4 w-4 text-[#0D9488]" /> Potential Drug Interactions
                </h3>
                <p className="text-[11px] text-[#718096]">
                  Automatically checked across {interactionCheck.checked_count} AI-recognized or user-confirmed medicine(s). Always confirm with your doctor or pharmacist.
                </p>
                {interactionCheck.safety_note && (
                  <p className="rounded-xl border border-[#d6e7f4] bg-[#F8FBFE] p-2.5 text-[11px] text-[#475569]">
                    {interactionCheck.safety_note}
                  </p>
                )}
                {interactionCheck.warnings?.length > 0 ? (
                  <ul className="space-y-2 text-xs">
                    {interactionCheck.warnings.map((w, i) => (
                      <li key={i} className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-amber-900">
                        <p className="font-semibold">Potential interaction: {w.medicine_a} + {w.medicine_b}</p>
                        <p className="mt-1">{w.warning}</p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-800">
                    No documented interactions found between the {interactionCheck.checked_count} verified medicine(s) in our local database. Always confirm with a pharmacist.
                  </p>
                )}
              </section>
            )}

            {/* Other / Unrecognized Notes */}
            {(otherInfo.length > 0 || unrecognized.length > 0) && (
              <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {otherInfo.length > 0 && (
                  <div className="rounded-[20px] border border-[#dce7ef] bg-white p-5 space-y-2 shadow-xs">
                    <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#0D9488]">
                      <Info className="h-3.5 w-3.5" /> Diagnosis / Notes / Advice
                    </h3>
                    <ul className="space-y-1.5 text-xs text-[#334155]">
                      {otherInfo.map((line, i) => <li key={i}>• {line}</li>)}
                    </ul>
                  </div>
                )}
                {unrecognized.length > 0 && (
                  <div className="rounded-[20px] border border-[#e4ecf4] bg-white p-5 space-y-2 shadow-xs">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#718096]">
                      Unrecognized Text (Excluded from Medicines)
                    </h3>
                    <ul className="space-y-1.5 text-xs text-[#64748b]">
                      {unrecognized.map((line, i) => <li key={i}>• {line}</li>)}
                    </ul>
                  </div>
                )}
              </section>
            )}

            <RxExtractedTextPanel
              rawDraft={rawDraft}
              setRawDraft={setRawDraft}
              reparsing={reparsing}
              onReparse={handleReparse}
            />
          </div>
        )}

        {/* Saved History */}
        <section className="overflow-hidden rounded-[20px] border border-[#e4ecf4] bg-white shadow-xs">
          <div className="border-b border-[#edf3f9] px-6 py-4">
            <h3 className="font-display text-base font-bold text-[#172B3A]">
              Saved Digital Prescriptions ({savedList.length})
            </h3>
          </div>
          {loadingList ? (
            <RxSkeletonList />
          ) : savedList.length === 0 ? (
            <div className="px-6 py-10 text-center text-sm text-[#718096]">
              No digital prescriptions uploaded yet.
            </div>
          ) : (
            <ul className="divide-y divide-[#edf3f9]">
              {savedList.map((rx) => (
                <li key={rx.id} className="flex flex-col gap-3 px-6 py-4 transition-colors hover:bg-[#F4F8FB] sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-sm font-semibold text-[#172B3A]">{rx.original_filename}</p>
                    <p className="text-xs text-[#718096]">
                      {formatRxDate(rx.uploaded_at)} · {rx.medicine_count ?? 0} medicine(s) · {rx.verified_count ?? 0} verified
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => openSaved(rx.id)} className="btn-secondary py-1.5 px-3 text-xs">
                      Open Review
                    </button>
                    <button type="button" onClick={() => handleDelete(rx.id)} className="rounded-lg p-2 text-[#718096] hover:bg-red-50 hover:text-[#DC2626] cursor-pointer" aria-label="Delete">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <RxToast toast={toast} onDismiss={() => setToast(null)} />
    </Layout>
  );
}
