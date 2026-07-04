import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { Menu, X, LogOut } from "lucide-react";
import Logo from "../components/Logo";
import Button from "../components/Button";
import { useAuth } from "../auth/AuthContext";

const publicNav = [
  { label: "Programs", path: "/programs" },
  { label: "About Us", path: "/about" },
];
const swimmerNav = [
  { label: "Dashboard", path: "/dashboard" },
  ...publicNav,
];
// Admins get the admin dashboard + the standalone analyzer (never swimmer-side).
const adminNav = [
  { label: "Admin", path: "/admin" },
  { label: "Video Analysis", path: "/video-analysis" },
  ...publicNav,
];

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const isAuthenticated = user !== null;

  const navItems = !user ? publicNav : user.role === "admin" ? adminNav : swimmerNav;

  const handleLogout = () => {
    logout();
    navigate("/");
  };

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-2 rounded-lg text-sm font-medium transition-colors duration-200 ${
      isActive
        ? "text-[var(--color-blue-600)] bg-[var(--color-pool-50)]"
        : "text-[var(--color-ink-soft)] hover:text-[var(--color-ink)] hover:bg-[var(--color-surface-alt)]"
    }`;

  return (
    <header className="sticky top-0 z-50 bg-white/85 backdrop-blur-md border-b border-[var(--color-line)]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <NavLink to="/" className="shrink-0">
            <Logo />
          </NavLink>

          <nav className="hidden lg:flex items-center gap-1">
            {navItems.map((item) => (
              <NavLink key={item.path} to={item.path} className={linkClass}>
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="hidden lg:flex items-center gap-3">
            {isAuthenticated ? (
              <>
                <span className="text-sm text-[var(--color-ink-soft)]">
                  Hi, <span className="font-medium text-[var(--color-ink)]">{user.name.split(" ")[0]}</span>
                </span>
                <Button variant="secondary" size="sm" onClick={handleLogout}>
                  <LogOut className="w-4 h-4" />
                  Logout
                </Button>
              </>
            ) : (
              <>
                <Button variant="ghost" size="sm" onClick={() => navigate("/login")}>
                  Login
                </Button>
                <Button variant="primary" size="sm" onClick={() => navigate("/signup")}>
                  Sign Up
                </Button>
              </>
            )}
          </div>

          <button
            className="lg:hidden w-9 h-9 flex items-center justify-center rounded-lg hover:bg-[var(--color-surface-alt)]"
            onClick={() => setOpen(!open)}
            aria-label="Toggle menu"
          >
            {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {open && (
        <div className="lg:hidden border-t border-[var(--color-line)] bg-white px-4 py-3 space-y-1 animate-fade-up">
          {navItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              className={linkClass}
              onClick={() => setOpen(false)}
              style={{ display: "block" }}
            >
              {item.label}
            </NavLink>
          ))}
          <div className="flex gap-2 pt-2">
            {isAuthenticated ? (
              <Button
                variant="secondary"
                size="sm"
                className="w-full"
                onClick={() => {
                  handleLogout();
                  setOpen(false);
                }}
              >
                <LogOut className="w-4 h-4" />
                Logout
              </Button>
            ) : (
              <>
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full"
                  onClick={() => {
                    navigate("/login");
                    setOpen(false);
                  }}
                >
                  Login
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  className="w-full"
                  onClick={() => {
                    navigate("/signup");
                    setOpen(false);
                  }}
                >
                  Sign Up
                </Button>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
