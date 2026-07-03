import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import AuthCard from "../components/AuthCard";
import InputField from "../components/InputField";
import Button from "../components/Button";
import { useAuth } from "../auth/AuthContext";
import { apiFetch, ApiError } from "../lib/api";
import { validatePassword } from "../lib/validation";
import type { User } from "../auth/AuthContext";

export default function ResetPassword() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { adoptSession } = useAuth();
  const token = searchParams.get("token") ?? "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<{ password?: string; confirm?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    const next = {
      password: validatePassword(password) ?? undefined,
      confirm: password !== confirm ? "Passwords do not match." : undefined,
    };
    setErrors(next);
    if (next.password || next.confirm) return;

    setLoading(true);
    try {
      const res = await apiFetch<{ token: string; user: User }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, password }),
      });
      // Log the user straight in with their new password.
      adoptSession(res);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  if (!token) {
    return (
      <AuthCard
        title="Invalid reset link"
        subtitle="This link is missing its token"
        footer={
          <Link to="/forgot-password" className="text-[var(--color-blue-600)] font-medium hover:underline">
            Request a new link
          </Link>
        }
      >
        <p className="text-sm text-[var(--color-ink-soft)] text-center">
          Please use the most recent link from your email, or request a new one.
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Set a new password"
      subtitle="Choose a strong password you'll remember"
      footer={
        <Link to="/login" className="text-[var(--color-blue-600)] font-medium hover:underline">
          Back to login
        </Link>
      }
    >
      <form onSubmit={handleSubmit} noValidate>
        {formError && (
          <div className="mb-4 flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3 py-2.5">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
            {formError}
          </div>
        )}
        <InputField
          id="reset-password"
          label="New Password"
          isPassword
          placeholder="••••••••"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          hint="At least 8 characters, with a letter and a number."
          autoComplete="new-password"
          required
        />
        <InputField
          id="reset-confirm"
          label="Confirm New Password"
          isPassword
          placeholder="••••••••"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={errors.confirm}
          autoComplete="new-password"
          required
        />
        <Button type="submit" className="w-full mt-2" disabled={loading}>
          {loading ? "Updating..." : "Reset password"}
        </Button>
      </form>
    </AuthCard>
  );
}
