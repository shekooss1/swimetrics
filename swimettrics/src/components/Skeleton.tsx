export default function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-lg bg-gradient-to-r from-[var(--color-surface-alt)] via-[var(--color-pool-100)] to-[var(--color-surface-alt)] bg-[length:200%_100%] ${className}`}
    />
  );
}
