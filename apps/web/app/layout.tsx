// Skeleton only: header, design tokens and the shared components come in #6.
import type { ReactNode } from "react";

export const metadata = {
  title: "TourMind",
  description: "Tour manager AI pentru artiști independenți",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ro">
      <body>{children}</body>
    </html>
  );
}
