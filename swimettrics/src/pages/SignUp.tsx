import { useState, type FormEvent, type ReactNode } from "react";
import { useNavigate, Link } from "react-router-dom";
import { AlertCircle, User as UserIcon, ShieldCheck } from "lucide-react";
import AuthCard from "../components/AuthCard";
import InputField from "../components/InputField";
import Button from "../components/Button";
import { useAuth, type Role } from "../auth/AuthContext";
import { ApiError } from "../lib/api";
import { validateEmail, validateName, validatePassword } from "../lib/validation";

interface FieldErrors {
  name?: string;
  email?: string;
  password?: string;
  confirm?: string;
}

export default function SignUp() {
  const navigate = useNavigate();
  const { signup } = useAuth();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [role, setRole] = useState<Role>("swimmer");
  const [adminCode, setAdminCode] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    const next: FieldErrors = {
      name: validateName(name) ?? undefined,
      email: validateEmail(email) ?? undefined,
      password: validatePassword(password) ?? undefined,
      confirm: password !== confirm ? "Passwords do not match." : undefined,
    };
    setErrors(next);
    if (Object.values(next).some(Boolean)) return;

    setLoading(true);
    try {
      // The server decides the real role: a wrong/empty admin code silently
      // yields a swimmer. We route based on the role the server returns.
      const user = await signup({ name, email, password, role, adminCode });
      navigate(user.role === "admin" ? "/admin" : "/dashboard", { replace: true });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthCard
      title="Create your account"
      subtitle="Start tracking your swim performance"
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="text-[var(--color-blue-600)] font-medium hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} noValidate>
        {formError && (
          <div className="mb-4 flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3 py-2.5">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
            {formError}
          </div>
        )}

        {/* Role selector */}
        <div className="mb-4">
          <span className="block text-sm font-medium text-[var(--color-ink)] mb-1.5">I'm signing up as</span>
          <div className="grid grid-cols-2 gap-2">
            <RoleButton active={role === "swimmer"} onClick={() => setRole("swimmer")} icon={<UserIcon className="w-4 h-4" />} label="Swimmer" />
            <RoleButton active={role === "admin"} onClick={() => setRole("admin")} icon={<ShieldCheck className="w-4 h-4" />} label="Admin" />
          </div>
        </div>

        <InputField
          id="signup-name"
          label="Full Name"
          placeholder="Your name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={errors.name}
          autoComplete="name"
        />
        <InputField
          id="signup-email"
          label="Email"
          type="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
          autoComplete="email"
        />
        <InputField
          id="signup-password"
          label="Password"
          isPassword
          placeholder="••••••••"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          hint="At least 8 characters, with a letter and a number."
          autoComplete="new-password"
        />
        <InputField
          id="signup-confirm"
          label="Confirm Password"
          isPassword
          placeholder="••••••••"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={errors.confirm}
          autoComplete="new-password"
        />

        {/* Admin access code (only when Admin is selected) */}
        {role === "admin" && (
          <InputField
            id="signup-admincode"
            label="Admin Access Code"
            isPassword
            placeholder="Enter admin code"
            value={adminCode}
            onChange={(e) => setAdminCode(e.target.value)}
            hint="Required for admin access. Without a valid code you'll be registered as a swimmer."
          />
        )}

        {role === "swimmer" && (
          <p className="text-xs text-[var(--color-mist)] mb-5 -mt-1">
            You'll upload your swim video from your dashboard after signing in.
          </p>
        )}

        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? "Creating account..." : "Create Account"}
        </Button>
      </form>
    </AuthCard>
  );
}

function RoleButton({
  active,
  onClick,
  icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: ReactNode;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl border text-sm font-medium transition-colors ${
        active
          ? "border-[var(--color-blue-500)] bg-[var(--color-pool-50)] text-[var(--color-blue-700)]"
          : "border-[var(--color-line)] text-[var(--color-ink-soft)] hover:bg-[var(--color-surface-alt)]"
      }`}
    >
      {icon}
      {label}
    </button>
  );
}
