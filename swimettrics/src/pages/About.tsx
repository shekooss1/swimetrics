import Card from "../components/Card";
import SectionHeading from "../components/SectionHeading";
import { teamMembers } from "../data/mockData";
import { Target, Waves } from "lucide-react";

export default function About() {
  return (
    <div>
      <section className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 pt-16 pb-12 text-center">
        <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-3">
          About Us
        </p>
        <h1 className="font-display text-4xl sm:text-5xl font-semibold text-[var(--color-ink)] tracking-tight">
          Swimettrics
        </h1>
        <p className="mt-5 text-lg text-[var(--color-ink-soft)] leading-relaxed max-w-2xl mx-auto">
          Our mission is to make elite-level performance analysis accessible to every swimmer —
          not just those with a full-time biomechanics team behind them.
        </p>
      </section>

      <section className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 pb-16">
        <Card className="p-8 sm:p-10">
          <div className="grid sm:grid-cols-2 gap-8">
            <div>
              <div className="w-10 h-10 rounded-lg bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)] mb-4">
                <Target className="w-5 h-5" />
              </div>
              <p className="font-display font-semibold text-[var(--color-ink)] mb-2">Our Mission</p>
              <p className="text-sm text-[var(--color-ink-soft)] leading-relaxed">
                To turn raw training data and race footage into clear, actionable feedback so
                every swimmer — from club level to national team — can train with purpose and
                race with confidence.
              </p>
            </div>
            <div>
              <div className="w-10 h-10 rounded-lg bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)] mb-4">
                <Waves className="w-5 h-5" />
              </div>
              <p className="font-display font-semibold text-[var(--color-ink)] mb-2">What We Do</p>
              <p className="text-sm text-[var(--color-ink-soft)] leading-relaxed">
                Swimettrics combines a performance dashboard, frame-referenced video analysis, and
                structured training programs into a single platform built specifically for
                competitive swimmers and finswimmers.
              </p>
            </div>
          </div>
        </Card>
      </section>

      <section className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pb-20">
        <SectionHeading eyebrow="The People" title="Meet the Team" align="center" />
        <div className="grid sm:grid-cols-3 gap-6">
          {teamMembers.map((member) => (
            <Card key={member.name} hover className="p-6 text-center">
              <img
                src={member.photo}
                alt={member.name}
                className="w-20 h-20 rounded-full object-cover mx-auto border border-[var(--color-line)]"
              />
              <p className="font-display font-semibold text-[var(--color-ink)] mt-4">{member.name}</p>
              <p className="text-xs font-medium text-[var(--color-cyan-600)] mt-0.5">{member.role}</p>
              <p className="text-sm text-[var(--color-ink-soft)] mt-3 leading-relaxed">{member.bio}</p>
            </Card>
          ))}
        </div>
      </section>

      <section className="bg-[var(--color-surface-alt)] border-y border-[var(--color-line)]">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-16 text-center">
          <p className="font-display text-xl sm:text-2xl font-medium text-[var(--color-ink)] leading-snug">
            "We are passionate swimmers and developers building technology to help athletes
            improve performance through data-driven analysis."
          </p>
          <p className="text-sm text-[var(--color-mist)] mt-4">— The Swimettrics Founders</p>
        </div>
      </section>
    </div>
  );
}
