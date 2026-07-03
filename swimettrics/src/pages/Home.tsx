import { useNavigate } from "react-router-dom";
import { ArrowRight, Play } from "lucide-react";
import Button from "../components/Button";
import Card from "../components/Card";
import SectionHeading from "../components/SectionHeading";
import { statCards } from "../data/mockData";
import Icon from "../components/IconMap";

export default function Home() {
  const navigate = useNavigate();

  return (
    <div>
      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,_var(--color-pool-50),_transparent_60%)]" />
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-16 pb-20 lg:pt-24 lg:pb-28 relative">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            <div className="animate-fade-up">
              <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-4">
                Swim Performance Analytics
              </p>
              <h1 className="font-display text-4xl sm:text-5xl font-semibold tracking-tight text-[var(--color-ink)] leading-[1.1]">
                Every stroke,
                <br />
                <span className="bg-gradient-to-r from-[var(--color-cyan-500)] to-[var(--color-blue-600)] bg-clip-text text-transparent">
                  measured and explained.
                </span>
              </h1>
              <p className="mt-6 text-[var(--color-ink-soft)] text-lg leading-relaxed max-w-lg">
                Swimettrics turns your race footage into stroke-by-stroke feedback — DPS,
                stroke rate, technique breakdowns, and a training plan built around your data.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button size="lg" onClick={() => navigate("/signup")}>
                  Start Free Trial <ArrowRight className="w-4 h-4" />
                </Button>
                <Button size="lg" variant="secondary" onClick={() => navigate("/video-analysis")}>
                  <Play className="w-4 h-4" /> See a Sample Analysis
                </Button>
              </div>

              <div className="mt-12 flex items-center gap-8">
                <div>
                  <p className="font-display text-2xl font-semibold text-[var(--color-ink)]">2,400+</p>
                  <p className="text-xs text-[var(--color-mist)] mt-0.5">Sessions analyzed</p>
                </div>
                <div className="h-8 w-px bg-[var(--color-line)]" />
                <div>
                  <p className="font-display text-2xl font-semibold text-[var(--color-ink)]">6.4%</p>
                  <p className="text-xs text-[var(--color-mist)] mt-0.5">Avg. time improvement</p>
                </div>
                <div className="h-8 w-px bg-[var(--color-line)]" />
                <div>
                  <p className="font-display text-2xl font-semibold text-[var(--color-ink)]">40+</p>
                  <p className="text-xs text-[var(--color-mist)] mt-0.5">Clubs onboard</p>
                </div>
              </div>
            </div>

            {/* Signature waveform visual */}
            <div className="relative animate-fade-up" style={{ animationDelay: "0.1s" }}>
              <Card className="p-6 sm:p-8">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <p className="text-xs text-[var(--color-mist)]">Live stroke waveform</p>
                    <p className="font-display font-semibold text-[var(--color-ink)]">50m Apnea — Rep 3</p>
                  </div>
                  <span className="text-xs font-mono-num px-2 py-1 rounded-md bg-emerald-50 text-emerald-600">
                    RECORDING
                  </span>
                </div>
                <svg viewBox="0 0 400 120" className="w-full h-28">
                  <defs>
                    <linearGradient id="waveGrad" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#21C9E0" />
                      <stop offset="100%" stopColor="#2E6FE0" />
                    </linearGradient>
                  </defs>
                  <path
                    d="M0,60 C20,20 40,100 60,60 C80,20 100,100 120,60 C140,20 160,100 180,60 C200,20 220,100 240,60 C260,20 280,100 300,60 C320,20 340,100 360,60 C380,20 400,100 400,60"
                    fill="none"
                    stroke="url(#waveGrad)"
                    strokeWidth="3"
                    strokeLinecap="round"
                    strokeDasharray="6 6"
                    className="animate-ripple"
                  />
                </svg>
                <div className="grid grid-cols-3 gap-3 mt-4">
                  {statCards.slice(0, 3).map((s) => (
                    <div key={s.label} className="rounded-xl bg-[var(--color-surface-alt)] p-3">
                      <Icon name={s.icon} className="w-4 h-4 text-[var(--color-blue-600)] mb-1.5" />
                      <p className="font-mono-num font-semibold text-[var(--color-ink)] text-sm">{s.value}</p>
                      <p className="text-[10px] text-[var(--color-mist)] mt-0.5">{s.label}</p>
                    </div>
                  ))}
                </div>
              </Card>
              <div className="absolute -z-10 -bottom-6 -right-6 w-40 h-40 rounded-full bg-[var(--color-cyan-400)] opacity-10 blur-3xl" />
            </div>
          </div>
        </div>
      </section>

      {/* Feature strip */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pb-24">
        <SectionHeading
          eyebrow="Why Swimettrics"
          title="Built for the details that shave seconds off your time"
          description="Everything from your dashboard to drill recommendations is designed around one goal: helping you swim faster with less guesswork."
        />
        <div className="grid sm:grid-cols-3 gap-5">
          {[
            {
              title: "Performance Dashboard",
              text: "Track best times, stroke rate, and session history in one clean view.",
            },
            {
              title: "Video Breakdown",
              text: "Upload footage and get frame-referenced technique feedback in minutes.",
            },
            {
              title: "Structured Programs",
              text: "Follow drill and gym plans tailored to your stroke and race distance.",
            },
          ].map((f) => (
            <Card key={f.title} hover className="p-6">
              <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-[var(--color-cyan-400)] to-[var(--color-blue-600)] mb-4" />
              <p className="font-display font-semibold text-[var(--color-ink)]">{f.title}</p>
              <p className="text-sm text-[var(--color-ink-soft)] mt-2 leading-relaxed">{f.text}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
