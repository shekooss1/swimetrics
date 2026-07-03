import type { ReactNode } from "react";
import Logo from "./Logo";
import Card from "./Card";

export default function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="min-h-[calc(100vh-4rem)] flex items-center justify-center px-4 py-16 bg-[radial-gradient(ellipse_at_top,_var(--color-pool-50),_white_60%)]">
      <div className="w-full max-w-md animate-fade-up">
        <div className="flex justify-center mb-6">
          <Logo />
        </div>
        <Card className="p-8">
          <div className="text-center mb-6">
            <h1 className="font-display text-xl font-semibold text-[var(--color-ink)]">{title}</h1>
            <p className="text-sm text-[var(--color-ink-soft)] mt-1.5">{subtitle}</p>
          </div>
          {children}
        </Card>
        <p className="text-center text-sm text-[var(--color-ink-soft)] mt-6">{footer}</p>
      </div>
    </div>
  );
}
