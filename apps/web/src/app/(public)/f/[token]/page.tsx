import { EmptyState } from "@/components/States";

// The fan's personal page (01 §11): progress, result, delete my materials (#24, #29).
// The token is never shown or logged on the page.
export default async function FanPage({ params }: { params: Promise<{ token: string }> }) {
  await params;
  return (
    <>
      <h1>Clipul tău</h1>
      <EmptyState title="În curând">Aici vezi progresul, clipul tău și poți șterge materialele încărcate.</EmptyState>
    </>
  );
}
