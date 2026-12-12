import { EmptyState } from "@/components/States";

// Concert page from the QR (01 §11): consent, then the upload (#17, #24).
export default async function ConcertPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  return (
    <>
      <h1>Concertul</h1>
      <p className="muted" data-testid="concert-code">
        {code}
      </p>
      <EmptyState title="În curând">Aici îți dai acordul și încarci clipurile și pozele de la concert.</EmptyState>
    </>
  );
}
