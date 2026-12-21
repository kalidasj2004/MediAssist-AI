import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertOctagon,
  ArrowLeft,
  BookOpen,
  Cpu,
  FlaskConical,
  Link2,
  Package,
  ShieldAlert,
  Stethoscope,
  Tag,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import LoadingSpinner from "../components/LoadingSpinner.jsx";
import { api } from "../services/api.js";

function SectionCard({ id, number, title, icon: Icon, iconCls, borderCls = "border-[#e4ecf4]", bgCls = "bg-white", children }) {
  return (
    <section
      id={id}
      className={`rounded-2xl border ${borderCls} ${bgCls} p-5 sm:p-6 shadow-xs scroll-mt-24`}
    >
      <div className="flex items-center gap-2.5 mb-3">
        <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${iconCls}`}>
          <Icon className="h-4 w-4" />
        </div>
        <h2 className="font-display text-base font-bold text-[#172b45]">
          <span className="mr-1.5 text-xs font-semibold text-[#8c9db2]">{number}.</span>
          {title}
        </h2>
      </div>
      <div className="text-sm leading-relaxed text-[#334155]">{children}</div>
    </section>
  );
}

export default function MedicineDetailPage() {
  const { id } = useParams();
  const [medicine, setMedicine] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    api
      .getMedicineById(id)
      .then((data) => {
        if (active) setMedicine(data.medicine);
      })
      .catch((err) => {
        if (active) setError(err.message || "Could not load medicine details.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id]);

  const brands = medicine?.brand_names
    ? medicine.brand_names
        .split(",")
        .map((b) => b.trim())
        .filter(Boolean)
    : [];

  return (
    <Layout
      title={medicine ? medicine.name : "Medicine Details"}
      subtitle={
        medicine
          ? `${medicine.generic_name} · ${medicine.category}`
          : "Structured educational medicine reference"
      }
    >
      <div className="space-y-5">
        <Link
          to="/medicines"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#087fb9] hover:text-[#066a9b]"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Medicine Lookup
        </Link>

        {loading ? (
          <LoadingSpinner label="Loading medicine profile..." />
        ) : error || !medicine ? (
          <div className="surface p-10 text-center">
            <h2 className="font-display text-lg font-bold text-[#172b45]">
              Medicine not found
            </h2>
            <p className="mt-1 text-sm text-[#718096]">
              {error || "The requested medicine record could not be located."}
            </p>
            <Link to="/medicines" className="btn-primary mt-5">
              Return to Medicine Lookup
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 items-start">
            {/* Main 8 structured sections */}
            <div className="space-y-4 lg:col-span-8">
              {/* Top hero overview */}
              <div className="surface p-6 sm:p-7">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex rounded-full bg-[#e7f6f4] px-3 py-1 text-xs font-semibold text-[#079d91]">
                    {medicine.category}
                  </span>
                  <span className="inline-flex rounded-full bg-[#eaf4fb] px-3 py-1 text-xs font-semibold text-[#087fb9]">
                    Educational Reference
                  </span>
                </div>

                <h1 className="mt-3 font-display text-3xl font-bold tracking-tight text-[#172b45]">
                  {medicine.name}
                </h1>
                <p className="mt-1 text-sm text-[#718096]">
                  Generic name:{" "}
                  <span className="font-semibold text-[#172b45]">
                    {medicine.generic_name}
                  </span>
                </p>

                {brands.length > 0 && (
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#718096]">
                      <Tag className="h-3.5 w-3.5" />
                      Recognized Brands:
                    </span>
                    {brands.map((b) => (
                      <span
                        key={b}
                        className="rounded-lg bg-[#f4f8fc] px-2.5 py-1 text-xs font-medium text-[#172b45] ring-1 ring-[#dce7f2]"
                      >
                        {b}
                      </span>
                    ))}
                  </div>
                )}

                {medicine.dosage_forms && (
                  <div className="mt-4 flex items-start gap-2 text-xs text-[#4a5a70]">
                    <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-[#079d91]" />
                    <span>
                      <strong className="text-[#172b45]">Available Dosage Forms:</strong>{" "}
                      {medicine.dosage_forms}
                    </span>
                  </div>
                )}
              </div>

              <SectionCard
                id="overview"
                number="1"
                title="Overview"
                icon={Stethoscope}
                iconCls="bg-[#eaf4fb] text-[#087fb9]"
              >
                <p>{medicine.general_purpose}</p>
              </SectionCard>

              <SectionCard
                id="uses"
                number="2"
                title="Uses"
                icon={BookOpen}
                iconCls="bg-[#e7f6f4] text-[#079d91]"
              >
                <p>{medicine.common_uses}</p>
              </SectionCard>

              <SectionCard
                id="mechanism"
                number="3"
                title="How It Works"
                icon={Cpu}
                iconCls="bg-[#eaf4fb] text-[#087fb9]"
              >
                <p>
                  {medicine.mechanism_of_action ||
                    "General mechanism information is currently being curated. Consult a licensed pharmacist or doctor."}
                </p>
              </SectionCard>

              <SectionCard
                id="side-effects"
                number="4"
                title="Side Effects"
                icon={AlertCircle}
                iconCls="bg-amber-100 text-amber-700"
                borderCls="border-amber-200/80"
                bgCls="bg-amber-50/30"
              >
                <p>{medicine.side_effects}</p>
              </SectionCard>

              <SectionCard
                id="precautions"
                number="5"
                title="Precautions"
                icon={ShieldAlert}
                iconCls="bg-orange-100 text-orange-700"
                borderCls="border-orange-200/80"
                bgCls="bg-orange-50/25"
              >
                <p>{medicine.precautions}</p>
              </SectionCard>

              <SectionCard
                id="contraindications"
                number="6"
                title="Contraindications"
                icon={AlertOctagon}
                iconCls="bg-red-100 text-red-700"
                borderCls="border-red-200/80"
                bgCls="bg-red-50/30"
              >
                <p>
                  {medicine.contraindications ||
                    "Do not use without confirming suitability with a qualified doctor, especially if you have allergies, pregnancy, or chronic organ conditions."}
                </p>
              </SectionCard>

              <SectionCard
                id="interactions"
                number="7"
                title="Drug Interactions"
                icon={Link2}
                iconCls="bg-indigo-100 text-indigo-700"
                borderCls="border-indigo-200/70"
                bgCls="bg-indigo-50/25"
              >
                <p>
                  {medicine.drug_interactions ||
                    "Always share your full list of prescription medicines, OTC drugs, and supplements with your doctor or pharmacist before combining."}
                </p>
              </SectionCard>

              <SectionCard
                id="storage"
                number="8"
                title="Storage"
                icon={Package}
                iconCls="bg-slate-100 text-[#4a5a70]"
              >
                <p>
                  {medicine.storage_info ||
                    "Store in a cool, dry place below 25–30°C away from direct light, moisture, and out of reach of children."}
                </p>
              </SectionCard>
            </div>

            {/* Sticky right navigation & safety sidebar */}
            <aside className="space-y-4 lg:col-span-4 lg:sticky lg:top-20">
              <div className="surface p-5">
                <h3 className="font-display text-sm font-bold text-[#172b45]">
                  Jump to Section
                </h3>
                <ul className="mt-3 space-y-1 text-xs">
                  {[
                    ["#overview", "1. Overview"],
                    ["#uses", "2. Uses"],
                    ["#mechanism", "3. How It Works"],
                    ["#side-effects", "4. Side Effects"],
                    ["#precautions", "5. Precautions"],
                    ["#contraindications", "6. Contraindications"],
                    ["#interactions", "7. Drug Interactions"],
                    ["#storage", "8. Storage"],
                  ].map(([href, label]) => (
                    <li key={href}>
                      <a
                        href={href}
                        className="block rounded-lg px-2.5 py-1.5 font-medium text-[#4a5a70] hover:bg-[#eaf4fb] hover:text-[#087fb9]"
                      >
                        {label}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="surface p-5 space-y-3">
                <h3 className="font-display text-sm font-bold text-[#172b45]">
                  Educational vs. Personal Advice
                </h3>
                <p className="text-xs leading-relaxed text-[#718096]">
                  This page presents general pharmacological facts for learning. It{" "}
                  <strong className="text-[#172b45]">does not</strong> recommend a dose for
                  your age, weight, lab results, or medical history.
                </p>
                <DisclaimerBanner compact text={medicine.disclaimer} />
                <p className="text-[11px] text-[#8c9db2] pt-1 border-t border-[#edf3f9]">
                  {medicine.source_note}
                </p>
              </div>
            </aside>
          </div>
        )}
      </div>
    </Layout>
  );
}
