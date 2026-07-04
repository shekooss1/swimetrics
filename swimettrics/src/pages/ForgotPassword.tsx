import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, MailCheck } from "lucide-react";
import AuthCard from "../components/AuthCard";
import InputField from "../components/InputField";
import Button from "../components/Button";
import { apiFetch, ApiError } from "../lib/api";
import { validateEmail } from "../lib/validation";

interface ForgotResponse {
  status: string;
  message: string;
  devResetUrl?: string;
}

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [devResetUrl, setDevResetUrl] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    const emailError = validateEmail(email);
    if (emailError) {
      setFieldError(emailError);
      return;
    }
    setFieldError(undefined);

    setLoading(true);
    try {
      const res = await apiFetch<ForgotResponse>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      // When the server has no email configured it returns the link directly
      // so the reset flow is still usable locally.
      setDevResetUrl(res.devResetUrl ?? null);
      setSent(true);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthCard
      title="Forgot your password?"
      subtitle="We'll email you a link to reset it"
      footer={
        <>
          Remembered it?{" "}
          <Link to="/login" className="text-[var(--color-blue-600)] font-medium hover:underline">
            Back to login
          </Link>
        </>
      }
    >
      {sent ? (
        <div className="text-center py-4">
          <div className="w-12 h-12 mx-auto rounded-xl bg-emerald-50 flex items-center justify-center text-emerald-600 mb-3">
            <MailCheck className="w-6 h-6" />
          </div>
          <p className="text-sm text-[var(--color-ink-soft)] leading-relaxed">
            If <span className="font-medium text-[var(--color-ink)]">{email}</span> is registered,
            a password-reset link is on its way. The link is valid for 1 hour.
          </p>
          {devResetUrl && (
            <div className="mt-4 text-left rounded-xl border border-[var(--color-pool-200)] bg-[var(--color-pool-50)] p-3">
              <p className="text-xs text-[var(--color-ink-soft)] mb-2">
                Email isn't configured on this server, so here's your reset link:
              </p>
              <Link
                to={devResetUrl.replace(/^https?:\/\/[^/]+/, "")}
                className="text-sm font-medium text-[var(--color-blue-600)] hover:underline break-all"
              >
                Reset your password →
              </Link>
            </div>
          )}
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate>
          {formError && (
            <div className="mb-4 flex items-start gap-2 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-xl px-3 py-2.5">
              <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
              {formError}
            </div>
          )}
          <InputField
            id="forgot-email"
            label="Email"
            type="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            error={fieldError}
            autoComplete="email"
            required
          />
          <Button type="submit" className="w-full mt-2" disabled={loading}>
            {loading ? "Sending..." : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthCard>
  );
}
