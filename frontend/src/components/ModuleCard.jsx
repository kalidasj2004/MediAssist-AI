import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";

export default function ModuleCard({
  title,
  description,
  icon: Icon,
  status = "active",
  to,
  actionLabel,
  accentClass = "bg-sky-50 text-sky-600",
}) {
  const isAvailable = status === "active";

  return (
    <div
      className={`med-card flex h-full flex-col p-5 transition-all duration-200 ${
        isAvailable
          ? "hover:-translate-y-0.5 hover:border-sky-200 hover:shadow-md"
          : "bg-white/80"
      }`}
    >
      <div className="mb-4 flex items-start justify-between gap-3">
        <div
          className={`flex h-11 w-11 items-center justify-center rounded-xl ${accentClass}`}
        >
          <Icon className="h-5 w-5" />
        </div>
        {!isAvailable && (
          <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-500 ring-1 ring-slate-200">
            Unavailable
          </span>
        )}
      </div>

      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <p className="mt-1.5 flex-1 text-sm leading-relaxed text-slate-600">
        {description}
      </p>

      <div className="mt-4 pt-3 border-t border-slate-100">
        {isAvailable ? (
          <Link
            to={to}
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-sky-600 transition-colors hover:text-sky-700"
          >
            {actionLabel || "Open"}
            <ArrowRight className="h-4 w-4" />
          </Link>
        ) : (
          <Link
            to={to}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition-colors hover:text-slate-700"
          >
            {actionLabel || "Currently Unavailable"}
            <ArrowRight className="h-4 w-4" />
          </Link>
        )}
      </div>
    </div>
  );
}
