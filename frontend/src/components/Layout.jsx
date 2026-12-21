import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Menu, Search } from "lucide-react";
import Sidebar from "./Sidebar.jsx";
import { useAuth } from "../context/AuthContext.jsx";

export default function Layout({ title, subtitle, children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [headerQuery, setHeaderQuery] = useState("");
  const { user } = useAuth();
  const navigate = useNavigate();

  const initials =
    user?.full_name
      ?.split(" ")
      .filter(Boolean)
      .map((w) => w[0])
      .slice(0, 2)
      .join("")
      .toUpperCase() || "U";

  const handleGlobalSearch = (e) => {
    e.preventDefault();
    const q = headerQuery.trim();
    if (q) {
      navigate(`/medicines?q=${encodeURIComponent(q)}`);
      setHeaderQuery("");
    } else {
      navigate("/medicines");
    }
  };

  return (
    <div className="min-h-screen bg-[#f4f8fc]">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="flex min-h-screen flex-col lg:pl-[252px]">
        {/* Compact SaaS Top Header */}
        <header className="sticky top-0 z-30 border-b border-[#e4ecf4] bg-white/90 backdrop-blur-md">
          <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                className="rounded-lg p-2 text-[#4a5a70] hover:bg-[#f4f8fc] lg:hidden cursor-pointer"
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <h1 className="font-display truncate text-lg font-bold tracking-tight text-[#172b45]">
                  {title}
                </h1>
                {subtitle && (
                  <p className="hidden truncate text-xs text-[#718096] sm:block">
                    {subtitle}
                  </p>
                )}
              </div>
            </div>

            <div className="flex items-center gap-3">
              {/* Working global medicine search */}
              <form
                onSubmit={handleGlobalSearch}
                className="hidden md:flex items-center relative"
              >
                <Search className="pointer-events-none absolute left-3 h-4 w-4 text-[#8c9db2]" />
                <input
                  type="text"
                  value={headerQuery}
                  onChange={(e) => setHeaderQuery(e.target.value)}
                  placeholder="Search medicines..."
                  aria-label="Search medicines"
                  className="h-9 w-56 rounded-xl border border-[#e4ecf4] bg-[#f4f8fc] pl-9 pr-3 text-xs text-[#172b45] placeholder:text-[#8c9db2] transition-all focus:w-72 focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10"
                />
              </form>

              {/* Profile link avatar */}
              <Link
                to="/profile"
                className="flex items-center gap-2 rounded-full border border-[#e4ecf4] bg-white p-1 pr-3 text-xs font-semibold text-[#172b45] transition-colors hover:border-[#b7d9ec] hover:bg-[#f4f8fc]"
                aria-label="Open profile"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-[#087fb9] to-[#079d91] text-[11px] font-bold text-white">
                  {initials}
                </span>
                <span className="hidden sm:inline max-w-[110px] truncate">
                  {user?.full_name?.split(" ")[0] || "Profile"}
                </span>
              </Link>
            </div>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>

        {/* Minimal Footer */}
        <footer className="border-t border-[#e4ecf4] bg-white/60 px-4 py-3 text-center text-[11.5px] text-[#718096] sm:px-6 lg:px-8">
          MediAssist AI · Educational medical information only — always consult a qualified doctor or licensed pharmacist.
        </footer>
      </div>
    </div>
  );
}
