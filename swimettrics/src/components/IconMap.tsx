import {
  Timer,
  Activity,
  TrendingUp,
  Waves,
  Ruler,
  Route,
  Star,
  type LucideIcon,
} from "lucide-react";

export const iconMap: Record<string, LucideIcon> = {
  timer: Timer,
  activity: Activity,
  "trending-up": TrendingUp,
  waves: Waves,
  ruler: Ruler,
  route: Route,
  star: Star,
};

export default function Icon({ name, className = "" }: { name: string; className?: string }) {
  const Component = iconMap[name] ?? Activity;
  return <Component className={className} />;
}
