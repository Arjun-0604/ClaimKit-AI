"use client";

import { LayoutDashboard, LogOut, Menu, PlusCircle, Settings, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/brand";
import { Spinner } from "@/components/ui/primitives";
import { authConfigured, getSupabase } from "@/lib/supabase";
import { cn } from "@/lib/utils";

const nav = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/cases/new", label: "New case", icon: PlusCircle },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(!authConfigured);
  const [open, setOpen] = useState(false);

  // Auth gate: with Supabase configured, unauthenticated users are sent to /login.
  useEffect(() => {
    const sb = getSupabase();
    if (!sb) return;
    sb.auth.getSession().then(({ data }) => {
      if (!data.session) router.replace("/login");
      else setReady(true);
    });
    const { data: sub } = sb.auth.onAuthStateChange((_e, session) => {
      if (!session) router.replace("/login");
    });
    return () => sub.subscription.unsubscribe();
  }, [router]);

  useEffect(() => setOpen(false), [pathname]);

  async function signOut() {
    await getSupabase()?.auth.signOut();
    router.push("/login");
  }

  if (!ready) return <Spinner label="Checking your session…" />;

  const sidebar = (
    <div className="flex h-full flex-col bg-navy-950 p-4">
      <div className="mb-6 px-2"><Logo light /></div>
      <nav className="flex-1 space-y-1" aria-label="Main">
        {nav.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || (href === "/dashboard" && pathname.startsWith("/cases") && !pathname.startsWith("/cases/new"));
          return (
            <Link key={href} href={href} className={cn("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors", active ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5 hover:text-white")}>
              <Icon className="h-4 w-4" aria-hidden /> {label}
            </Link>
          );
        })}
      </nav>
      <div className="space-y-2 border-t border-white/10 pt-4 text-xs text-slate-400">
        {!authConfigured && <p className="rounded-md bg-amber-400/10 px-2 py-1.5 text-amber-200">Demo mode: single local user</p>}
        {authConfigured && (
          <button onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-white/5 hover:text-white">
            <LogOut className="h-4 w-4" aria-hidden /> Sign out
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden w-60 shrink-0 lg:block"><div className="fixed inset-y-0 w-60">{sidebar}</div></aside>
      <div className="sticky top-0 z-30 flex items-center justify-between bg-navy-950 px-4 py-3 lg:hidden">
        <Logo light />
        <button aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)} className="text-white">{open ? <X /> : <Menu />}</button>
      </div>
      {open && <div className="fixed inset-x-0 top-[57px] z-20 h-[calc(100vh-57px)] lg:hidden">{sidebar}</div>}
      <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 sm:py-8"><div className="mx-auto max-w-6xl animate-fadeUp">{children}</div></main>
    </div>
  );
}
