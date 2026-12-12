// Dashboard pages (laptop): the shared header and the session. Each feature owns its folder below.
import type { ReactNode } from "react";
import { AppHeader } from "@/components/AppHeader";
import { SessionProvider } from "@/components/SessionProvider";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <SessionProvider>
      <AppHeader />
      <main className="dashboard">{children}</main>
    </SessionProvider>
  );
}
