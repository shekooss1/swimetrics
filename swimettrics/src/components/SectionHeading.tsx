export default function SectionHeading({
  eyebrow,
  title,
  description,
  align = "left",
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  align?: "left" | "center";
}) {
  return (
    <div className={`max-w-2xl ${align === "center" ? "mx-auto text-center" : ""} mb-10`}>
      {eyebrow && (
        <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-2">
          {eyebrow}
        </p>
      )}
      <h2 className="font-display text-2xl sm:text-3xl font-semibold text-[var(--color-ink)] tracking-tight">
        {title}
      </h2>
      {description && (
        <p className="mt-3 text-[var(--color-ink-soft)] leading-relaxed">{description}</p>
      )}
    </div>
  );
}
