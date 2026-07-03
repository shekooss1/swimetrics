import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import type { BestTimeEntry } from "../types";

export default function BestTimesChart({ data }: { data: BestTimeEntry[] }) {
  const chartData = data
    .slice()
    .reverse()
    .map((d) => ({ ...d, seconds: parseFloat(d.time) }));

  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={chartData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }} barCategoryGap="28%">
        <CartesianGrid strokeDasharray="4 8" stroke="#E4EBF2" vertical={false} />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: "#8598AC" }}
          axisLine={{ stroke: "#E4EBF2" }}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 12, fill: "#8598AC" }}
          axisLine={false}
          tickLine={false}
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
          formatter={(value, _name, item) => [`${value}s`, item.payload.event]}
        />
        <Bar dataKey="seconds" radius={[6, 6, 0, 0]}>
          {chartData.map((_, index) => (
            <Cell key={index} fill={index === chartData.length - 1 ? "#21C9E0" : "#CFE4F3"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
