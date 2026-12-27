import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  ChevronDown,
  ClipboardList,
  FileCheck2,
  FileSearch,
  FileText,
  LayoutGrid,
  LogOut,
  PenTool,
  Pill,
  Repeat2,
  ShieldAlert,
  UserRound,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";

const BEFORE_RX = [
  { label: "Dashboard", to: "/dashboard", icon: LayoutGrid },
  { label: "Medicine Lookup", to: "/medicines", icon: Pill },
];

const RX_CHILDREN = [
  { label: "Digital Prescription", to: "/prescriptions/digital", icon: FileCheck2 },
  { label: "Handwritten Prescription", to: "/prescriptions/handwritten", icon: PenTool },
];

const AFTER_RX = [
  { label: "Drug Interaction Checker", to: "/planned/drug-interactions", icon: ShieldAlert },
  { label: "Medical Reports", to: "/medical-reports", icon: FileText },
  { label: "Alternative Medicines", to: "/planned/alternatives", icon: Repeat2 },
  { label: "Manual Entry", to: "/planned/manual-entry", icon: ClipboardList },
  { label: "My Profile", to: "/profile", icon: UserRound },
];

export default function Sidebar({ open, onClose }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const isRxRoute = location.pathname.startsWith("/prescriptions");
  const [rxExpanded, setRxExpanded] = useState(isRxRoute);

  useEffect(() => {
    if (isRxRoute) setRxExpanded(true);
  }, [isRxRoute]);

  const initials =
    user?.full_name?.split(" ").filter(Boolean).map((w) => w[0]).slice(0, 2).join("").toUpperCase() || "U";

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const renderItem = ({ label, to, icon: Icon }) => (
    <li key={to}>
      <NavLink
        to={to}
        onClick={onClose}
        className={({ isActive }) =>
          `group relative flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[13.5px] font-medium transition-all ${
            isActive ? "bg-[#eaf4fb] text-[#087fb9] font-semibold" : "text-[#4a5a70] hover:bg-[#f4f8fc] hover:text-[#172b45]"
          }`
        }
      >
        {({ isActive }) => (
          <>
            {isActive && <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-[#087fb9]" aria-hidden="true" />}
            <Icon className={`h-[18px] w-[18px] shrink-0 ${isActive ? "text-[#087fb9]" : "text-[#7c8da3] group-hover:text-[#087fb9]"}`} />
            <span className="truncate">{label}</span>
          </>
        )}
      </NavLink>
    </li>
  );

  const navContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#e4ecf4]">
      <div className="flex h-16 items-center justify-between px-5 border-b border-[#edf3f9]">
        <Link to="/dashboard" onClick={onClose} className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#087fb9] text-white shadow-sm shadow-[#087fb9]/25">
            <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 5v14" />
              <path d="M5 12h14" />
              <circle cx="12" cy="12" r="9.5" strokeOpacity="0.35" strokeWidth="1.5" />
            </svg>
          </div>
          <div className="leading-tight">
            <p className="font-display text-[15px] font-bold tracking-tight text-[#172b45]">
              MediAssist <span className="text-[#079d91]">AI</span>
            </p>
            <p className="text-[11px] font-medium text-[#718096]">Health Intelligence</p>
          </div>
        </Link>
        <button type="button" onClick={onClose} className="rounded-lg p-1.5 text-[#718096] hover:bg-[#f4f8fc] lg:hidden cursor-pointer" aria-label="Close navigation menu">
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-5" aria-label="Primary navigation">
        <ul className="space-y-1">
          {BEFORE_RX.map(renderItem)}

          <li>
            <button
              type="button"
              onClick={() => setRxExpanded((p) => !p)}
              aria-expanded={rxExpanded}
              className={`group relative flex w-full items-center justify-between gap-2 rounded-xl px-3.5 py-2.5 text-[13.5px] font-medium transition-all cursor-pointer ${
                isRxRoute ? "bg-[#eaf4fb] text-[#087fb9] font-semibold" : "text-[#4a5a70] hover:bg-[#f4f8fc] hover:text-[#172b45]"
              }`}
            >
              {isRxRoute && <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-[#087fb9]" aria-hidden="true" />}
              <span className="flex items-center gap-3 min-w-0">
                <FileSearch className={`h-[18px] w-[18px] shrink-0 ${isRxRoute ? "text-[#087fb9]" : "text-[#7c8da3] group-hover:text-[#087fb9]"}`} />
                <span className="truncate">Prescription</span>
              </span>
              <ChevronDown className={`h-4 w-4 shrink-0 transition-transform ${rxExpanded ? "rotate-180" : ""} ${isRxRoute ? "text-[#087fb9]" : "text-[#8c9db2]"}`} />
            </button>
            {rxExpanded && (
              <ul className="mt-1 ml-4 space-y-0.5 border-l border-[#e4ecf4] pl-2.5">
                {RX_CHILDREN.map(({ label, to, icon: SubIcon }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      onClick={onClose}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[12.5px] font-medium transition-colors ${
                          isActive ? "bg-[#e7f6f4] text-[#079d91] font-semibold" : "text-[#5b6c82] hover:bg-[#f4f8fc] hover:text-[#172b45]"
                        }`
                      }
                    >
                      <SubIcon className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            )}
          </li>

          {AFTER_RX.map(renderItem)}
        </ul>
      </nav>

      <div className="border-t border-[#edf3f9] p-3.5">
        <div className="flex items-center gap-3 rounded-xl p-2 hover:bg-[#f4f8fc]">
          <Link to="/profile" onClick={onClose} className="flex min-w-0 flex-1 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#087fb9] to-[#079d91] text-xs font-bold text-white">
              {initials}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[13px] font-semibold text-[#172b45]">{user?.full_name || "Account"}</p>
              <p className="truncate text-[11.5px] text-[#718096]">{user?.email}</p>
            </div>
          </Link>
          <button type="button" onClick={handleLogout} title="Sign out" aria-label="Sign out" className="shrink-0 rounded-lg p-2 text-[#718096] hover:bg-red-50 hover:text-red-600 cursor-pointer">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:fixed lg:inset-y-0 lg:flex lg:w-[252px] lg:flex-col z-40">{navContent}</aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="fixed inset-0 bg-[#172b45]/40 backdrop-blur-[2px]" onClick={onClose} aria-hidden="true" />
          <div className="fixed inset-y-0 left-0 w-[272px] max-w-[85vw] shadow-2xl">{navContent}</div>
        </div>
      )}
    </>
  );
}
