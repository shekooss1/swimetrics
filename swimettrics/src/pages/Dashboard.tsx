import { useEffect, useState } from "react";
import { MapPin, Trophy, Waves } from "lucide-react";
import Card from "../components/Card";
import StatCardItem from "../components/StatCardItem";
import PerformanceChart from "../components/PerformanceChart";
import BestTimesChart from "../components/BestTimesChart";
import Skeleton from "../components/Skeleton";
import {
  swimmerProfile,
  statCards,
  performanceHistory,
  bestTimesHistory,
  recentSessions,
} from "../data/mockData";

export default function Dashboard() {
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const t = setTimeout(() => setLoading(false), 700);
    return () => clearTimeout(t);
  }, []);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="mb-8">
        <p className="font-mono-num text-xs tracking-[0.18em] uppercase text-[var(--color-cyan-600)] mb-1">
          Dashboard
        </p>
        <h1 className="font-display text-2xl sm:text-3xl font-semibold text-[var(--color-ink)]">
          Welcome back, {swimmerProfile.name.split(" ")[0]}
        </h1>
      </div>

      {/* Profile section */}
      {loading ? (
        <Skeleton className="h-40 rounded-2xl mb-8" />
      ) : (
        <Card className="p-6 mb-8 animate-fade-up">
          <div className="flex flex-col sm:flex-row gap-6 sm:items-center">
            <img
              src={swimmerProfile.profileImage}
              alt={swimmerProfile.name}
              className="w-24 h-24 rounded-2xl object-cover border border-[var(--color-line)]"
            />
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="font-display text-xl font-semibold text-[var(--color-ink)]">
                  {swimmerProfile.name}
                </h2>
                <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-[var(--color-pool-50)] text-[var(--color-blue-600)]">
                  Swimmer
                </span>
              </div>
              <div className="flex flex-wrap gap-x-6 gap-y-2 mt-3 text-sm text-[var(--color-ink-soft)]">
                <span className="inline-flex items-center gap-1.5">
                  <Trophy className="w-4 h-4 text-[var(--color-cyan-600)]" /> Age {swimmerProfile.age}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Waves className="w-4 h-4 text-[var(--color-cyan-600)]" /> {swimmerProfile.strokeSpecialty}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-[var(--color-cyan-600)]" /> {swimmerProfile.location}
                </span>
              </div>
              <p className="text-xs text-[var(--color-mist)] mt-2">{swimmerProfile.club}</p>
            </div>
          </div>
        </Card>
      )}

      {/* Stat cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        {loading
          ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-32 rounded-2xl" />)
          : statCards.map((s, i) => (
              <div key={s.label} className="animate-fade-up" style={{ animationDelay: `${i * 0.05}s` }}>
                <StatCardItem stat={s} />
              </div>
            ))}
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-2 gap-6 mb-8">
        <Card className="p-6">
          <div className="flex items-center justify-between mb-2">
            <div>
              <p className="font-display font-semibold text-[var(--color-ink)]">Performance History</p>
              <p className="text-xs text-[var(--color-mist)]">50m Apnea time, last 8 sessions</p>
            </div>
          </div>
          {loading ? <Skeleton className="h-64 rounded-xl" /> : <PerformanceChart data={performanceHistory} />}
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between mb-2">
            <div>
              <p className="font-display font-semibold text-[var(--color-ink)]">Best Times History</p>
              <p className="text-xs text-[var(--color-mist)]">Recorded personal bests</p>
            </div>
          </div>
          {loading ? <Skeleton className="h-64 rounded-xl" /> : <BestTimesChart data={bestTimesHistory} />}
        </Card>
      </div>

      {/* Recent sessions */}
      <Card className="overflow-hidden">
        <div className="p-6 pb-4">
          <p className="font-display font-semibold text-[var(--color-ink)]">Recent Sessions</p>
          <p className="text-xs text-[var(--color-mist)]">Your last 5 training sessions</p>
        </div>
        {loading ? (
          <div className="p-6 pt-0 space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-14 rounded-xl" />
            ))}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-[var(--color-mist)] border-y border-[var(--color-line)]">
                  <th className="font-medium px-6 py-3">Date</th>
                  <th className="font-medium px-6 py-3">Focus</th>
                  <th className="font-medium px-6 py-3">Duration</th>
                  <th className="font-medium px-6 py-3">Distance</th>
                  <th className="font-medium px-6 py-3">Rating</th>
                </tr>
              </thead>
              <tbody>
                {recentSessions.map((s) => (
                  <tr key={s.id} className="border-b border-[var(--color-line)] last:border-0 hover:bg-[var(--color-surface-alt)] transition-colors">
                    <td className="px-6 py-4 text-[var(--color-ink-soft)] whitespace-nowrap">{s.date}</td>
                    <td className="px-6 py-4 text-[var(--color-ink)] font-medium">{s.focus}</td>
                    <td className="px-6 py-4 text-[var(--color-ink-soft)] font-mono-num whitespace-nowrap">{s.duration}</td>
                    <td className="px-6 py-4 text-[var(--color-ink-soft)] font-mono-num whitespace-nowrap">{s.distance}</td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center gap-1 font-mono-num text-[var(--color-blue-600)] bg-[var(--color-pool-50)] px-2 py-0.5 rounded-md">
                        {s.rating}/10
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
