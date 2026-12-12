-- Rider Auditor (21 §5.1, #35): the result of `rider_extract` on the rider itself.
-- status: pending until the job runs; done with the extraction check; failed with the error (e.g. scanned_pdf).
-- extraction: {"message", "ok", "table_page", "channels": {"expected": [...], "missing": [...], "duplicated": [...]},
--              "source": "llm" | "rules", "requirements": n}
ALTER TABLE riders
    ADD COLUMN status     text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'failed')),
    ADD COLUMN extraction jsonb,
    ADD COLUMN error      text;
