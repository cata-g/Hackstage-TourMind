"use client";
// Aprobă / Respinge with a mandatory reason (23 §10); shared by the two proposal cards.
import { useState } from "react";
import { ApiError, apiJson } from "@/lib/api";
import { useToast } from "@/components/Toast";
import styles from "./radar.module.css";
import type { ApprovalStatus, DecisionResult } from "./types";

export const STATUS_LABEL: Record<ApprovalStatus, string> = {
  proposed: "propusă", approved: "aprobată", edited: "aprobată cu modificări", rejected: "respinsă",
};

export async function decide(id: string, body: Record<string, unknown>): Promise<DecisionResult> {
  return apiJson<DecisionResult>(`/api/approvals/${id}/decision`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
}

export function errorText(err: unknown): string {
  if (err instanceof ApiError) {
    return typeof err.detail === "string" ? err.detail : `Eroare ${err.status}`;
  }
  return "API indisponibil";
}

export function DecisionBar({ approvalId, onApprove, approveLabel, onDecided, extra }: {
  approvalId: string;
  onApprove: () => Promise<DecisionResult>;
  approveLabel: string;
  onDecided: (result: DecisionResult) => void;
  extra?: React.ReactNode;
}) {
  const toast = useToast();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (call: () => Promise<DecisionResult>, ok: string) => {
    setBusy(true);
    try {
      const result = await call();
      toast(ok, "success");
      onDecided(result);
    } catch (err) {
      toast(errorText(err), "error");
    } finally {
      setBusy(false);
    }
  };

  if (rejecting) {
    return (
      <div className={styles.decision}>
        <label className={styles.field}>
          Motivul respingerii
          <input value={reason} onChange={(e) => setReason(e.target.value)} data-testid={`reject-reason-${approvalId}`} />
        </label>
        <button type="button" className="button" disabled={busy || !reason.trim()}
          onClick={() => run(() => decide(approvalId, { decision: "reject", comment: reason }), "Propunere respinsă")}>
          Confirmă respingerea
        </button>
        <button type="button" className={styles.linkButton} onClick={() => setRejecting(false)}>Renunță</button>
      </div>
    );
  }
  return (
    <div className={styles.decision}>
      <button type="button" className="button" disabled={busy} onClick={() => run(onApprove, "Propunere aprobată")}>
        {approveLabel}
      </button>
      {extra}
      <button type="button" className={styles.secondaryButton} disabled={busy} onClick={() => setRejecting(true)}>
        Respinge
      </button>
    </div>
  );
}
