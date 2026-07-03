import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  hover?: boolean;
}

export default function Card({ children, hover = false, className = "", ...props }: CardProps) {
  return (
    <div
      className={`bg-white border border-[var(--color-line)] rounded-2xl shadow-[0_1px_2px_rgba(11,27,43,0.04)] ${
        hover ? "transition-all duration-300 hover:shadow-[0_8px_24px_rgba(46,111,224,0.1)] hover:-translate-y-0.5 hover:border-[var(--color-pool-200)]" : ""
      } ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}
