import { EmptyState } from "@/components/States";

// Read-only day sheet shared by link, for people without an account (22, #42).
export default async function DaySheetPage({ params }: { params: Promise<{ token: string }> }) {
  await params;
  return (
    <>
      <h1>Programul zilei</h1>
      <EmptyState title="În curând">Programul zilei, doar pentru citire.</EmptyState>
    </>
  );
}
