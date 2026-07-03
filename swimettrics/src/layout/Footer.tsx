import { NavLink } from "react-router-dom";
import Logo from "../components/Logo";
import { Camera, AtSign, Video } from "lucide-react";

export default function Footer() {
  return (
    <footer className="bg-[var(--color-surface-alt)] border-t border-[var(--color-line)] mt-24">
      <div className="lane-wave" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-10">
          <div className="md:col-span-2">
            <Logo />
            <p className="mt-4 text-sm text-[var(--color-ink-soft)] max-w-sm leading-relaxed">
              Data-driven swim performance analysis for athletes who want to race faster,
              powered by real technique breakdowns and structured training feedback.
            </p>
            <div className="flex gap-3 mt-5">
              {[Camera, AtSign, Video].map((IconEl, i) => (
                <a
                  key={i}
                  href="#"
                  className="w-9 h-9 rounded-lg bg-white border border-[var(--color-line)] flex items-center justify-center text-[var(--color-ink-soft)] hover:text-[var(--color-blue-600)] hover:border-[var(--color-pool-200)] transition-colors"
                >
                  <IconEl className="w-4 h-4" />
                </a>
              ))}
            </div>
          </div>

          <div>
            <p className="text-sm font-semibold text-[var(--color-ink)] mb-3">Platform</p>
            <ul className="space-y-2 text-sm text-[var(--color-ink-soft)]">
              <li><NavLink to="/dashboard" className="hover:text-[var(--color-blue-600)]">Dashboard</NavLink></li>
              <li><NavLink to="/video-analysis" className="hover:text-[var(--color-blue-600)]">Video Analysis</NavLink></li>
              <li><NavLink to="/programs" className="hover:text-[var(--color-blue-600)]">Programs</NavLink></li>
            </ul>
          </div>

          <div>
            <p className="text-sm font-semibold text-[var(--color-ink)] mb-3">Company</p>
            <ul className="space-y-2 text-sm text-[var(--color-ink-soft)]">
              <li><NavLink to="/about" className="hover:text-[var(--color-blue-600)]">About Us</NavLink></li>
              <li><NavLink to="/login" className="hover:text-[var(--color-blue-600)]">Login</NavLink></li>
              <li><NavLink to="/signup" className="hover:text-[var(--color-blue-600)]">Sign Up</NavLink></li>
            </ul>
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-[var(--color-line)] flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[var(--color-mist)]">
          <p>© 2026 Swimettrics. All rights reserved.</p>
          <p>Built for swimmers, by swimmers.</p>
        </div>
      </div>
    </footer>
  );
}
