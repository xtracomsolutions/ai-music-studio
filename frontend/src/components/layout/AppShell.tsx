"use client";

import { FolderOpen, LayoutDashboard, LogOut, Settings, Upload } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Badge } from "@/components/shared/Card";
import { cn } from "@/components/shared/cn";
import { Logo } from "@/components/shared/Logo";
import { PageLoader } from "@/components/shared/Spinner";
import { useCurrentUser, useLogout } from "@/hooks/useAuth";
import { UNAUTHORIZED_EVENT } from "@/services/api/client";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  phase?: number; // not yet available: shown disabled with the phase it arrives in
}

export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/library", label: "Library", icon: FolderOpen },
  { href: "/import", label: "Import", icon: Upload, phase: 2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`) || (href === "/library" && pathname.startsWith("/projects/"));
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { data: user, isLoading, error } = useCurrentUser();
  const logout = useLogout();

  useEffect(() => {
    const onUnauthorized = () => router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [router]);

  if (isLoading || (!user && !error)) return <PageLoader label="Loading your studio" />;
  if (!user) return <PageLoader label="Redirecting to sign in" />;

  const initials = user.profile.display_name
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="flex min-h-dvh">
      {/* Desktop / tablet sidebar */}
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-border bg-bg-2/80 px-3 py-4 md:flex">
        <Link href="/dashboard" className="px-2 pb-6">
          <Logo />
        </Link>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
          {NAV_ITEMS.map(({ href, label, icon: Icon, phase }) =>
            phase ? (
              <span
                key={href}
                aria-disabled="true"
                title={`Available in Phase ${phase}`}
                className="flex h-10 cursor-not-allowed items-center gap-3 rounded-lg px-3 text-sm text-muted/50"
              >
                <Icon size={18} />
                {label}
                <Badge className="ml-auto">Phase {phase}</Badge>
              </span>
            ) : (
              <Link
                key={href}
                href={href}
                aria-current={isActive(pathname, href) ? "page" : undefined}
                className={cn(
                  "flex h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors",
                  isActive(pathname, href) ? "bg-accent-soft text-text" : "text-muted hover:bg-panel hover:text-text",
                )}
              >
                <Icon size={18} className={isActive(pathname, href) ? "text-accent" : undefined} />
                {label}
              </Link>
            ),
          )}
        </nav>
        <div className="flex items-center gap-3 rounded-xl border border-border bg-panel p-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent">
            {initials}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium">{user.profile.display_name}</span>
            <span className="block truncate text-xs text-muted capitalize">{user.plan} plan</span>
          </span>
          <button
            onClick={() => logout.mutate()}
            aria-label="Sign out"
            title="Sign out"
            className="rounded-md p-1.5 text-muted hover:bg-panel-hover hover:text-text"
          >
            <LogOut size={16} />
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-bg/90 px-4 backdrop-blur md:hidden">
          <Logo />
          <button
            onClick={() => logout.mutate()}
            aria-label="Sign out"
            className="rounded-md p-2 text-muted hover:text-text"
          >
            <LogOut size={18} />
          </button>
        </header>

        <main className="flex-1 px-4 pt-5 pb-28 sm:px-6 md:px-8 md:pt-8 md:pb-10">{children}</main>

        {/* Mobile bottom navigation */}
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-border bg-bg-2/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
        >
          {NAV_ITEMS.map(({ href, label, icon: Icon, phase }) => (
            <Link
              key={href}
              href={phase ? "#" : href}
              aria-disabled={phase ? "true" : undefined}
              onClick={phase ? (e) => e.preventDefault() : undefined}
              aria-current={!phase && isActive(pathname, href) ? "page" : undefined}
              className={cn(
                "flex h-16 flex-col items-center justify-center gap-1 text-[11px]",
                phase ? "text-muted/40" : isActive(pathname, href) ? "text-accent" : "text-muted",
              )}
            >
              <Icon size={20} />
              {label}
            </Link>
          ))}
        </nav>
      </div>
    </div>
  );
}
