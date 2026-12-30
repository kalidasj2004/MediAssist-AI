import { useEffect, useState } from "react";
import { Maximize2, X } from "lucide-react";

/**
 * Infer the most accurate dosage form from all available prescription & online metadata
 * so every medicine card receives a form-appropriate 3D/2D illustration (never a generic cross
 * when the dosage form is known).
 */
export function inferDosageForm(productImage, match, med) {
  const fromFormText = (text) => {
    const t = (text || "").toLowerCase();
    if (!t) return "";
    if (/(inhal|transhaler|rotacap|aerosol|mdi|respule|nebuliz)/.test(t)) return "inhaler";
    if (/(capsule|softgel|\bcap\b|\bcaps\b)/.test(t)) return "capsule";
    if (/(nasal\s*spray|\bspray\b)/.test(t)) return "spray";
    if (/(drop|ophthalmic|\botic\b)/.test(t)) return "drops";
    if (/(inject|vial|ampoule|infusion|intravenous|intramuscular|subcutaneous|\binj\b)/.test(t)) return "injection";
    if (/(cream|ointment|oint|\bgel\b|lotion|topical)/.test(t)) return "cream";
    if (/(syrup|\bsyp\b|suspension|oral\s*solution|elixir|liquid)/.test(t)) return "syrup";
    if (/(patch|transdermal)/.test(t)) return "patch";
    if (/(sachet|powder|granule)/.test(t)) return "powder";
    if (/(tablet|caplet|\btab\b|\btabs\b|\boral\b)/.test(t)) return "tablet";
    return "";
  };

  // Strict priority: structured identified fields FIRST; only touch raw_text if nothing else specifies a form!
  if (productImage?.fallback_form && productImage.fallback_form !== "medicine") {
    return productImage.fallback_form;
  }
  const structuredCandidates = [
    match?.dosage_form,
    med?.dosage,
    med?.route,
    match?.display_name,
    med?.medicine_name,
  ];
  for (const field of structuredCandidates) {
    const hit = fromFormText(field);
    if (hit) return hit;
  }
  return fromFormText(med?.raw_text) || "medicine";
}

function Dosage3DIllustration({ form = "medicine", className = "h-20 w-20" }) {
  switch (form) {
    case "tablet":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <radialGradient id="tabTop" cx="38%" cy="32%" r="68%">
              <stop offset="0%" stopColor="#FFFFFF" />
              <stop offset="65%" stopColor="#E6F1F8" />
              <stop offset="100%" stopColor="#B8D4E6" />
            </radialGradient>
            <linearGradient id="tabSide" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#94BBD1" />
              <stop offset="50%" stopColor="#CBE0EC" />
              <stop offset="100%" stopColor="#86AEC7" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="92" rx="34" ry="8" fill="#0F172A" opacity="0.1" />
          <path d="M22 58 v10 a38 22 0 0 0 76 0 v-10 z" fill="url(#tabSide)" />
          <ellipse cx="60" cy="58" rx="38" ry="22" fill="url(#tabTop)" stroke="#CBDCE7" strokeWidth="1.2" />
          <line x1="30" y1="54" x2="90" y2="62" stroke="#99B9CC" strokeWidth="2.4" strokeLinecap="round" opacity="0.7" />
          <ellipse cx="47" cy="48" rx="12" ry="5" fill="#FFFFFF" opacity="0.75" transform="rotate(-14 47 48)" />
        </svg>
      );

    case "capsule":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="capTeal" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#2DD4BF" />
              <stop offset="55%" stopColor="#0D9488" />
              <stop offset="100%" stopColor="#0F5A54" />
            </linearGradient>
            <linearGradient id="capWhite" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#FFFFFF" />
              <stop offset="70%" stopColor="#E2EDF5" />
              <stop offset="100%" stopColor="#B8CEE0" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="95" rx="34" ry="7" fill="#0F172A" opacity="0.1" />
          <g transform="rotate(-32 60 60)">
            <rect x="20" y="42" width="44" height="36" rx="18" fill="url(#capTeal)" />
            <rect x="56" y="42" width="44" height="36" rx="18" fill="url(#capWhite)" />
            <rect x="54" y="42" width="6" height="36" fill="#0B7B71" opacity="0.22" />
            <rect x="30" y="48" width="58" height="6" rx="3" fill="#FFFFFF" opacity="0.55" />
          </g>
        </svg>
      );

    case "inhaler":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="inhBody" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#0E7490" />
              <stop offset="40%" stopColor="#22D3EE" />
              <stop offset="80%" stopColor="#0891B2" />
              <stop offset="100%" stopColor="#155E75" />
            </linearGradient>
            <linearGradient id="inhCan" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#94A3B8" />
              <stop offset="45%" stopColor="#F1F5F9" />
              <stop offset="100%" stopColor="#64748B" />
            </linearGradient>
          </defs>
          <ellipse cx="58" cy="100" rx="30" ry="6.5" fill="#0F172A" opacity="0.12" />
          {/* Canister */}
          <rect x="52" y="16" width="24" height="28" rx="4" fill="url(#inhCan)" stroke="#94A3B8" strokeWidth="0.8" />
          {/* L-shaped Actuator Body */}
          <path d="M46 36 H82 V78 Q82 94 66 94 H32 Q24 94 24 84 V72 Q24 64 32 64 H46 Z" fill="url(#inhBody)" />
          {/* Mouthpiece opening */}
          <rect x="24" y="68" width="12" height="22" rx="3" fill="#0F172A" opacity="0.22" />
          {/* Specular highlight */}
          <rect x="51" y="42" width="5" height="44" rx="2.5" fill="#FFFFFF" opacity="0.35" />
          {/* Subtle mist dots */}
          <circle cx="16" cy="76" r="2.2" fill="#67E8F9" opacity="0.7" />
          <circle cx="12" cy="71" r="1.6" fill="#A5F3FC" opacity="0.6" />
          <circle cx="11" cy="82" r="1.5" fill="#67E8F9" opacity="0.5" />
        </svg>
      );

    case "syrup":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="sypGlass" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#7C2D12" />
              <stop offset="28%" stopColor="#D97706" />
              <stop offset="68%" stopColor="#B45309" />
              <stop offset="100%" stopColor="#78350F" />
            </linearGradient>
            <linearGradient id="sypCap" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#CBD5E1" />
              <stop offset="40%" stopColor="#FFFFFF" />
              <stop offset="100%" stopColor="#94A3B8" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="102" rx="26" ry="6" fill="#0F172A" opacity="0.12" />
          <rect x="47" y="16" width="26" height="14" rx="4" fill="url(#sypCap)" stroke="#94A3B8" strokeWidth="0.8" />
          <rect x="49" y="29" width="22" height="10" fill="#B45309" />
          <path d="M40 42 Q40 36 49 36 H71 Q80 36 80 42 L82 94 Q82 100 75 100 H45 Q38 100 38 94 Z" fill="url(#sypGlass)" />
          <rect x="42" y="54" width="36" height="30" rx="3" fill="#F8FAFC" opacity="0.95" />
          <rect x="47" y="61" width="26" height="4" rx="2" fill="#0D9488" />
          <rect x="47" y="69" width="18" height="3" rx="1.5" fill="#94A3B8" />
          <rect x="47" y="75" width="22" height="3" rx="1.5" fill="#CBD5E1" />
          <rect x="43" y="42" width="5" height="52" rx="2.5" fill="#FFFFFF" opacity="0.22" />
        </svg>
      );

    case "injection":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="vialBody" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#CBE4F5" />
              <stop offset="35%" stopColor="#FFFFFF" />
              <stop offset="75%" stopColor="#DCEEF9" />
              <stop offset="100%" stopColor="#9BC4DE" />
            </linearGradient>
            <linearGradient id="vialCap" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#0F766E" />
              <stop offset="50%" stopColor="#2DD4BF" />
              <stop offset="100%" stopColor="#115E59" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="100" rx="22" ry="5.5" fill="#0F172A" opacity="0.12" />
          <rect x="46" y="18" width="28" height="10" rx="3" fill="url(#vialCap)" />
          <rect x="48" y="28" width="24" height="8" fill="#CBD5E1" />
          <rect x="41" y="38" width="38" height="58" rx="8" fill="url(#vialBody)" stroke="#94BBD1" strokeWidth="1" />
          <rect x="43" y="68" width="34" height="25" rx="4" fill="#38BDF8" opacity="0.28" />
          <rect x="45" y="48" width="30" height="22" rx="2.5" fill="#FFFFFF" opacity="0.92" />
          <rect x="49" y="54" width="22" height="3.5" rx="1.75" fill="#087FB9" />
          <rect x="49" y="61" width="14" height="2.5" rx="1.25" fill="#94A3B8" />
          <rect x="46" y="41" width="4" height="50" rx="2" fill="#FFFFFF" opacity="0.6" />
        </svg>
      );

    case "cream":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="tubeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#E2ECF5" />
              <stop offset="40%" stopColor="#FFFFFF" />
              <stop offset="100%" stopColor="#C1D5E6" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="99" rx="28" ry="6" fill="#0F172A" opacity="0.1" />
          <polygon points="34,26 86,26 74,88 46,88" fill="url(#tubeGrad)" stroke="#B0C6D9" strokeWidth="1" />
          <rect x="33" y="21" width="54" height="7" rx="2" fill="#0D9488" />
          <rect x="43" y="46" width="34" height="22" rx="3" fill="#E8F7F4" />
          <rect x="48" y="52" width="24" height="4" rx="2" fill="#0D9488" />
          <rect x="48" y="59" width="16" height="3" rx="1.5" fill="#64748B" />
          <rect x="52" y="88" width="16" height="10" rx="2" fill="#0F766E" />
        </svg>
      );

    case "drops":
    case "spray":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="drpBody" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#DBEAFE" />
              <stop offset="45%" stopColor="#FFFFFF" />
              <stop offset="100%" stopColor="#BFDBFE" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="100" rx="22" ry="5.5" fill="#0F172A" opacity="0.1" />
          <polygon points="56,16 64,16 68,36 52,36" fill="#087FB9" />
          <rect x="46" y="36" width="28" height="10" rx="2" fill="#0F172A" opacity="0.14" />
          <rect x="40" y="46" width="40" height="50" rx="10" fill="url(#drpBody)" stroke="#93C5FD" strokeWidth="1" />
          <rect x="46" y="60" width="28" height="20" rx="3" fill="#FFFFFF" />
          <rect x="50" y="66" width="20" height="3.5" rx="1.75" fill="#087FB9" />
          <rect x="50" y="72" width="13" height="2.5" rx="1.25" fill="#94A3B8" />
        </svg>
      );

    case "patch":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <ellipse cx="60" cy="96" rx="32" ry="6" fill="#0F172A" opacity="0.09" />
          <rect x="24" y="30" width="72" height="56" rx="14" fill="#FDE68A" stroke="#D97706" strokeWidth="1.2" />
          <rect x="38" y="42" width="44" height="32" rx="8" fill="#FEF3C7" stroke="#F59E0B" strokeWidth="1" strokeDasharray="3 2" />
          <rect x="46" y="54" width="28" height="6" rx="3" fill="#D97706" opacity="0.4" />
        </svg>
      );

    case "powder":
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <ellipse cx="60" cy="99" rx="28" ry="6" fill="#0F172A" opacity="0.1" />
          <rect x="30" y="22" width="60" height="72" rx="6" fill="#E8F7F4" stroke="#0D9488" strokeWidth="1.2" />
          <rect x="30" y="22" width="60" height="10" rx="4" fill="#0D9488" />
          <rect x="42" y="48" width="36" height="5" rx="2.5" fill="#0F766E" />
          <rect x="46" y="58" width="28" height="4" rx="2" fill="#5EEAD4" />
          <rect x="42" y="84" width="36" height="4" rx="2" fill="#99F6E4" />
        </svg>
      );

    default:
      return (
        <svg viewBox="0 0 120 120" className={className} aria-hidden="true">
          <defs>
            <linearGradient id="medBox" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFFFFF" />
              <stop offset="100%" stopColor="#DCEBF6" />
            </linearGradient>
          </defs>
          <ellipse cx="60" cy="96" rx="30" ry="7" fill="#0F172A" opacity="0.1" />
          <rect x="26" y="30" width="68" height="58" rx="14" fill="url(#medBox)" stroke="#BFD5E8" strokeWidth="1.2" />
          <rect x="54" y="43" width="12" height="32" rx="4" fill="#0D9488" />
          <rect x="44" y="53" width="32" height="12" rx="4" fill="#0D9488" />
        </svg>
      );
  }
}

export default function MedicineVisual({ productImage, match, med, medicineName }) {
  const [imgFailed, setImgFailed] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);

  const imageUrl = productImage?.image_url || "";
  const canShowActual = Boolean(productImage?.has_actual_image && imageUrl && !imgFailed);
  const fallbackForm = inferDosageForm(productImage, match, med);
  const isCombination = (match?.active_ingredients?.length || 0) > 1 || (medicineName || "").includes("+");

  useEffect(() => {
    setImgFailed(false);
    setImgLoaded(false);
  }, [imageUrl]);

  useEffect(() => {
    if (!previewOpen) return;
    const onKey = (e) => {
      if (e.key === "Escape") setPreviewOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [previewOpen]);

  return (
    <>
      <div className="flex flex-col gap-3 rounded-xl border border-[#e0edf7] bg-[#F8FBFE] p-3 sm:flex-row sm:items-center">
        {/* Visual Container */}
        <div className="relative flex h-24 w-24 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#e4eef6] bg-white shadow-xs mx-auto sm:mx-0">
          {canShowActual ? (
            <button
              type="button"
              onClick={() => setPreviewOpen(true)}
              className="group relative flex h-full w-full items-center justify-center cursor-pointer"
              aria-label="Enlarge product image"
            >
              {!imgLoaded && (
                <div className="absolute inset-0 animate-pulse bg-[#edf4fa]" />
              )}
              <img
                src={imageUrl}
                alt={productImage.brand_name || medicineName || "Medicine product"}
                loading="lazy"
                onLoad={() => setImgLoaded(true)}
                onError={() => setImgFailed(true)}
                className={`h-full w-full object-contain p-1 transition-opacity duration-200 ${imgLoaded ? "opacity-100" : "opacity-0"}`}
              />
              <span className="absolute bottom-1 right-1 rounded-md bg-white/90 p-1 text-[#087fb9] opacity-0 shadow-xs transition-opacity group-hover:opacity-100">
                <Maximize2 className="h-3 w-3" />
              </span>
            </button>
          ) : (
            <Dosage3DIllustration form={fallbackForm} className="h-20 w-20" />
          )}
        </div>

        {/* Metadata Beside Visual */}
        <div className="min-w-0 flex-1 space-y-1 text-[11px]">
          <div className="flex flex-wrap items-center gap-1.5">
            {canShowActual ? (
              <span className="rounded-full bg-[#EDF5FC] px-2 py-0.5 text-[10px] font-semibold text-[#087fb9] ring-1 ring-[#087fb9]/20">
                Actual Product · {productImage.region || "International"}
              </span>
            ) : (
              <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 ring-1 ring-slate-200 capitalize">
                3D Visual · {fallbackForm}
              </span>
            )}
            {isCombination && (
              <span className="rounded-full bg-[#E8F7F4] px-2 py-0.5 text-[10px] font-semibold text-[#115E59]">
                Combination
              </span>
            )}
          </div>

          <p className="font-semibold text-[#172B3A] leading-snug truncate">
            {productImage?.brand_name || match?.brand_name || match?.display_name || medicineName}
          </p>
          {(productImage?.manufacturer || match?.manufacturer) && (
            <p className="text-[#475569] truncate">
              <strong className="font-medium text-[#172B3A]">Manufacturer:</strong>{" "}
              {productImage?.manufacturer || match?.manufacturer}
            </p>
          )}
          <p className="text-[10.5px] leading-snug text-[#64748b] italic">
            {canShowActual
              ? productImage.disclaimer
              : "Illustrative 3D medicine visual – not the actual branded product."}
          </p>
          {canShowActual && productImage.source_name && (
            <p className="text-[10px] text-[#94a3b8]">
              Source: {productImage.source_name}
            </p>
          )}
          {!canShowActual && productImage?.fallback_reason && !imgFailed && (
            <p className="text-[10px] text-[#94a3b8]">{productImage.fallback_reason}</p>
          )}
          {imgFailed && (
            <p className="text-[10px] text-[#94a3b8]">
              Product image could not be loaded; showing illustrative 3D fallback.
            </p>
          )}
        </div>
      </div>

      {/* Enlarged Image Preview Modal */}
      {previewOpen && canShowActual && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0f172a]/70 p-4 backdrop-blur-xs"
          onClick={() => setPreviewOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-label="Product image preview"
        >
          <div
            className="relative max-h-[90vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#e4ecf4] px-5 py-3.5">
              <div className="min-w-0">
                <h4 className="truncate font-display text-sm font-bold text-[#172B3A]">
                  {productImage.brand_name || match?.display_name || medicineName}
                </h4>
                <p className="text-[11px] text-[#64748b]">
                  {productImage.source_name} · {productImage.region}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setPreviewOpen(false)}
                className="rounded-lg p-1.5 text-[#64748b] hover:bg-slate-100 cursor-pointer"
                aria-label="Close preview"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex items-center justify-center bg-[#F8FBFE] p-4">
              <img
                src={imageUrl}
                alt={productImage.brand_name || medicineName || "Medicine product"}
                className="max-h-[68vh] w-auto rounded-lg object-contain"
              />
            </div>
            <div className="border-t border-[#e4ecf4] px-5 py-2.5 text-[11px] text-[#64748b]">
              {productImage.disclaimer}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
