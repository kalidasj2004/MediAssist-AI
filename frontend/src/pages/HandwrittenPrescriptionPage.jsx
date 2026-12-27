import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Cpu,
  Eye,
  HelpCircle,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
  XCircle,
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

const ACCEPTED_EXT = ["jpg", "jpeg", "png"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024;
const EMPTY_MED = { medicine_name: "", strength: "", dosage: "", frequency: "", duration: "", instructions: "" };

export default function HandwrittenPrescriptionPage() {
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [processingStep, setProcessingStep] = useState(-1);
  const [toast, setToast] = useState(null);

  const [htrInfo, setHtrInfo] = useState(null);
  const [prepSteps, setPrepSteps] = useState([]);
  const [showPreprocessed, setShowPreprocessed] = useState(false);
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

  const showToast = useCallback((message, type = "success") => {
    setToast({ message, type });
    window.setTimeout(() => setToast(null), 4000);
  }, []);

  const loadList = useCallback(async () => {
    setLoadingList(true);
    try {
      const data = await api.getPrescriptions("handwritten");
      setSavedList(data.prescriptions || []);
      setHtrInfo(data.htr || null);
    } catch (err) {
      showToast(err.message || "Could not load handwritten prescriptions.", "error");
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
    if (!ACCEPTED_EXT.includes(ext)) return showToast("Upload a JPG, JPEG, or PNG image.", "error");
    if (file.size > MAX_SIZE_BYTES) return showToast("Image exceeds the 10 MB limit.", "error");
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const clearSelection = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleRecognize = async () => {
    if (!selectedFile) return;
    setProcessing(true);
    setProcessingStep(1); // Real active server request: OpenCV preprocessing + TrOCR + matching
    setShowPreprocessed(false);
    try {
      const fd = new FormData();
      fd.append("file", selectedFile);
      const data = await api.uploadHandwrittenPrescription(fd);
      setActiveRx(data.prescription);
      setRawDraft(data.prescription?.ocr_text || "");
      setPrepSteps(data.preprocessing_steps || []);
      setSearchQuery("");
      setStatusFilter("all");
      setProcessingStep(5);
      showToast(data.message || "Handwritten prescription analyzed.");
      clearSelection();
      await loadList();
    } catch (err) {
      showToast(err.message || "Handwriting recognition failed.", "error");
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
      showToast("Updated results using your corrected text.");
    } catch (err) {
      showToast(err.message || "Could not re-parse corrected text.", "error");
    } finally {
      setReparsing(false);
    }
  };

  const openSaved = async (id) => {
    setPrepSteps([]);
    setShowPreprocessed(false);
    setEditingId(null);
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

  const handleDeleteMed = async (medId) => {
    if (!activeRx) return;
    try {
      const data = await api.deletePrescriptionMedicine(activeRx.id, medId);
      setActiveRx(data.prescription);
      showToast("Medicine entry removed.");
    } catch (err) {
      showToast(err.message || "Could not remove medicine entry.", "error");
    }
  };

  const startEdit = (med) => {
    setEditingId(med.id);
    setDraft({
      medicine_name:
        med.confidence_label === "low" && !med.verified && med.medicine_name.toLowerCase().includes("unable to recognize")
          ? ""
          : med.medicine_name || "",
      strength: med.strength || "",
      dosage: med.dosage || "",
      frequency: med.frequency || "",
      duration: med.duration || "",
      instructions: med.instructions || "",
    });
  };

  const saveEdit = async (medId) => {
    if (!activeRx || !draft.medicine_name.trim()) {
      return showToast("Please enter the medicine name before saving.", "error");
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

  const meds = activeRx?.medicines || [];
  const readyCount = meds.filter((m) => m.verified || m.confidence_label === "high").length;
  const recognizedCount = readyCount;
  const needsVerifyCount = meds.filter((m) => !m.verified && m.confidence_label === "medium").length;
  const unrecognizedCount = meds.filter((m) => !m.verified && (m.confidence_label === "low" || m.confidence_label === "unrecognized")).length;
  const reviewCount = meds.length - readyCount;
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

  return (
    <Layout title="Handwritten Prescription" subtitle="OpenCV preprocessing, local TrOCR recognition & verified review">
      <div className="space-y-6">
        <RxBreadcrumbs activeType="handwritten" />

        <DisclaimerBanner text="Medical Safety Notice: Handwritten prescriptions vary widely. Always compare recognized words with your original photo and confirm uncertain medicine names or dosages with your doctor or pharmacist." />

        {htrInfo && (
          <div className="flex items-start gap-3 rounded-2xl border border-[#cde6e3] bg-[#E8F7F4] px-4 py-3 text-xs text-[#115E59]">
            <Cpu className="mt-0.5 h-4 w-4 shrink-0 text-[#0D9488]" />
            <div>
              <p className="font-semibold">{htrInfo.available ? `Ready: ${htrInfo.engine}` : "Engine Unavailable"}</p>
              <p className="mt-0.5 opacity-90">{htrInfo.message}</p>
            </div>
          </div>
        )}

        {/* Upload Zone */}
        <section className="rounded-[20px] border border-[#dce7ef] bg-white p-6 shadow-[0_6px_24px_-14px_rgba(23,43,58,0.14)] sm:p-7">
          <h2 className="font-display text-lg font-bold text-[#172B3A]">Upload Handwritten Prescription</h2>
          <p className="mt-0.5 text-xs text-[#718096]">Supported: JPG, JPEG, PNG (max 10 MB). Use a clear, well-lit photo taken straight above the page.</p>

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
                <p className="text-sm font-semibold text-[#115E59]">Preprocessing image &amp; reading handwriting...</p>
                <RxProcessingStepper currentStep={processingStep} />
              </div>
            ) : selectedFile ? (
              <div className="w-full max-w-lg space-y-4">
                <div className="overflow-hidden rounded-2xl border border-[#dce7ef] bg-white p-2 shadow-xs">
                  <img src={previewUrl} alt="Handwritten preview" className="mx-auto max-h-64 rounded-xl object-contain" />
                </div>
                <div className="flex flex-wrap justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={handleRecognize}
                    className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-6 py-2.5 text-sm font-semibold text-white shadow-md shadow-[#0D9488]/25 transition-all hover:opacity-95 cursor-pointer"
                  >
                    <Sparkles className="h-4 w-4" /> Analyze Prescription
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
                  Drag &amp; drop a handwritten prescription photo
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                  onChange={(e) => selectFile(e.target.files?.[0])}
                  className="hidden"
                  id="hw-rx-file"
                />
                <label
                  htmlFor="hw-rx-file"
                  className="mt-5 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#0D9488] to-[#115E59] px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#0D9488]/25 transition-all hover:opacity-95 cursor-pointer"
                >
                  <UploadCloud className="h-4 w-4" /> Browse Image
                </label>
              </>
            )}
          </div>
        </section>

        {/* Results */}
        {activeRx && (
          <div className="space-y-6">
            <RxOverviewHeader rx={activeRx} typeLabel="Handwritten Prescription" readyCount={readyCount} reviewCount={reviewCount} totalMeds={meds.length} />

            <RxProcessingStepper completed />

            {/* Recognition Status Strip */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-[20px] border border-emerald-200 bg-gradient-to-br from-white to-emerald-50/70 p-4 shadow-xs">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="h-4 w-4" /> Recognized / Verified
                </p>
                <p className="mt-1 font-display text-2xl font-bold text-emerald-900">{recognizedCount}</p>
              </div>
              <div className="rounded-[20px] border border-amber-200 bg-gradient-to-br from-white to-amber-50/70 p-4 shadow-xs">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                  <HelpCircle className="h-4 w-4 text-[#F59E0B]" /> Requires Review
                </p>
                <p className="mt-1 font-display text-2xl font-bold text-amber-900">{needsVerifyCount}</p>
              </div>
              <div className="rounded-[20px] border border-red-200 bg-gradient-to-br from-white to-red-50/70 p-4 shadow-xs">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-[#DC2626]">
                  <XCircle className="h-4 w-4" /> Not Recognized
                </p>
                <p className="mt-1 font-display text-2xl font-bold text-red-900">{unrecognizedCount}</p>
              </div>
            </div>

            <RxInfoCards
              doctor={sections.doctor}
              patient={sections.patient}
              hospital={sections.hospital}
              fallbackDoctor={activeRx.doctor_name}
              fallbackPatient={activeRx.patient_name}
              fallbackDate={activeRx.prescription_date}
            />

            {/* Original Prescription Preview */}
            <section className="rounded-[20px] border border-[#dce7ef] bg-white p-5 shadow-xs space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#718096]">
                  Prescription Preview ({showPreprocessed ? "OpenCV Cleaned Image" : "Original Photo"})
                </h3>
                {activeRx.preprocessed_url && (
                  <button
                    type="button"
                    onClick={() => setShowPreprocessed((v) => !v)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#EDF5FC] px-3 py-1.5 text-[11px] font-semibold text-[#087fb9] hover:bg-[#dcebfa] cursor-pointer"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    {showPreprocessed ? "Show Original Photo" : "Show Cleaned Image"}
                  </button>
                )}
              </div>
              <img
                src={showPreprocessed && activeRx.preprocessed_url ? activeRx.preprocessed_url : activeRx.image_url}
                alt="Prescription preview"
                className="mx-auto max-h-72 rounded-xl border border-[#e4ecf4] bg-[#F4F8FB] object-contain"
              />
              {showPreprocessed && prepSteps.length > 0 && (
                <div className="flex flex-wrap justify-center gap-1.5">
                  {prepSteps.map((s) => (
                    <span key={s} className="rounded-full bg-[#F4F8FB] px-2.5 py-0.5 text-[10.5px] font-medium text-[#4a5a70] ring-1 ring-[#e4ecf4]">
                      {s}
                    </span>
                  ))}
                </div>
              )}
            </section>

            {/* Identified Medicines */}
            <section className="space-y-4">
              <div className="rounded-[20px] border border-[#e4ecf4] bg-white p-5 shadow-xs space-y-4">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <h3 className="font-display text-lg font-bold text-[#172B3A]">Identified Medicines</h3>
                      <span className="rounded-full bg-[#EDF5FC] px-2.5 py-0.5 text-xs font-bold text-[#087fb9]">{meds.length} total</span>
                    </div>
                    <p className="mt-0.5 text-xs text-[#718096]">{readyCount} AI-recognized · {reviewCount} need attention ({readyPct}%)</p>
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
                  </div>
                </div>

                <div className="h-2 w-full overflow-hidden rounded-full bg-[#EDF5FC]">
                  <div className="h-full rounded-full bg-gradient-to-r from-[#0D9488] to-[#14b8a6] transition-all duration-300" style={{ width: `${readyPct}%` }} />
                </div>
              </div>

              {filteredMeds.length === 0 ? (
                <div className="rounded-[20px] border border-[#e4ecf4] bg-white p-10 text-center text-xs text-[#718096]">
                  No medicines match your current search or filter.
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
                    />
                  ))}
                </div>
              )}
            </section>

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
              Saved Handwritten Prescriptions ({savedList.length})
            </h3>
          </div>
          {loadingList ? (
            <RxSkeletonList />
          ) : savedList.length === 0 ? (
            <div className="px-6 py-10 text-center text-sm text-[#718096]">
              No handwritten prescriptions uploaded yet.
            </div>
          ) : (
            <ul className="divide-y divide-[#edf3f9]">
              {savedList.map((rx) => (
                <li key={rx.id} className="flex flex-col gap-3 px-6 py-4 transition-colors hover:bg-[#F4F8FB] sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-sm font-semibold text-[#172B3A]">{rx.original_filename}</p>
                    <p className="text-xs text-[#718096]">
                      {formatRxDate(rx.uploaded_at)} · {rx.medicine_count ?? 0} item(s) · {rx.verified_count ?? 0} verified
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
