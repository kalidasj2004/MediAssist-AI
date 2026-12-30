/**
 * Centralized API helper for communicating with the Flask backend.
 * Uses relative /api paths (proxied by Vite in dev) and sends session cookies.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

async function request(endpoint, options = {}) {
  const { body, headers = {}, isFormData = false, ...rest } = options;

  const finalHeaders = { ...headers };
  if (!isFormData && body !== undefined) {
    finalHeaders["Content-Type"] = "application/json";
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${endpoint}`, {
      credentials: "include",
      headers: finalHeaders,
      body: isFormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
      ...rest,
    });
  } catch {
    throw new ApiError(
      "Unable to reach the backend server. Please confirm Flask is running on port 5000.",
      0
    );
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  }

  if (!response.ok) {
    const message =
      data?.error || data?.message || `Request failed with status ${response.status}.`;
    throw new ApiError(message, response.status, data);
  }

  return data;
}

export const api = {
  health: () => request("/health"),

  // Authentication
  register: (payload) => request("/auth/register", { method: "POST", body: payload }),
  login: (payload) => request("/auth/login", { method: "POST", body: payload }),
  logout: () => request("/auth/logout", { method: "POST" }),
  me: () => request("/auth/me"),

  // Dashboard
  getDashboardSummary: () => request("/dashboard/summary"),

  // Medicines
  getMedicines: (query = "", category = "all") => {
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (category && category !== "all") params.set("category", category);
    const qs = params.toString();
    return request(`/medicines${qs ? `?${qs}` : ""}`);
  },
  getMedicineSuggestions: (query = "") => {
    const q = query.trim();
    if (q.length < 2) return Promise.resolve({ suggestions: [] });
    return request(`/medicines/suggestions?q=${encodeURIComponent(q)}`);
  },
  getMedicineById: (id) => request(`/medicines/${id}`),

  // Prescriptions (Digital & Handwritten TrOCR)
  getPrescriptionCapabilities: () => request("/prescriptions/capabilities"),
  getPrescriptions: (type = "") =>
    request(`/prescriptions${type ? `?type=${encodeURIComponent(type)}` : ""}`),
  getPrescriptionById: (id) => request(`/prescriptions/${id}`),
  uploadPrescription: (formData) =>
    request("/prescriptions/upload", { method: "POST", body: formData, isFormData: true }),
  uploadDigitalPrescription: (formData) =>
    request("/prescriptions/digital/upload", { method: "POST", body: formData, isFormData: true }),
  uploadHandwrittenPrescription: (formData) =>
    request("/prescriptions/handwritten/upload", { method: "POST", body: formData, isFormData: true }),
  reparsePrescriptionText: (prescriptionId, ocrText) =>
    request(`/prescriptions/${prescriptionId}/reparse`, {
      method: "POST",
      body: { ocr_text: ocrText },
    }),
  updatePrescriptionMedicine: (prescriptionId, medId, payload) =>
    request(`/prescriptions/${prescriptionId}/medicines/${medId}`, {
      method: "PATCH",
      body: payload,
    }),
  addPrescriptionMedicine: (prescriptionId, payload) =>
    request(`/prescriptions/${prescriptionId}/medicines`, {
      method: "POST",
      body: payload,
    }),
  deletePrescriptionMedicine: (prescriptionId, medId) =>
    request(`/prescriptions/${prescriptionId}/medicines/${medId}`, {
      method: "DELETE",
    }),
  lookupPrescriptionMedicineOnline: (prescriptionId, medId, force = false) =>
    request(`/prescriptions/${prescriptionId}/medicines/${medId}/lookup`, {
      method: "POST",
      body: { force },
    }),
  lookupAllPrescriptionMedicinesOnline: (prescriptionId, force = false) =>
    request(`/prescriptions/${prescriptionId}/online-lookup`, {
      method: "POST",
      body: { force },
    }),
  confirmOnlineCandidate: (prescriptionId, medId, candidate) =>
    request(`/prescriptions/${prescriptionId}/medicines/${medId}/confirm-candidate`, {
      method: "POST",
      body: { candidate },
    }),
  getVerifiedPrescriptionMedicines: () => request("/prescriptions/verified-medicines"),
  deletePrescription: (id) => request(`/prescriptions/${id}`, { method: "DELETE" }),

  // Medical Reports & Smart Health Alerts (Automated Upload Pipeline)
  getReports: () => request("/reports"),
  getReportById: (id) => request(`/reports/${id}`),
  uploadAndAnalyzeReport: (formData) =>
    request("/reports/upload-analyze", {
      method: "POST",
      body: formData,
      isFormData: true,
    }),
  correctReportResult: (reportId, resultId, payload) =>
    request(`/reports/${reportId}/results/${resultId}`, {
      method: "PATCH",
      body: payload,
    }),
  deleteReport: (id) =>
    request(`/reports/${id}`, { method: "DELETE" }),
  compareReports: (previousId, currentId) =>
    request(`/reports/compare?previous_id=${encodeURIComponent(previousId)}&current_id=${encodeURIComponent(currentId)}`),
};
