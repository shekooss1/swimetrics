export default function Logo({ className = "" }: { className?: string }) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <svg width="30" height="30" viewBox="0 0 30 30" fill="none" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="logoGrad" x1="0" y1="0" x2="30" y2="30" gradientUnits="userSpaceOnUse">
            <stop stopColor="#21C9E0" />
            <stop offset="1" stopColor="#2E6FE0" />
          </linearGradient>
        </defs>
        <rect width="30" height="30" rx="8" fill="url(#logoGrad)" />
        <path
          d="M5 13c1.6-1.8 3.2-1.8 4.8 0 1.6 1.8 3.2 1.8 4.8 0 1.6-1.8 3.2-1.8 4.8 0 1.6 1.8 3.2 1.8 4.8 0"
          stroke="white"
          strokeWidth="1.6"
          strokeLinecap="round"
          fill="none"
        />
        <path
          d="M5 18c1.6-1.8 3.2-1.8 4.8 0 1.6 1.8 3.2 1.8 4.8 0 1.6-1.8 3.2-1.8 4.8 0 1.6 1.8 3.2 1.8 4.8 0"
          stroke="white"
          strokeOpacity="0.6"
          strokeWidth="1.6"
          strokeLinecap="round"
          fill="none"
        />
      </svg>
      <span className="font-display font-semibold text-lg tracking-tight text-[var(--color-ink)]">
        Swimettrics
      </span>
    </div>
  );
}
