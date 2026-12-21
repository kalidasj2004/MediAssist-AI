import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Eye,
  FileImage,
  FileSearch,
  Info,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import LoadingSpinner from "../components/LoadingSpinner.jsx";
import { api } from "../services/api.js";

const ALLOWED_TYPES = ["image/jpeg", "image/png"];
const MAX_SIZE_BYTES = 5 * 1024 * 1024; // 5 MB

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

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

function getStatusBadge(ocrStatus) {
  switch (ocrStatus) {
    case "extracted":
      return {
        label: "Text Extracted (Unverified)",
        cls: "bg-[#eaf4fb] text-[#087fb9] ring-[#c4e0f2]",
      };
    case "no_text_found":
      return {
        label: "No Readable Text",
        cls: "bg-slate-100 text-[#4a5a70] ring-slate-200",
      };
    case "ocr_failed":
      return {
        label: "Review Manually",
        cls: "bg-amber-50 text-amber-700 ring-amber-200",
      };
    default:
      return {
        label: "Stored · Ready for Review",
        cls: "bg-[#e7f6f4] text-[#079d91] ring-[#bde6e1]",
      };
  }
}

export default function PrescriptionUploadPage() {
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [notes, setNotes] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [error, setError] = useState("");

  const [prescriptions, setPrescriptions] = useState([]);
  const [ocrInfo, setOcrInfo] = useState(null);
  const [loadingList, setLoadingList] = useState(true);
  const [activeRx, setActiveRx] = useState(null);
  const [previewModal, setPreviewModal] = useState(null);

  const loadPrescriptions = useCallback(async () => {
    setLoadingList(true);
    try {
      const data = await api.getPrescriptions();
      const list = data.prescriptions || [];
      setPrescriptions(list);
      setOcrInfo(data.ocr || null);
      setActiveRx((prev) => {
        if (prev && list.some((item) => item.id === prev.id)) return prev;
        return list[0] || null;
      });
    } catch (err) {
      setError(err.message || "Could not load prescription records.");
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    loadPrescriptions();
  }, [loadPrescriptions]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const validateAndSelectFile = (file) => {
    setError("");
    setUploadResult(null);
    if (!file) return;

    const ext = file.name.split(".").pop()?.toLowerCase();
    const validExt = ["jpg", "jpeg", "png"].includes(ext);
    if (!validExt || !ALLOWED_TYPES.includes(file.type)) {
      setSelectedFile(null);
      setPreviewUrl("");
      setError("Only JPG, JPEG, and PNG prescription images are accepted.");
      return;
    }

    if (file.size > MAX_SIZE_BYTES) {
      setSelectedFile(null);
      setPreviewUrl("");
      setError("File exceeds the 5 MB size limit.");
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const clearSelection = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl("");
    setNotes("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please select a prescription image first.");
      return;
    }

    setUploading(true);
    setError("");
    setUploadResult(null);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("notes", notes.trim());
      formData.append("run_ocr", "true");

      const data = await api.uploadPrescription(formData);
      setUploadResult(data);
      if (data.prescription) setActiveRx(data.prescription);
      clearSelection();
      await loadPrescriptions();
    } catch (err) {
      setError(err.message || "Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id) => {
    setError("");
    try {
      await api.deletePrescription(id);
      if (previewModal?.id === id) setPreviewModal(null);
      if (activeRx?.id === id) setActiveRx(null);
      await loadPrescriptions();
    } catch (err) {
      setError(err.message || "Could not delete prescription record.");
    }
  };

  const inspected = uploadResult?.prescription || activeRx;

  return (
    <Layout
      title="Prescription Analysis"
      subtitle="Upload, preview, and securely manage prescription records"
    >
      <div className="space-y-6">
        {/* Top split workspace: Upload Area (left) + Analysis Results / Info Panel (right) */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Upload panel */}
          <section className="surface p-6 lg:col-span-7">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold text-[#172b45]">
                  Upload Prescription
                </h2>
                <p className="mt-0.5 text-xs text-[#718096]">
                  JPG, JPEG, or PNG images up to 5 MB · Stored privately in your account
                </p>
              </div>
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#eaf4fb] text-[#087fb9]">
                <UploadCloud className="h-5 w-5" />
              </div>
            </div>

            {error && (
              <div className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
                {error}
              </div>
            )}

            {uploadResult && (
              <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-[#bde6e1] bg-[#e7f6f4] px-4 py-3 text-xs text-[#0b5c55]">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#079d91]" />
                <div>
                  <p className="font-semibold">{uploadResult.message}</p>
                  <p className="mt-0.5 leading-relaxed opacity-90">
                    {uploadResult.ocr_message}
                  </p>
                </div>
              </div>
            )}

            <form onSubmit={handleUpload} className="mt-5 space-y-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  validateAndSelectFile(e.dataTransfer.files?.[0]);
                }}
                className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center transition-colors ${
                  dragActive
                    ? "border-[#087fb9] bg-[#eaf4fb]"
                    : "border-[#cfe1f1] bg-[#f8fbff] hover:border-[#087fb9]"
                }`}
              >
                {previewUrl ? (
                  <div className="w-full space-y-3">
                    <div className="overflow-hidden rounded-xl border border-[#e4ecf4] bg-white p-2">
                      <img
                        src={previewUrl}
                        alt="Prescription preview"
                        className="mx-auto max-h-56 object-contain"
                      />
                    </div>
                    <div className="flex items-center justify-between text-xs text-[#4a5a70]">
                      <span className="truncate font-medium">{selectedFile?.name}</span>
                      <span className="shrink-0 pl-2 text-[#718096]">
                        {formatBytes(selectedFile?.size)}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={clearSelection}
                      className="btn-secondary py-1.5 px-3 text-xs"
                    >
                      <X className="h-3.5 w-3.5" />
                      Replace Image
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#eaf4fb] text-[#087fb9]">
                      <UploadCloud className="h-6 w-6" />
                    </div>
                    <p className="mt-3 text-sm font-semibold text-[#172b45]">
                      Drop your prescription image here
                    </p>
                    <p className="mt-1 text-xs text-[#718096]">
                      Clear, well-lit photos provide the best review quality
                    </p>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                      onChange={(e) => validateAndSelectFile(e.target.files?.[0])}
                      className="hidden"
                      id="rx-file-input"
                    />
                    <label htmlFor="rx-file-input" className="btn-secondary mt-4 text-xs py-2">
                      Browse Files
                    </label>
                  </>
                )}
              </div>

              <div>
                <label
                  htmlFor="rx-notes"
                  className="mb-1.5 flex items-center justify-between text-xs font-medium text-[#4a5a70]"
                >
                  <span>Notes (optional)</span>
                  <span className="text-[#8c9db2]">{notes.length}/500</span>
                </label>
                <textarea
                  id="rx-notes"
                  rows={2}
                  maxLength={500}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Clinic visit date, prescribing doctor, or reminder notes..."
                  className="w-full rounded-xl border border-[#dce7f2] bg-[#f4f8fc] p-3 text-sm text-[#172b45] placeholder:text-[#8c9db2] focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10"
                />
              </div>

              <button
                type="submit"
                disabled={!selectedFile || uploading}
                className="btn-primary w-full py-2.5"
              >
                <FileSearch className="h-4 w-4" />
                {uploading ? "Uploading & Checking..." : "Save & Analyze Prescription"}
              </button>
            </form>
          </section>

          {/* Right side: Analysis & Record Details */}
          <section className="surface flex flex-col p-6 lg:col-span-5">
            <h2 className="font-display text-lg font-bold text-[#172b45]">
              Analysis &amp; Details
            </h2>
            <p className="mt-0.5 text-xs text-[#718096]">
              Inspect metadata and extracted notes for the selected prescription
            </p>

            {ocrInfo && (
              <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-[#e3edf6] bg-[#f8fbff] px-3.5 py-2.5 text-xs text-[#4a5a70]">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#087fb9]" />
                <p className="leading-relaxed">{ocrInfo.message}</p>
              </div>
            )}

            {inspected ? (
              <div className="mt-5 flex-1 space-y-4">
                <div className="overflow-hidden rounded-xl border border-[#e4ecf4] bg-[#f4f8fc] p-2">
                  <img
                    src={inspected.image_url}
                    alt={inspected.original_filename}
                    className="mx-auto max-h-44 object-contain"
                  />
                </div>

                <dl className="space-y-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2 border-b border-[#edf3f9] pb-2">
                    <dt className="text-[#718096]">File Name</dt>
                    <dd className="max-w-[60%] truncate font-semibold text-[#172b45]">
                      {inspected.original_filename}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-b border-[#edf3f9] pb-2">
                    <dt className="text-[#718096]">Dimensions</dt>
                    <dd className="font-medium text-[#172b45]">
                      {inspected.image_width && inspected.image_height
                        ? `${inspected.image_width} × ${inspected.image_height} px`
                        : "—"}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-b border-[#edf3f9] pb-2">
                    <dt className="text-[#718096]">Size</dt>
                    <dd className="font-medium text-[#172b45]">
                      {formatBytes(inspected.file_size_bytes)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-b border-[#edf3f9] pb-2">
                    <dt className="text-[#718096]">Status</dt>
                    <dd>
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${
                          getStatusBadge(inspected.ocr_status).cls
                        }`}
                      >
                        {getStatusBadge(inspected.ocr_status).label}
                      </span>
                    </dd>
                  </div>
                </dl>

                {inspected.notes && (
                  <div className="rounded-xl bg-[#f4f8fc] p-3 text-xs text-[#4a5a70]">
                    <span className="font-semibold text-[#172b45]">Notes:</span>{" "}
                    {inspected.notes}
                  </div>
                )}

                {inspected.ocr_text && (
                  <div>
                    <p className="mb-1 text-[11px] font-bold uppercase tracking-wider text-[#087fb9]">
                      Extracted Text (Unverified)
                    </p>
                    <pre className="max-h-36 overflow-auto rounded-xl border border-[#cfe1f1] bg-[#f8fbff] p-3 text-xs text-[#172b45] whitespace-pre-wrap">
                      {inspected.ocr_text}
                    </pre>
                  </div>
                )}

                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setPreviewModal(inspected)}
                    className="btn-secondary flex-1 py-2 text-xs"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Full View
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(inspected.id)}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-red-200 px-3.5 py-2 text-xs font-semibold text-red-600 hover:bg-red-50 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-1 flex-col items-center justify-center py-12 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f4f8fc] text-[#8c9db2]">
                  <FileImage className="h-6 w-6" />
                </div>
                <p className="mt-3 text-sm font-semibold text-[#172b45]">
                  No prescription selected
                </p>
                <p className="mt-1 max-w-[230px] text-xs text-[#718096]">
                  Upload an image or select a saved record below to inspect its details.
                </p>
              </div>
            )}
          </section>
        </div>

        {/* Saved Prescription Records table */}
        <section className="surface overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#edf3f9] px-6 py-4">
            <div>
              <h3 className="font-display text-base font-bold text-[#172b45]">
                Saved Prescriptions
              </h3>
              <p className="text-xs text-[#718096]">
                {prescriptions.length}{" "}
                {prescriptions.length === 1 ? "record" : "records"} stored in your account
              </p>
            </div>
          </div>

          {loadingList ? (
            <LoadingSpinner label="Loading saved prescriptions..." />
          ) : prescriptions.length === 0 ? (
            <div className="px-6 py-12 text-center text-sm text-[#718096]">
              No prescriptions saved yet. Upload your first JPG or PNG prescription above.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#f8fbff] text-[11px] font-semibold uppercase tracking-wider text-[#718096]">
                  <tr>
                    <th className="px-6 py-3">Prescription</th>
                    <th className="px-4 py-3 hidden sm:table-cell">Uploaded</th>
                    <th className="px-4 py-3 hidden md:table-cell">Size</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-6 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#edf3f9]">
                  {prescriptions.map((rx) => {
                    const badge = getStatusBadge(rx.ocr_status);
                    const isSelected = inspected?.id === rx.id;
                    return (
                      <tr
                        key={rx.id}
                        onClick={() => {
                          setUploadResult(null);
                          setActiveRx(rx);
                        }}
                        className={`cursor-pointer transition-colors ${
                          isSelected ? "bg-[#eaf4fb]/60" : "hover:bg-[#f8fbff]"
                        }`}
                      >
                        <td className="px-6 py-3.5">
                          <div className="flex items-center gap-3">
                            <img
                              src={rx.image_url}
                              alt=""
                              className="h-10 w-10 shrink-0 rounded-lg border border-[#e4ecf4] bg-white object-cover"
                            />
                            <div className="min-w-0">
                              <p className="truncate max-w-[200px] text-sm font-semibold text-[#172b45]">
                                {rx.original_filename}
                              </p>
                              {rx.notes && (
                                <p className="truncate max-w-[200px] text-xs text-[#718096]">
                                  {rx.notes}
                                </p>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="hidden sm:table-cell px-4 py-3.5 text-xs text-[#718096]">
                          {formatDate(rx.uploaded_at)}
                        </td>
                        <td className="hidden md:table-cell px-4 py-3.5 text-xs text-[#718096]">
                          {formatBytes(rx.file_size_bytes)}
                        </td>
                        <td className="px-4 py-3.5">
                          <span
                            className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                        </td>
                        <td
                          className="px-6 py-3.5 text-right"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => setPreviewModal(rx)}
                              className="rounded-lg p-1.5 text-[#087fb9] hover:bg-[#eaf4fb] cursor-pointer"
                              aria-label={`Inspect ${rx.original_filename}`}
                              title="Inspect"
                            >
                              <Eye className="h-4 w-4" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDelete(rx.id)}
                              className="rounded-lg p-1.5 text-[#718096] hover:bg-red-50 hover:text-red-600 cursor-pointer"
                              aria-label={`Delete ${rx.original_filename}`}
                              title="Delete"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <DisclaimerBanner text="Always verify prescription instructions directly with your prescribing doctor or licensed pharmacist. Do not rely on unverified automated text extraction." />
      </div>

      {/* Full-size preview modal */}
      {previewModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#172b45]/60 p-4 backdrop-blur-[2px]"
          onClick={() => setPreviewModal(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 border-b border-[#edf3f9] pb-3">
              <div>
                <h3 className="font-display text-lg font-bold text-[#172b45]">
                  {previewModal.original_filename}
                </h3>
                <p className="text-xs text-[#718096]">
                  {formatBytes(previewModal.file_size_bytes)} ·{" "}
                  {previewModal.image_width} × {previewModal.image_height} px
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewModal(null)}
                className="rounded-lg p-1.5 text-[#718096] hover:bg-[#f4f8fc] cursor-pointer"
                aria-label="Close modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="mt-4 overflow-hidden rounded-xl border border-[#e4ecf4] bg-[#f4f8fc] p-2">
              <img
                src={previewModal.image_url}
                alt={previewModal.original_filename}
                className="mx-auto max-h-[65vh] object-contain"
              />
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
