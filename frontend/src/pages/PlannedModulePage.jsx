import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  ClipboardList,
  FileSearch,
  FileText,
  Info,
  Pill,
  Repeat2,
  ShieldAlert,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";

const FEATURE_INFO = {
  "manual-entry": {
    title: "Manual Entry",
    icon: ClipboardList,
    subtitle: "Record medicine details, dosage schedules, and symptoms manually",
    summary:
      "When a prescription is handwritten or difficult to photograph clearly, Manual Entry lets you record medicine names, dosages, and notes cleanly alongside your uploaded records.",
    capabilities: [
      "Add structured medicine entries with frequency and duration notes.",
      "Link manual notes with saved prescription images in your account.",
      "Review everything cleanly before speaking with a pharmacist or doctor.",
    ],
  },
  "drug-interactions": {
    title: "Drug Interaction Checker",
    icon: ShieldAlert,
    subtitle: "Check potential interactions between medicines before combining them",
    summary:
      "Review curated drug-to-drug interaction summaries to understand whether medicines may affect each other and when to seek professional verification.",
    capabilities: [
      "Compare two or more medicines side by side in a single view.",
      "See clear severity categories with plain-language explanations.",
      "Receive practical guidance on consulting your doctor or pharmacist.",
    ],
  },
  "medical-reports": {
    title: "Medical Reports",
    icon: FileText,
    subtitle: "Organize lab reports and translate medical terms into plain language",
    summary:
      "Upload diagnostic reports to keep key lab parameters organized and read clear, non-diagnostic explanations of unfamiliar medical terminology.",
    capabilities: [
      "View extracted lab markers alongside general reference ranges.",
      "Understand common clinical terms without confusing jargon.",
      "Store personal report summaries privately inside your account.",
    ],
  },
  alternatives: {
    title: "Alternative Medicines",
    icon: Repeat2,
    subtitle: "Compare generic equivalents and active ingredient compositions",
    summary:
      "Explore educational information about medicines sharing the same active ingredient, paired with clear warnings emphasizing professional verification before substituting any prescription.",
    capabilities: [
      "Identify generic equivalents matching the same active salt composition.",
      "Review key safety precautions before considering alternatives.",
      "Prepare clear questions for your licensed pharmacist.",
    ],
  },
};

export default function PlannedModulePage() {
  const { moduleKey } = useParams();
  const info = FEATURE_INFO[moduleKey] || FEATURE_INFO["drug-interactions"];
  const Icon = info.icon;

  return (
    <Layout title={info.title} subtitle={info.subtitle}>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="surface p-6 sm:p-8 lg:col-span-8">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#eaf4fb] text-[#087fb9]">
              <Icon className="h-6 w-6" />
            </div>
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#4a5a70] ring-1 ring-slate-200">
                <Info className="h-3 w-3" />
                Currently Unavailable
              </span>
              <h2 className="mt-2 font-display text-2xl font-bold text-[#172b45]">
                {info.title}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[#718096]">{info.summary}</p>
            </div>
          </div>

          <div className="mt-6 rounded-xl border border-[#e4ecf4] bg-[#f8fbff] p-5">
            <h3 className="font-display text-sm font-bold text-[#172b45]">
              Key Capabilities
            </h3>
            <ul className="mt-3 space-y-2.5">
              {info.capabilities.map((item) => (
                <li
                  key={item}
                  className="flex items-start gap-2.5 text-sm text-[#4a5a70]"
                >
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#079d91]" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="mt-6">
            <DisclaimerBanner compact />
          </div>
        </section>

        {/* Right sidebar actions */}
        <aside className="space-y-4 lg:col-span-4">
          <div className="surface p-6">
            <h3 className="font-display text-sm font-bold text-[#172b45]">
              Available Tools
            </h3>
            <p className="mt-1 text-xs text-[#718096]">
              Continue exploring your active MediAssist AI tools below.
            </p>
            <div className="mt-4 space-y-2.5">
              <Link to="/medicines" className="btn-primary w-full justify-start">
                <Pill className="h-4 w-4" />
                Medicine Lookup
              </Link>
              <Link to="/prescriptions" className="btn-secondary w-full justify-start">
                <FileSearch className="h-4 w-4" />
                Prescription Analysis
              </Link>
              <Link
                to="/dashboard"
                className="btn-secondary w-full justify-start text-[#4a5a70]"
              >
                <ArrowLeft className="h-4 w-4" />
                Back to Dashboard
              </Link>
            </div>
          </div>
        </aside>
      </div>
    </Layout>
  );
}
