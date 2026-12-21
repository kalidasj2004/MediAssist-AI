import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";
import DisclaimerBanner from "../components/DisclaimerBanner.jsx";

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/dashboard";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!email.trim() || !password) {
      setError("Please enter both your email address and password.");
      return;
    }

    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message || "Unable to sign in. Please check your credentials.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-[#f4f8fc] px-4 py-10">
      <div className="mx-auto grid w-full max-w-[960px] grid-cols-1 overflow-hidden rounded-3xl border border-[#e4ecf4] bg-white shadow-xl shadow-[#087fb9]/8 lg:grid-cols-12">
        {/* Left brand panel */}
        <div className="relative flex flex-col justify-between bg-[#087fb9] p-8 text-white sm:p-10 lg:col-span-5">
          <div>
            <div className="inline-flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/15 backdrop-blur-sm">
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  className="h-5 w-5"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M12 5v14" />
                  <path d="M5 12h14" />
                </svg>
              </div>
              <span className="font-display text-lg font-bold tracking-tight">
                MediAssist AI
              </span>
            </div>

            <h1 className="mt-8 font-display text-3xl font-bold leading-tight tracking-tight text-white">
              Your Health Information, Simplified.
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-sky-100">
              Explore medicine information, store and review prescriptions, and manage
              your personal healthcare workspace securely.
            </p>
          </div>

          <div className="mt-8 rounded-2xl bg-white/10 p-4 backdrop-blur-sm">
            <div className="flex items-center gap-2 text-xs font-semibold text-white">
              <ShieldCheck className="h-4 w-4 text-[#7ee3da] shrink-0" />
              <span>Private &amp; Protected Workspace</span>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-sky-100">
              Encrypted password protection, isolated user records, and clear medical
              disclaimers on every reference entry.
            </p>
          </div>
        </div>

        {/* Right sign-in form */}
        <div className="flex flex-col justify-center p-8 sm:p-10 lg:col-span-7">
          <h2 className="font-display text-2xl font-bold tracking-tight text-[#172b45]">
            Sign in to your account
          </h2>
          <p className="mt-1 text-sm text-[#718096]">
            Welcome back. Enter your email and password to continue.
          </p>

          {error && (
            <div className="mt-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="login-email" className="block text-xs font-semibold text-[#4a5a70]">
                Email address
              </label>
              <div className="relative mt-1.5">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8c9db2]" />
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="h-11 w-full rounded-xl border border-[#dce7f2] bg-[#f4f8fc] pl-10 pr-4 text-sm text-[#172b45] placeholder:text-[#8c9db2] focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10"
                />
              </div>
            </div>

            <div>
              <label htmlFor="login-password" className="block text-xs font-semibold text-[#4a5a70]">
                Password
              </label>
              <div className="relative mt-1.5">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8c9db2]" />
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="h-11 w-full rounded-xl border border-[#dce7f2] bg-[#f4f8fc] pl-10 pr-11 text-sm text-[#172b45] placeholder:text-[#8c9db2] focus:border-[#087fb9] focus:bg-white focus:outline-none focus:ring-3 focus:ring-[#087fb9]/10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8c9db2] hover:text-[#172b45] cursor-pointer"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="btn-primary h-11 w-full mt-2"
            >
              {submitting ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-[#718096]">
            New to MediAssist AI?{" "}
            <Link to="/register" className="font-semibold text-[#087fb9] hover:text-[#066a9b]">
              Create an account
            </Link>
          </p>

          <div className="mt-6">
            <DisclaimerBanner compact />
          </div>
        </div>
      </div>
    </div>
  );
}
