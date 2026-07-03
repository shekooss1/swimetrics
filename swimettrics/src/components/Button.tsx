import type { ButtonHTMLAttributes, ReactNode } from "react";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost" | "outline";
  size?: "sm" | "md" | "lg";
}

const variantClasses: Record<string, string> = {
  primary:
    "bg-gradient-to-r from-[var(--color-cyan-500)] to-[var(--color-blue-600)] text-white shadow-sm shadow-blue-200 hover:shadow-md hover:brightness-105 active:brightness-95",
  secondary:
    "bg-[var(--color-surface-alt)] text-[var(--color-ink)] border border-[var(--color-line)] hover:bg-[var(--color-pool-100)] hover:border-[var(--color-pool-200)]",
  ghost:
    "bg-transparent text-[var(--color-ink)] hover:bg-[var(--color-surface-alt)]",
  outline:
    "bg-transparent border border-[var(--color-blue-500)] text-[var(--color-blue-600)] hover:bg-[var(--color-pool-50)]",
};

const sizeClasses: Record<string, string> = {
  sm: "px-3 py-1.5 text-sm rounded-lg",
  md: "px-5 py-2.5 text-sm rounded-xl",
  lg: "px-7 py-3.5 text-base rounded-xl",
};

export default function Button({
  children,
  variant = "primary",
  size = "md",
  className = "",
  ...props
}: ButtonProps) {
  return (
    <button
      className={`font-medium transition-all duration-200 ease-out inline-flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
