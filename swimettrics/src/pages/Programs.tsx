import { Check } from "lucide-react";
import Card from "../components/Card";
import Button from "../components/Button";
import SectionHeading from "../components/SectionHeading";
import { pricingPlans } from "../data/mockData";

export default function Programs() {
  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
      <SectionHeading
        eyebrow="Programs"
        title="Pick the level of analysis that fits your season"
        description="From casual progress tracking to full biomechanics breakdowns — every plan includes access to your Swimettrics dashboard."
        align="center"
      />

      <div className="grid md:grid-cols-3 gap-6 items-start mt-4">
        {pricingPlans.map((plan) => (
          <Card
            key={plan.id}
            className={`p-7 relative flex flex-col h-full ${
              plan.highlighted
                ? "border-[var(--color-blue-500)] shadow-[0_12px_32px_rgba(46,111,224,0.14)] md:-translate-y-2"
                : ""
            }`}
          >
            {plan.highlighted && (
              <span className="absolute -top-3 left-1/2 -translate-x-1/2 text-xs font-semibold px-3 py-1 rounded-full bg-gradient-to-r from-[var(--color-cyan-500)] to-[var(--color-blue-600)] text-white">
                Most Popular
              </span>
            )}
            <p className="font-display text-lg font-semibold text-[var(--color-ink)]">{plan.title}</p>
            <p className="text-xs text-[var(--color-mist)] mt-1">{plan.tagline}</p>

            <div className="mt-5 flex items-baseline gap-1">
              <span className="font-display text-3xl font-semibold text-[var(--color-ink)] font-mono-num">
                {plan.price}
              </span>
              <span className="text-sm text-[var(--color-mist)]">{plan.period}</span>
            </div>

            <p className="text-sm text-[var(--color-ink-soft)] mt-4 leading-relaxed">{plan.description}</p>

            <ul className="mt-6 space-y-3 flex-1">
              {plan.features.map((f) => (
                <li key={f} className="flex items-start gap-2.5 text-sm text-[var(--color-ink-soft)]">
                  <Check className="w-4 h-4 text-[var(--color-cyan-600)] mt-0.5 shrink-0" />
                  {f}
                </li>
              ))}
            </ul>

            <Button
              variant={plan.highlighted ? "primary" : "secondary"}
              className="w-full mt-7"
            >
              {plan.cta}
            </Button>
          </Card>
        ))}
      </div>

      <p className="text-center text-xs text-[var(--color-mist)] mt-10">
        All prices in EGP. Cancel anytime — no long-term contracts.
      </p>
    </div>
  );
}
