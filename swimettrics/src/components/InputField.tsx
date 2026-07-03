import { useState } from "react";
import type { InputHTMLAttributes } from "react";
import { Eye, EyeOff } from "lucide-react";

interface InputFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  isPassword?: boolean;
  error?: string;
  hint?: string;
}

export default function InputField({
  label,
  isPassword = false,
  error,
  hint,
  id,
  ...props
}: InputFieldProps) {
  const [visible, setVisible] = useState(false);

  return (
    <div className="mb-4">
      <label htmlFor={id} className="block text-sm font-medium text-[var(--color-ink)] mb-1.5">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type={isPassword ? (visible ? "text" : "password") : props.type ?? "text"}
          aria-invalid={error ? true : undefined}
          className={`w-full px-3.5 py-2.5 rounded-xl border bg-white text-sm text-[var(--color-ink)] placeholder:text-[var(--color-mist)] outline-none transition-all ${
            error
              ? "border-rose-400 focus:border-rose-500 focus:ring-4 focus:ring-rose-100"
              : "border-[var(--color-line)] focus:border-[var(--color-blue-500)] focus:ring-4 focus:ring-[var(--color-pool-100)]"
          }`}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setVisible(!visible)}
            className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-mist)] hover:text-[var(--color-ink-soft)]"
            tabIndex={-1}
          >
            {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          </button>
        )}
      </div>
      {error ? (
        <p className="text-xs text-rose-600 mt-1.5">{error}</p>
      ) : hint ? (
        <p className="text-xs text-[var(--color-mist)] mt-1.5">{hint}</p>
      ) : null}
    </div>
  );
}
