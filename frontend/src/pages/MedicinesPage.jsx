import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  FlaskConical,
  Pill,
  Search,
  ShieldAlert,
  Stethoscope,
  Tag,
} from "lucide-react";
import Layout from "../components/Layout.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";
import LoadingSpinner from "../components/LoadingSpinner.jsx";
import { api } from "../services/api.js";

export default function MedicinesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const initialQuery = searchParams.get("q") || "";

  const [query, setQuery] = useState(initialQuery);
  const [appliedQuery, setAppliedQuery] = useState(initialQuery);
  const [category, setCategory] = useState("all");
  const [categoryCounts, setCategoryCounts] = useState([]);
  const [medicines, setMedicines] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Search suggestions state
  const [suggestions, setSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const searchWrapRef = useRef(null);

  useEffect(() => {
    const urlQ = searchParams.get("q") || "";
    if (urlQ !== appliedQuery) {
      setQuery(urlQ);
      setAppliedQuery(urlQ);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // Close suggestions dropdown on outside click
  useEffect(() => {
    const onDocClick = (e) => {
      if (searchWrapRef.current && !searchWrapRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  // Debounced autocomplete suggestions
  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .getMedicineSuggestions(trimmed)
        .then((data) => setSuggestions(data.suggestions || []))
        .catch(() => setSuggestions([]));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [query]);

  const fetchMedicines = useCallback(async (searchTerm, selectedCategory) => {
    setLoading(true);
    setError("");
    try {
      const data = await api.getMedicines(searchTerm, selectedCategory);
      const list = data.medicines || [];
      setMedicines(list);
      setCategoryCounts(data.category_counts || []);
      setSelected((prev) => {
        if (prev && list.some((m) => m.id === prev.id)) return prev;
        return list[0] || null;
      });
    } catch (err) {
      setError(err.message || "Unable to fetch medicine information.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMedicines(appliedQuery, category);
  }, [appliedQuery, category, fetchMedicines]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setShowSuggestions(false);
    const trimmed = query.trim();
    setAppliedQuery(trimmed);
    if (trimmed) setSearchParams({ q: trimmed });
    else setSearchParams({});
  };

  const handleClear = () => {
    setQuery("");
    setAppliedQuery("");
    setCategory("all");
    setSuggestions([]);
    setShowSuggestions(false);
    setSearchParams({});
  };

  const brandList = (brands) =>
    brands
      ? brands
          .split(",")
          .map((b) => b.trim())
          .filter(Boolean)
          .slice(0, 4)
      : [];

  return (
    <Layout
      title="Medicine Lookup"
      subtitle="Search by medicine name, generic ingredient, Indian brand name, or category"
    >
      <div className="space-y-5">
        {/* Search + Autocomplete + Category filter */}
        <section className="surface p-4 sm:p-5">
          <form
            onSubmit={handleSearchSubmit}
            className="flex flex-col gap-3 md:flex-row md:items-center"
          >
            <div className="relative flex-1" ref={searchWrapRef}>
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8c9db2]" />
              <input
                type="text"
                value={query}
                onFocus={() => setShowSuggestions(true)}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setShowSuggestions(true);
                }}
                placeholder="Search e.g. Dolo 650, Pan 40, Paracetamol, Azithromycin, diabetes..."
                className="h-11 w-full rounded-xl border border-[#dce7f2] bg-[#f4f8fc] pl-10 pr-4 text-sm text-[#172b45] placeholder:text-[#8c9db2] transition-all focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10"
                autoComplete="off"
              />

              {/* Live search suggestions */}
              {showSuggestions && suggestions.length > 0 && (
                <ul className="absolute left-0 right-0 top-[calc(100%+6px)] z-30 max-h-80 overflow-y-auto rounded-xl border border-[#dce7f2] bg-white p-1.5 shadow-xl shadow-[#172b45]/10">
                  {suggestions.map((s) => (
                    <li key={s.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setShowSuggestions(false);
                          navigate(`/medicines/${s.id}`);
                        }}
                        className="flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left transition-colors hover:bg-[#eaf4fb] cursor-pointer"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#172b45]">
                            {s.name}
                          </p>
                          <p className="truncate text-[11.5px] text-[#718096]">
                            {s.generic_name}
                            {s.brand_names ? ` · ${s.brand_names}` : ""}
                          </p>
                        </div>
                        <span className="shrink-0 rounded-full bg-[#f4f8fc] px-2 py-0.5 text-[10.5px] font-medium text-[#4a5a70]">
                          {s.category}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              aria-label="Filter by medicine category"
              className="h-11 rounded-xl border border-[#dce7f2] bg-[#f4f8fc] px-3.5 text-sm text-[#172b45] focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10 md:w-64"
            >
              <option value="all">All Categories</option>
              {categoryCounts.map((cat) => (
                <option key={cat.name} value={cat.name}>
                  {cat.name} ({cat.count})
                </option>
              ))}
            </select>

            <div className="flex gap-2">
              <button type="submit" className="btn-primary h-11 flex-1 md:flex-none px-5">
                Search
              </button>
              {(appliedQuery || category !== "all" || query) && (
                <button
                  type="button"
                  onClick={handleClear}
                  className="btn-secondary h-11 px-4"
                >
                  Clear
                </button>
              )}
            </div>
          </form>
        </section>

        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <LoadingSpinner label="Searching medicine catalogue..." />
        ) : medicines.length === 0 ? (
          <div className="surface flex flex-col items-center justify-center p-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f4f8fc] text-[#8c9db2]">
              <Pill className="h-6 w-6" />
            </div>
            <h3 className="mt-3 font-display text-base font-bold text-[#172b45]">
              No matching medicines found
            </h3>
            <p className="mt-1 max-w-md text-sm text-[#718096]">
              Try searching by generic ingredient, common Indian brand name (like
              &ldquo;Dolo&rdquo; or &ldquo;Pan 40&rdquo;), or symptom.
            </p>
            <button type="button" onClick={handleClear} className="btn-primary mt-5">
              Show All Medicines
            </button>
          </div>
        ) : (
          /* Master-detail workspace */
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 items-start">
            {/* Left scrollable list */}
            <div className="surface overflow-hidden lg:col-span-5 xl:col-span-4">
              <div className="border-b border-[#edf3f9] px-4 py-3 flex items-center justify-between text-xs font-semibold text-[#718096]">
                <span>
                  {medicines.length} {medicines.length === 1 ? "medicine" : "medicines"}
                </span>
                {category !== "all" && (
                  <span className="truncate max-w-[160px] text-[#087fb9]">{category}</span>
                )}
              </div>
              <ul className="max-h-[680px] divide-y divide-[#edf3f9] overflow-y-auto">
                {medicines.map((med) => {
                  const isActive = selected?.id === med.id;
                  return (
                    <li key={med.id}>
                      <button
                        type="button"
                        onClick={() => setSelected(med)}
                        className={`w-full px-4 py-3.5 text-left transition-colors cursor-pointer ${
                          isActive
                            ? "bg-[#eaf4fb] border-l-[3px] border-[#087fb9]"
                            : "hover:bg-[#f8fbff] border-l-[3px] border-transparent"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p
                            className={`text-sm font-semibold ${
                              isActive ? "text-[#087fb9]" : "text-[#172b45]"
                            }`}
                          >
                            {med.name}
                          </p>
                          <Pill
                            className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
                              isActive ? "text-[#087fb9]" : "text-[#9cb3c9]"
                            }`}
                          />
                        </div>
                        <p className="mt-0.5 truncate text-xs text-[#718096]">
                          {med.generic_name}
                        </p>
                        {med.brand_names && (
                          <p className="mt-1 truncate text-[11px] text-[#4a5a70]">
                            Brands: {med.brand_names}
                          </p>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>

            {/* Right clinical preview pane */}
            {selected && (
              <article className="surface p-6 sm:p-7 lg:col-span-7 xl:col-span-8 lg:sticky lg:top-20">
                <div className="flex flex-col gap-4 border-b border-[#edf3f9] pb-5 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <span className="inline-flex rounded-full bg-[#e7f6f4] px-3 py-1 text-xs font-semibold text-[#079d91]">
                      {selected.category}
                    </span>
                    <h2 className="mt-3 font-display text-2xl font-bold tracking-tight text-[#172b45]">
                      {selected.name}
                    </h2>
                    <p className="mt-1 text-sm text-[#718096]">
                      Generic:{" "}
                      <span className="font-medium text-[#4a5a70]">
                        {selected.generic_name}
                      </span>
                    </p>
                  </div>

                  <Link
                    to={`/medicines/${selected.id}`}
                    className="btn-primary shrink-0 whitespace-nowrap"
                  >
                    Full Details
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>

                {/* Common Indian brands & dosage forms */}
                <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {brandList(selected.brand_names).length > 0 && (
                    <div className="rounded-xl bg-[#f4f8fc] p-3.5 border border-[#e6eff8]">
                      <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#718096]">
                        <Tag className="h-3.5 w-3.5 text-[#087fb9]" />
                        Common Brand Names
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {brandList(selected.brand_names).map((brand) => (
                          <span
                            key={brand}
                            className="rounded-md bg-white px-2 py-0.5 text-xs font-medium text-[#172b45] ring-1 ring-[#dce7f2]"
                          >
                            {brand}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {selected.dosage_forms && (
                    <div className="rounded-xl bg-[#f4f8fc] p-3.5 border border-[#e6eff8]">
                      <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#718096]">
                        <FlaskConical className="h-3.5 w-3.5 text-[#079d91]" />
                        Dosage Forms
                      </p>
                      <p className="mt-1.5 text-xs leading-relaxed text-[#4a5a70]">
                        {selected.dosage_forms}
                      </p>
                    </div>
                  )}
                </div>

                <div className="mt-4 grid grid-cols-1 gap-4">
                  <div className="rounded-xl border border-[#e4ecf4] p-4">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#087fb9]">
                      <Stethoscope className="h-4 w-4" />
                      Overview
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-[#172b45]">
                      {selected.general_purpose}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="rounded-xl border border-[#e4ecf4] p-4">
                      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#079d91]">
                        <BookOpen className="h-4 w-4" />
                        Common Uses
                      </div>
                      <p className="mt-2 text-sm leading-relaxed text-[#4a5a70]">
                        {selected.common_uses}
                      </p>
                    </div>

                    <div className="rounded-xl border border-amber-200/70 bg-amber-50/40 p-4">
                      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-700">
                        <AlertCircle className="h-4 w-4" />
                        Common Side Effects
                      </div>
                      <p className="mt-2 text-sm leading-relaxed text-[#4a5a70]">
                        {selected.side_effects}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl border border-red-200/70 bg-red-50/35 p-4">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-red-700">
                      <ShieldAlert className="h-4 w-4" />
                      Precautions &amp; Warnings
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-[#334155]">
                      {selected.precautions}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <p className="text-[11px] text-[#8c9db2]">{selected.source_note}</p>
                    <Link
                      to={`/medicines/${selected.id}`}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#087fb9] hover:text-[#066a9b]"
                    >
                      View mechanism, contraindications, interactions &amp; storage
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>

                  <DisclaimerBanner compact text={selected.disclaimer} />
                </div>
              </article>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
