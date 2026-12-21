import { ShieldAlert } from "lucide-react";

export default function DisclaimerBanner({ compact = false, text }) {
  const defaultText =
    "Educational information only. MediAssist AI does not diagnose, prescribe, or replace professional care. Always consult a qualified doctor or licensed pharmacist.";

  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-[#e3edf6] bg-[#f8fbff] text-[#4a5a70] ${
        compact ? "px-3 py-2 text-[11.5px]" : "px-4 py-3 text-xs"
      }`}
    >
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#087fb9]" />
      <p className="leading-relaxed">{text || defaultText}</p>
    </div>
  );
}
