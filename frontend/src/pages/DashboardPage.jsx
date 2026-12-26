import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  ClipboardList,
  Clock,
  FileSearch,
  FileText,
  FolderHeart,
  LogIn,
  LogOut,
  Pill,
  Repeat2,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
  UserCheck,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import LoadingSpinner from "../components/LoadingSpinner.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../services/api.js";

function formatTimestamp(ts) {
  if (!ts) return "";
  const iso = ts.includes("T") ? ts : `${ts.replace(" ", "T")}Z`;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return ts;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getActivityVisual(actionType) {
  switch (actionType) {
    case "medicine_search":
      return { icon: Search, cls: "bg-[#eaf4fb] text-[#087fb9]" };
    case "prescription_uploaded":
      return { icon: Upload, cls: "bg-[#e7f6f4] text-[#079d91]" };
    case "prescription_deleted":
      return { icon: Trash2, cls: "bg-red-50 text-red-600" };
    case "report_analyzed":
      return { icon: FileText, cls: "bg-[#e7f6f4] text-[#079d91]" };
    case "report_deleted":
      return { icon: Trash2, cls: "bg-red-50 text-red-600" };
    case "login":
      return { icon: LogIn, cls: "bg-slate-100 text-[#172b45]" };
    case "logout":
      return { icon: LogOut, cls: "bg-slate-100 text-[#718096]" };
    case "account_created":
      return { icon: UserCheck, cls: "bg-[#eaf4fb] text-[#087fb9]" };
    default:
      return { icon: Activity, cls: "bg-slate-100 text-[#718096]" };
  }
}

const QUICK_ACCESS = [
  {
    title: "Medicine Lookup",
    desc: "Search uses, side effects, and safety precautions.",
    to: "/medicines",
    icon: Pill,
    iconBg: "bg-[#eaf4fb] text-[#087fb9]",
    available: true,
    cta: "Explore",
  },
  {
    title: "Prescription Analysis",
    desc: "Upload and inspect prescription images securely.",
    to: "/prescriptions",
    icon: FileSearch,
    iconBg: "bg-[#e7f6f4] text-[#079d91]",
    available: true,
    cta: "Analyze",
  },
  {
    title: "Drug Interaction Checker",
    desc: "Review potential interactions between medicines.",
    to: "/planned/drug-interactions",
    icon: ShieldAlert,
    iconBg: "bg-slate-100 text-[#718096]",
    available: false,
    cta: "Details",
  },
  {
    title: "Medical Report Analysis",
    desc: "Detect abnormal lab values with safe guidance.",
    to: "/medical-reports",
    icon: FileText,
    iconBg: "bg-[#e7f6f4] text-[#079d91]",
    available: true,
    cta: "Analyze Reports",
  },
];

export default function DashboardPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .getDashboardSummary()
      .then((data) => {
        if (active) setSummary(data);
      })
      .catch((err) => {
        if (active) setError(err.message || "Failed to load dashboard overview.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const firstName = user?.full_name?.split(" ")[0] || "there";

  return (
    <Layout
      title="Dashboard"
      subtitle={`Welcome back, ${firstName}. Here is your healthcare overview.`}
    >
      <div className="space-y-6">
        {/* Clean asymmetric Welcome Hero (no heavy dark gradient wall) */}
        <section className="surface relative overflow-hidden p-6 sm:p-8">
          <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="inline-flex items-center gap-2 rounded-full bg-[#e7f6f4] px-3 py-1 text-[11.5px] font-semibold text-[#079d91]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#079d91]" />
                MediAssist AI Workspace
              </div>

              <h2 className="mt-4 font-display text-3xl font-bold tracking-tight text-[#172b45] sm:text-[34px] sm:leading-[1.15]">
                Your Health Information, Simplified.
              </h2>
              <p className="mt-3 max-w-xl text-[15px] leading-relaxed text-[#718096]">
                Explore medicines, understand prescriptions, and get clear explanations of
                medical information in one secure healthcare workspace.
              </p>

              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Link to="/prescriptions" className="btn-primary">
                  <FileSearch className="h-4 w-4" />
                  Analyze Prescription
                </Link>
                <Link to="/medicines" className="btn-secondary">
                  <Pill className="h-4 w-4" />
                  Explore Medicines
                </Link>
              </div>
            </div>

            {/* Minimal abstract medical AI graphic */}
            <div className="hidden lg:flex lg:col-span-5 justify-end">
              <svg
                viewBox="0 0 360 220"
                fill="none"
                className="w-full max-w-[340px]"
                aria-hidden="true"
              >
                <defs>
                  <linearGradient id="rxCardGrad" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0%" stopColor="#eaf4fb" />
                    <stop offset="100%" stopColor="#e7f6f4" />
                  </linearGradient>
                </defs>
                {/* Soft ambient frame */}
                <rect x="20" y="10" width="320" height="200" rx="28" fill="url(#rxCardGrad)" />
                {/* Subtle orbital rings */}
                <circle cx="180" cy="110" r="78" stroke="#087fb9" strokeOpacity="0.14" strokeWidth="1.5" strokeDasharray="4 6" />
                <circle cx="180" cy="110" r="54" stroke="#079d91" strokeOpacity="0.18" strokeWidth="1.5" />
                {/* Floating document card */}
                <rect x="118" y="48" width="124" height="124" rx="18" fill="#ffffff" stroke="#dce9f5" strokeWidth="1.5" />
                {/* Medical cross badge */}
                <rect x="138" y="68" width="34" height="34" rx="10" fill="#eaf4fb" />
                <path d="M155 77v16M147 85h16" stroke="#087fb9" strokeWidth="2.8" strokeLinecap="round" />
                {/* Structured lines representing prescription clarity */}
                <rect x="182" y="75" width="42" height="7" rx="3.5" fill="#172b45" fillOpacity="0.8" />
                <rect x="182" y="88" width="28" height="6" rx="3" fill="#718096" fillOpacity="0.4" />
                <rect x="138" y="118" width="86" height="7" rx="3.5" fill="#079d91" fillOpacity="0.35" />
                <rect x="138" y="133" width="68" height="7" rx="3.5" fill="#087fb9" fillOpacity="0.22" />
                <rect x="138" y="148" width="50" height="7" rx="3.5" fill="#e4ecf4" />
                {/* Floating pulse nodes */}
                <circle cx="72" cy="70" r="14" fill="#ffffff" stroke="#d9eaf7" strokeWidth="1.5" />
                <path d="M65 70h4l2-4 3 8 2-4h3" stroke="#079d91" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                <circle cx="288" cy="146" r="14" fill="#ffffff" stroke="#d9eaf7" strokeWidth="1.5" />
                <circle cx="288" cy="146" r="5" fill="#087fb9" fillOpacity="0.85" />
              </svg>
            </div>
          </div>
        </section>

        {/* Quick Access 4-tile strip */}
        <section>
          <div className="mb-3.5 flex items-center justify-between">
            <h3 className="font-display text-sm font-bold uppercase tracking-wider text-[#718096]">
              Quick Access
            </h3>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {QUICK_ACCESS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.title}
                  to={item.to}
                  className="surface-interactive flex h-full flex-col p-5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div
                      className={`flex h-10 w-10 items-center justify-center rounded-xl ${item.iconBg}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                    {!item.available && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10.5px] font-medium text-[#718096]">
                        Unavailable
                      </span>
                    )}
                  </div>
                  <h4 className="mt-4 font-display text-[15px] font-bold text-[#172b45]">
                    {item.title}
                  </h4>
                  <p className="mt-1 flex-1 text-[12.5px] leading-relaxed text-[#718096]">
                    {item.desc}
                  </p>
                  <div className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-[#087fb9]">
                    <span className={item.available ? "text-[#087fb9]" : "text-[#718096]"}>
                      {item.cta}
                    </span>
                    <ArrowUpRight
                      className={`h-3.5 w-3.5 ${item.available ? "text-[#087fb9]" : "text-[#718096]"}`}
                    />
                  </div>
                </Link>
              );
            })}
          </div>
        </section>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <LoadingSpinner label="Loading activity overview..." />
        ) : (
          /* Main 2:1 Split Workspace: Overview + Additional Tools | Recent Activity Timeline */
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Left column (8 cols) */}
            <div className="space-y-6 lg:col-span-7 xl:col-span-8">
              {/* Activity Overview metrics */}
              <section className="surface p-6">
                <div className="mb-5 flex items-center justify-between">
                  <div>
                    <h3 className="font-display text-base font-bold text-[#172b45]">
                      Activity Overview
                    </h3>
                    <p className="text-xs text-[#718096]">
                      Live summary from your MediAssist AI account
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <div className="rounded-xl bg-[#f4f8fc] p-4 border border-[#e8f0f8]">
                    <div className="flex items-center gap-2 text-[#087fb9]">
                      <Pill className="h-4 w-4" />
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#718096]">
                        Medicines
                      </span>
                    </div>
                    <p className="mt-2.5 font-display text-2xl font-bold text-[#172b45]">
                      {summary?.stats?.medicines_indexed ?? 0}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#718096]">Available</p>
                  </div>

                  <div className="rounded-xl bg-[#f4f8fc] p-4 border border-[#e8f0f8]">
                    <div className="flex items-center gap-2 text-[#079d91]">
                      <FileSearch className="h-4 w-4" />
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#718096]">
                        Prescriptions
                      </span>
                    </div>
                    <p className="mt-2.5 font-display text-2xl font-bold text-[#172b45]">
                      {summary?.stats?.prescriptions_uploaded ?? 0}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#718096]">Analyzed</p>
                  </div>

                  <div className="rounded-xl bg-[#f4f8fc] p-4 border border-[#e8f0f8]">
                    <div className="flex items-center gap-2 text-[#087fb9]">
                      <FolderHeart className="h-4 w-4" />
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#718096]">
                        Records
                      </span>
                    </div>
                    <p className="mt-2.5 font-display text-2xl font-bold text-[#172b45]">
                      {summary?.stats?.saved_records ?? summary?.stats?.prescriptions_uploaded ?? 0}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#718096]">Saved</p>
                  </div>

                  <div className="rounded-xl bg-[#f4f8fc] p-4 border border-[#e8f0f8]">
                    <div className="flex items-center gap-2 text-[#079d91]">
                      <Activity className="h-4 w-4" />
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#718096]">
                        Activities
                      </span>
                    </div>
                    <p className="mt-2.5 font-display text-2xl font-bold text-[#172b45]">
                      {summary?.stats?.activities_recorded ?? 0}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#718096]">Recorded</p>
                  </div>
                </div>
              </section>

              {/* Compact Secondary Tools List (breaks card-grid monotony) */}
              <section className="surface overflow-hidden">
                <div className="border-b border-[#edf3f9] px-6 py-4">
                  <h3 className="font-display text-base font-bold text-[#172b45]">
                    Additional Services
                  </h3>
                  <p className="text-xs text-[#718096]">
                    Supplementary healthcare tools in the MediAssist AI platform
                  </p>
                </div>

                <div className="divide-y divide-[#edf3f9]">
                  <Link
                    to="/planned/alternatives"
                    className="flex items-center justify-between gap-4 px-6 py-4 transition-colors hover:bg-[#f8fbff]"
                  >
                    <div className="flex items-center gap-4 min-w-0">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-[#718096]">
                        <Repeat2 className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-[#172b45]">
                          Alternative Medicines
                        </p>
                        <p className="truncate text-xs text-[#718096]">
                          Explore generic equivalents and pharmacist verification guidance.
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="hidden sm:inline rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-[#718096]">
                        Unavailable
                      </span>
                      <ArrowRight className="h-4 w-4 text-[#9aaaba]" />
                    </div>
                  </Link>

                  <Link
                    to="/planned/manual-entry"
                    className="flex items-center justify-between gap-4 px-6 py-4 transition-colors hover:bg-[#f8fbff]"
                  >
                    <div className="flex items-center gap-4 min-w-0">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-[#718096]">
                        <ClipboardList className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-[#172b45]">
                          Manual Prescription Entry
                        </p>
                        <p className="truncate text-xs text-[#718096]">
                          Record medicine names, dosages, and symptoms manually.
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <span className="hidden sm:inline rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-[#718096]">
                        Unavailable
                      </span>
                      <ArrowRight className="h-4 w-4 text-[#9aaaba]" />
                    </div>
                  </Link>
                </div>
              </section>
            </div>

            {/* Right column: Recent Activity Timeline (4 cols) */}
            <section className="surface flex flex-col p-6 lg:col-span-5 xl:col-span-4">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="font-display text-base font-bold text-[#172b45]">
                    Recent Activity
                  </h3>
                  <p className="text-xs text-[#718096]">Your latest account events</p>
                </div>
                <Clock className="h-4 w-4 text-[#8c9db2]" />
              </div>

              {summary?.recent_activity?.length ? (
                <ul className="space-y-4">
                  {summary.recent_activity.map((item) => {
                    const { icon: Icon, cls } = getActivityVisual(item.action_type);
                    return (
                      <li key={item.id} className="flex items-start gap-3">
                        <div
                          className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${cls}`}
                        >
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="text-[13px] font-medium leading-snug text-[#172b45]">
                            {item.description}
                          </p>
                          <p className="mt-0.5 text-[11px] text-[#718096]">
                            {formatTimestamp(item.created_at)}
                          </p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f4f8fc] text-[#8c9db2]">
                    <Activity className="h-5 w-5" />
                  </div>
                  <p className="mt-3 text-sm font-semibold text-[#172b45]">
                    No activity yet
                  </p>
                  <p className="mt-1 max-w-[220px] text-xs text-[#718096]">
                    Search for a medicine or upload a prescription to see your timeline here.
                  </p>
                </div>
              )}
            </section>
          </div>
        )}

        <DisclaimerBanner />
      </div>
    </Layout>
  );
}
