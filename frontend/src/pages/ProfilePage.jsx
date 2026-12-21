import { useEffect, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  Mail,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../services/api.js";

export default function ProfilePage() {
  const { user } = useAuth();
  const [health, setHealth] = useState(null);

  useEffect(() => {
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const initials =
    user?.full_name
      ?.split(" ")
      .filter(Boolean)
      .map((w) => w[0])
      .slice(0, 2)
      .join("")
      .toUpperCase() || "U";

  const createdDate = user?.created_at
    ? new Date(`${user.created_at.replace(" ", "T")}Z`).toLocaleDateString(undefined, {
        year: "numeric",
        month: "long",
        day: "numeric",
      })
    : "—";

  return (
    <Layout
      title="My Profile"
      subtitle="Manage your personal account details and security settings"
    >
      <div className="space-y-6">
        {/* Profile Header Card */}
        <section className="surface p-6 sm:p-8">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-4">
              <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#087fb9] to-[#079d91] font-display text-xl font-bold text-white shadow-sm">
                {initials}
              </div>
              <div>
                <h2 className="font-display text-2xl font-bold text-[#172b45]">
                  {user?.full_name}
                </h2>
                <p className="mt-0.5 text-sm text-[#718096]">{user?.email}</p>
              </div>
            </div>

            <div className="inline-flex w-fit items-center gap-2 rounded-full bg-[#e7f6f4] px-3.5 py-1.5 text-xs font-semibold text-[#079d91]">
              <ShieldCheck className="h-4 w-4" />
              Protected Account
            </div>
          </div>
        </section>

        {/* Two-column details */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="surface p-6">
            <h3 className="font-display text-base font-bold text-[#172b45]">
              Account Information
            </h3>
            <p className="mt-0.5 text-xs text-[#718096]">
              Details associated with your MediAssist AI workspace
            </p>

            <dl className="mt-5 divide-y divide-[#edf3f9] text-sm">
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="flex items-center gap-2 text-[#718096]">
                  <UserRound className="h-4 w-4" />
                  Full Name
                </dt>
                <dd className="font-medium text-[#172b45]">{user?.full_name}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="flex items-center gap-2 text-[#718096]">
                  <Mail className="h-4 w-4" />
                  Email Address
                </dt>
                <dd className="font-medium text-[#172b45]">{user?.email}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="flex items-center gap-2 text-[#718096]">
                  <Calendar className="h-4 w-4" />
                  Member Since
                </dt>
                <dd className="font-medium text-[#172b45]">{createdDate}</dd>
              </div>
              <div className="flex items-center justify-between gap-4 py-3">
                <dt className="flex items-center gap-2 text-[#718096]">
                  <ShieldCheck className="h-4 w-4" />
                  Security
                </dt>
                <dd className="font-medium text-[#079d91]">
                  Encrypted password &amp; session
                </dd>
              </div>
            </dl>
          </section>

          <section className="surface p-6">
            <h3 className="font-display text-base font-bold text-[#172b45]">
              Service Status
            </h3>
            <p className="mt-0.5 text-xs text-[#718096]">
              Real-time status of your MediAssist AI services
            </p>

            {health ? (
              <dl className="mt-5 space-y-3 text-sm">
                <div className="flex items-center justify-between rounded-xl border border-[#bde6e1] bg-[#e7f6f4] px-4 py-3 text-[#0b5c55]">
                  <dt className="flex items-center gap-2 font-semibold">
                    <CheckCircle2 className="h-4 w-4 text-[#079d91]" />
                    Platform Status
                  </dt>
                  <dd className="text-xs font-bold uppercase tracking-wider">Online</dd>
                </div>
                <div className="flex items-center justify-between border-b border-[#edf3f9] px-1 py-2.5">
                  <dt className="text-[#718096]">Records Database</dt>
                  <dd className="font-medium capitalize text-[#172b45]">
                    {health.database}
                  </dd>
                </div>
                <div className="flex items-center justify-between border-b border-[#edf3f9] px-1 py-2.5">
                  <dt className="text-[#718096]">Medicines Available</dt>
                  <dd className="font-medium text-[#172b45]">
                    {health.medicine_records}
                  </dd>
                </div>
                <div className="flex items-center justify-between px-1 py-2.5">
                  <dt className="text-[#718096]">Automated Text Extraction</dt>
                  <dd className="font-medium text-[#172b45]">
                    {health.ocr?.available ? "Available" : "Unavailable"}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="mt-5 text-sm text-[#718096]">Checking service status...</p>
            )}
          </section>
        </div>

        <DisclaimerBanner compact />
      </div>
    </Layout>
  );
}
