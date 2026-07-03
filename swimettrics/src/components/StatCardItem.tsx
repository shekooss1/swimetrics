import Card from "./Card";
import Icon from "./IconMap";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import type { StatCard } from "../types";

export default function StatCardItem({ stat }: { stat: StatCard }) {
  return (
    <Card hover className="p-5">
      <div className="flex items-start justify-between">
        <div className="w-9 h-9 rounded-lg bg-[var(--color-pool-50)] flex items-center justify-center text-[var(--color-blue-600)]">
          <Icon name={stat.icon} className="w-4.5 h-4.5" />
        </div>
        {stat.delta && (
          <span
            className={`inline-flex items-center gap-0.5 text-xs font-medium font-mono-num px-1.5 py-0.5 rounded-md ${
              stat.deltaDirection === "up"
                ? "text-emerald-600 bg-emerald-50"
                : "text-[var(--color-cyan-600)] bg-[var(--color-pool-50)]"
            }`}
          >
            {stat.deltaDirection === "up" ? (
              <ArrowUpRight className="w-3 h-3" />
            ) : (
              <ArrowDownRight className="w-3 h-3" />
            )}
            {stat.delta}
          </span>
        )}
      </div>
      <p className="mt-4 text-2xl font-display font-semibold text-[var(--color-ink)] font-mono-num">
        {stat.value}
      </p>
      <p className="text-xs text-[var(--color-mist)] mt-1">{stat.unit}</p>
      <p className="text-sm font-medium text-[var(--color-ink-soft)] mt-2">{stat.label}</p>
    </Card>
  );
}
