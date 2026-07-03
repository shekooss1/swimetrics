import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { PerformancePoint } from "../types";

export default function PerformanceChart({ data }: { data: PerformancePoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
        <defs>
          <linearGradient id="timeGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2E6FE0" stopOpacity={0.28} />
            <stop offset="100%" stopColor="#2E6FE0" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="4 8" stroke="#E4EBF2" vertical={false} />
        <XAxis
          dataKey="session"
          tick={{ fontSize: 12, fill: "#8598AC" }}
          axisLine={{ stroke: "#E4EBF2" }}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 12, fill: "#8598AC" }}
          axisLine={false}
          tickLine={false}
          domain={["dataMin - 0.3", "dataMax + 0.3"]}
          width={40}
        />
        <Tooltip
          contentStyle={{
            borderRadius: 12,
            border: "1px solid #E4EBF2",
            fontSize: 13,
            fontFamily: "Inter, sans-serif",
            boxShadow: "0 8px 24px rgba(11,27,43,0.08)",
          }}
          formatter={(value) => [`${value}s`, "Time"]}
        />
        <Area
          type="monotone"
          dataKey="time"
          stroke="#2E6FE0"
          strokeWidth={2.5}
          fill="url(#timeGrad)"
          dot={{ r: 3, fill: "#2E6FE0", strokeWidth: 0 }}
          activeDot={{ r: 5, fill: "#21C9E0" }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
