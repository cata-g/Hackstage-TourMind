-- TourMind initial schema, from prd/02-date-comune.md §3.
-- Conventions (02 §2): uuid PKs, created_at on every table, timestamps in UTC,
-- concert_t in seconds numeric(9,3), money in RON numeric(12,2), enums as text + CHECK,
-- real deletion of fan data (ON DELETE CASCADE).

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- ---------------------------------------------------------------- 3.1 organization

CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email         text NOT NULL UNIQUE,
    name          text NOT NULL,
    password_hash text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tours (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                     text NOT NULL,
    artist_name              text NOT NULL,
    artist_tone              text,
    aftermovie_song_id       uuid,  -- FK to songs, added after songs exists
    artist_approval_required boolean NOT NULL DEFAULT false,
    -- MinIO keys of the tour assets
    overlay_key              text,
    lut_key                  text,
    intro_key                text,
    outro_key                text,
    poster_template_key      text,
    created_at               timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tour_members (
    tour_id    uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role       text NOT NULL CHECK (role IN ('tour_manager', 'artist', 'crew', 'label', 'photographer')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tour_id, user_id)
);

CREATE TABLE venues (
    id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                     text NOT NULL,
    city                     text NOT NULL,
    address                  text,
    lat                      double precision,
    lon                      double precision,
    capacity_total           integer NOT NULL,
    stage_width_m            numeric(6,2),
    stage_depth_m            numeric(6,2),
    power_32a_circuits       integer,
    rent_price_ron           numeric(12,2),
    prep_hours               numeric(5,2),
    rules_text               text,
    layout_svg_key           text,
    production_contact_name  text,
    production_contact_email text,
    production_contact_phone text,
    language                 text NOT NULL DEFAULT 'ro',
    data_label               text NOT NULL CHECK (data_label IN ('real', 'demonstrativ')),
    created_at               timestamptz NOT NULL DEFAULT now()
);

-- categories shared with rider_items (21 §4)
CREATE TABLE venue_equipment (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id        uuid NOT NULL REFERENCES venues (id) ON DELETE CASCADE,
    category        text NOT NULL CHECK (category IN ('mic', 'di', 'monitor', 'iem', 'backline', 'riser', 'stage',
                                                      'power', 'foh', 'lighting', 'hospitality', 'other')),
    item            text NOT NULL,
    item_normalized text NOT NULL,
    qty             integer NOT NULL,
    spec            jsonb,  -- dimensions, e.g. {"w_m":2,"d_m":2} for a riser
    notes           text,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE venue_zones (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id   uuid NOT NULL REFERENCES venues (id) ON DELETE CASCADE,
    code       text NOT NULL,
    name       text NOT NULL,
    type       text NOT NULL CHECK (type IN ('seated', 'standing')),
    capacity   integer NOT NULL,
    geometry   jsonb NOT NULL,  -- {"kind":"rect","x":…,"y":…,"w":…,"h":…} in venue plan coordinates
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (venue_id, code)
);

CREATE TABLE concerts (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id          uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    venue_id         uuid NOT NULL REFERENCES venues (id),
    code             text NOT NULL UNIQUE,  -- appears in the QR, e.g. ecou-cluj
    date             date NOT NULL,
    stage_time_local time NOT NULL,
    timezone         text NOT NULL DEFAULT 'Europe/Bucharest',
    stage_start_utc  timestamptz,  -- computed from date + stage_time_local + timezone
    status           text NOT NULL CHECK (status IN ('planned', 'today', 'done')),
    uploads_open     boolean NOT NULL DEFAULT false,
    ticket_price_ron numeric(12,2),
    fees_pct         numeric(5,4) DEFAULT 0.10,  -- ticket fees and taxes
    cost_total_ron   numeric(12,2),
    cost_source      text CHECK (cost_source IN ('manual', 'tour_planner')),
    demo_stats       jsonb,  -- demo concerts only: {"participants","clips","photos","clips_placed"}
    data_label       text NOT NULL CHECK (data_label IN ('real', 'demonstrativ')),
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE songs (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id             uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    ref                 text NOT NULL,  -- short id used in test files and LLM JSON, e.g. ecou
    title               text NOT NULL,
    duration_s          numeric(9,3) NOT NULL,
    tempo               text NOT NULL CHECK (tempo IN ('slow', 'up')),
    is_title_track      boolean NOT NULL DEFAULT false,
    bpm                 real,
    reference_audio_key text,
    analysis_key        text,  -- beats and sections JSON in MinIO
    sections_source     text CHECK (sections_source IN ('allin1', 'manual')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tour_id, ref)
);

ALTER TABLE tours
    ADD CONSTRAINT tours_aftermovie_song_id_fkey
    FOREIGN KEY (aftermovie_song_id) REFERENCES songs (id) ON DELETE SET NULL;

-- planned setlist
CREATE TABLE setlist (
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    position   integer NOT NULL,
    song_id    uuid NOT NULL REFERENCES songs (id),
    is_encore  boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (concert_id, position)
);

-- performed setlist; source 'order' = rough estimate from setlist order (10 §8.4)
CREATE TABLE setlist_performed (
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    position   integer NOT NULL,
    song_id    uuid NOT NULL REFERENCES songs (id),
    start_t    numeric(9,3),
    end_t      numeric(9,3),
    source     text NOT NULL CHECK (source IN ('manual', 'seed', 'estimated', 'order')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (concert_id, position)
);

-- ---------------------------------------------------------------- 3.2 fans and media

CREATE TABLE fans (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id            uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    token_hash            text NOT NULL UNIQUE,
    email                 text,
    consent_processing_at timestamptz NOT NULL,
    consent_promo         boolean NOT NULL,
    consent_promo_at      timestamptz,
    consent_version       text NOT NULL,
    created_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE media (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id         uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    fan_id             uuid REFERENCES fans (id) ON DELETE CASCADE,
    user_id            uuid REFERENCES users (id) ON DELETE SET NULL,
    source             text NOT NULL CHECK (source IN ('fan', 'pro', 'team')),
    type               text NOT NULL CHECK (type IN ('video', 'photo')),
    storage_key        text NOT NULL,
    proxy_key          text,
    audio_key          text,
    thumbs_prefix      text,
    embeddings_key     text,
    sha256             text NOT NULL,
    duplicate_of       uuid REFERENCES media (id) ON DELETE SET NULL,
    mime               text NOT NULL,
    size_bytes         bigint NOT NULL,
    original_filename  text,
    captured_at        timestamptz,
    captured_at_source text CHECK (captured_at_source IN ('exif', 'quicktime', 'upload')),
    device_model       text,
    duration_s         numeric(9,3),
    width              integer,
    height             integer,
    fps                real,
    rotation           integer,
    status             text NOT NULL CHECK (status IN ('uploaded', 'processing', 'placed', 'unplaced', 'failed', 'duplicate')),
    error              text,
    song_id            uuid REFERENCES songs (id),
    offset_in_song_s   numeric(9,3),
    concert_offset_s   numeric(9,3),
    sync_method        text CHECK (sync_method IN ('audio_song', 'audio_anchor', 'exif', 'visual', 'manual')),
    sync_confidence    real CHECK (sync_confidence BETWEEN 0 AND 1),
    consent_promo      boolean NOT NULL,  -- copied from the fan at upload; true for pro and team
    hidden             boolean NOT NULL DEFAULT false,
    analyzed_at        timestamptz,
    meta               jsonb,  -- technical metadata, never GPS
    created_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX media_concert_sha256_idx ON media (concert_id, sha256);
CREATE INDEX media_fan_id_idx ON media (fan_id);

-- 2 s analysis windows; t0/t1 are seconds in the clip, all scores real in [0, 1]
CREATE TABLE media_windows (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    media_id     uuid NOT NULL REFERENCES media (id) ON DELETE CASCADE,
    concert_id   uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    t0           numeric(9,3) NOT NULL,
    t1           numeric(9,3) NOT NULL,
    concert_t0   numeric(9,3),
    song_id      uuid REFERENCES songs (id),
    section      text,
    crowd_volume real,
    singing      real,
    motion       real,
    blur         real,
    shake        real,
    exposure     real,
    quality      real,
    shot_type    text,
    shot_conf    real,
    faces        integer,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX media_windows_concert_t0_idx ON media_windows (concert_id, concert_t0);

-- 10 s windows on the concert axis; t = concert_t at the window start
CREATE TABLE reaction_timeline (
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    t          numeric(9,3) NOT NULL,
    song_id    uuid REFERENCES songs (id),
    reaction   real,  -- null when confidence = 'none'
    volume     real,
    singing    real,
    density    real,
    motion     real,
    n_sources  integer NOT NULL,
    confidence text NOT NULL CHECK (confidence IN ('high', 'medium', 'low', 'none')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (concert_id, t)
);

CREATE TABLE reactions (
    concert_id   uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    song_id      uuid NOT NULL REFERENCES songs (id),
    mean         real,
    peak         real,
    t_peak       numeric(9,3),
    n_clips      integer NOT NULL,
    n_users      integer NOT NULL,
    insufficient boolean NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (concert_id, song_id)
);

CREATE TABLE edl (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id        uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    mode              text NOT NULL CHECK (mode IN ('fan', 'tour')),
    kind              text NOT NULL CHECK (kind IN ('personal_clip', 'poster', 'aftermovie', 'reel', 'teaser', 'carousel_image')),
    fan_id            uuid REFERENCES fans (id) ON DELETE CASCADE,
    target_concert_id uuid REFERENCES concerts (id),  -- concert promoted by a teaser
    json              jsonb NOT NULL,  -- contracts/json/edl.schema.json
    model             text,
    prompt_version    text,
    fallback_used     boolean NOT NULL DEFAULT false,
    validation        jsonb,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE renders (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id        uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    edl_id            uuid REFERENCES edl (id) ON DELETE SET NULL,
    fan_id            uuid REFERENCES fans (id) ON DELETE CASCADE,
    kind              text NOT NULL CHECK (kind IN ('personal_clip', 'poster', 'aftermovie', 'reel', 'teaser', 'carousel_image')),
    target_concert_id uuid REFERENCES concerts (id),
    storage_key       text,
    thumbnail_key     text,
    width             integer,
    height            integer,
    duration_s        numeric(9,3),
    status            text NOT NULL CHECK (status IN ('queued', 'rendering', 'ready', 'draft', 'approved', 'rejected',
                                                      'failed', 'needs_rerender')),
    approved_by       uuid REFERENCES users (id),
    approved_at       timestamptz,
    error             text,
    created_at        timestamptz NOT NULL DEFAULT now()
);

-- job queue, consumed with SELECT ... FOR UPDATE SKIP LOCKED (00 §7)
CREATE TABLE jobs (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        text NOT NULL CHECK (kind IN ('analyze_song', 'ingest_media', 'recompute_reactions', 'montage_fan',
                                              'montage_tour', 'report_generate', 'rider_extract', 'rider_audit',
                                              'index_document', 'radar_recompute', 'radar_proposals')),
    concert_id  uuid REFERENCES concerts (id) ON DELETE CASCADE,
    payload     jsonb NOT NULL,
    status      text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed')),
    attempts    integer NOT NULL DEFAULT 0,
    error       text,
    started_at  timestamptz,
    finished_at timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX jobs_status_created_at_idx ON jobs (status, created_at);

-- ---------------------------------------------------------------- 3.3 tickets

CREATE TABLE ticket_sales (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    date       date NOT NULL,
    zone_id    uuid REFERENCES venue_zones (id),  -- null = sale without a zone
    sold       integer NOT NULL,  -- tickets sold on that day, not cumulative
    source     text NOT NULL CHECK (source IN ('csv', 'seed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (concert_id, date, zone_id)
);

-- expected cumulative share of tickets sold N days before the concert; interpolated linearly
CREATE TABLE sales_curve (
    days_before    integer PRIMARY KEY,
    expected_share numeric(5,4) NOT NULL CHECK (expected_share BETWEEN 0 AND 1),
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- 3.5 documents (before riders, which reference them)

CREATE TABLE documents (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id       uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    concert_id    uuid REFERENCES concerts (id) ON DELETE CASCADE,
    venue_id      uuid REFERENCES venues (id) ON DELETE CASCADE,
    kind          text NOT NULL CHECK (kind IN ('rider', 'venue_sheet', 'venue_rules', 'day_sheet', 'contract', 'other')),
    title         text NOT NULL,
    storage_key   text,
    mime          text,
    visibility    text NOT NULL CHECK (visibility IN ('team', 'managers')),
    version       integer NOT NULL DEFAULT 1,
    superseded_by uuid REFERENCES documents (id) ON DELETE SET NULL,
    indexed_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- embedding dimension depends on the model chosen at hour 0 (02 §10); 1024 = multilingual-e5-large / bge-m3
CREATE TABLE doc_chunks (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    page        integer,
    section     text,
    text        text NOT NULL,
    embedding   vector(1024) NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX doc_chunks_embedding_idx ON doc_chunks USING hnsw (embedding vector_cosine_ops);

-- ---------------------------------------------------------------- 3.4 rider

CREATE TABLE riders (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id     uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES documents (id),
    version     integer NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE rider_items (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rider_id        uuid NOT NULL REFERENCES riders (id) ON DELETE CASCADE,
    category        text NOT NULL CHECK (category IN ('mic', 'di', 'monitor', 'iem', 'backline', 'riser', 'stage',
                                                      'power', 'foh', 'lighting', 'hospitality', 'other')),
    item            text NOT NULL,
    item_normalized text NOT NULL,
    qty             integer NOT NULL,
    channel         text,  -- e.g. "12" or "8-10, 15-16"
    spec            jsonb,  -- minimum dimensions for stage and riser, e.g. {"min_w_m":10,"min_d_m":6}
    brought_by_band boolean NOT NULL DEFAULT false,
    notes           text,
    source_page     integer,
    raw_text        text,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE rider_audits (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    rider_id   uuid NOT NULL REFERENCES riders (id) ON DELETE CASCADE,
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    venue_id   uuid NOT NULL REFERENCES venues (id),
    status     text NOT NULL CHECK (status IN ('done', 'failed')),
    counts     jsonb,  -- {"green":…,"yellow":…,"red":…}
    stage_plot jsonb,  -- contracts/json/stage_plot.schema.json
    error      text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE rider_checks (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    audit_id          uuid NOT NULL REFERENCES rider_audits (id) ON DELETE CASCADE,
    rider_item_id     uuid REFERENCES rider_items (id) ON DELETE CASCADE,
    requirement_label text NOT NULL,
    status            text NOT NULL CHECK (status IN ('green', 'yellow', 'red')),
    venue_value       text,
    reason            text NOT NULL,
    resolved_at       timestamptz,
    resolved_note     text,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE rider_emails (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    audit_id   uuid NOT NULL REFERENCES rider_audits (id) ON DELETE CASCADE,
    to_email   text,
    subject    text NOT NULL,
    body       text NOT NULL,
    status     text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'copied', 'opened_mailto')),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- 3.5 crew copilot and reports

-- share_token is stored as is (not hashed) so the tour manager can copy the link again
CREATE TABLE day_sheets (
    concert_id  uuid PRIMARY KEY REFERENCES concerts (id) ON DELETE CASCADE,
    items       jsonb NOT NULL,  -- [{"time":"14:00","label":"…","note":"…"}]
    hotel       jsonb,
    contacts    jsonb,  -- [{"name","role","phone","visibility"}]
    share_token text UNIQUE,
    document_id uuid REFERENCES documents (id) ON DELETE SET NULL,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE copilot_messages (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    question   text NOT NULL,
    answer     jsonb NOT NULL,  -- contracts/json/copilot_answer.schema.json
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE show_issues (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id  uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    reported_by uuid REFERENCES users (id) ON DELETE SET NULL,
    text        text NOT NULL,
    severity    text NOT NULL CHECK (severity IN ('info', 'minor', 'major')),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE show_reports (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id   uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    json         jsonb NOT NULL,  -- contracts/json/show_report.schema.json
    summary_text text,
    model        text,
    data_label   text NOT NULL CHECK (data_label IN ('real', 'demonstrativ')),
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- 3.6 tour radar and approvals

-- status 'edited' = approved with changes; the final version is in edited_payload
CREATE TABLE approvals (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id     uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN ('render', 'post', 'setlist')),
    ref_id         uuid,  -- e.g. renders.id
    payload        jsonb NOT NULL,
    status         text NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'approved', 'edited', 'rejected')),
    edited_payload jsonb,
    comment        text,
    proposed_by    text NOT NULL CHECK (proposed_by IN ('agent', 'user')),
    decided_by     uuid REFERENCES users (id),
    decided_at     timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT approvals_reject_needs_comment CHECK (status <> 'rejected' OR coalesce(btrim(comment), '') <> '')
);

-- ---------------------------------------------------------------- 3.7 tour planner

CREATE TABLE city_profiles (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    city              text NOT NULL UNIQUE,
    population        integer,
    population_source text,
    audience_notes    text,
    promo_methods     jsonb,  -- [{"method","why","source_url"}]
    neighbors         jsonb,  -- [{"city","km","drive_min"}]
    data_label        text NOT NULL CHECK (data_label IN ('real', 'demonstrativ')),
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE budget_lines (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    concert_id    uuid NOT NULL REFERENCES concerts (id) ON DELETE CASCADE,
    category      text NOT NULL CHECK (category IN ('rent', 'crew', 'production', 'transport', 'accommodation',
                                                    'marketing', 'other')),
    label         text NOT NULL,
    qty           numeric(12,2) NOT NULL,
    unit_cost_ron numeric(12,2) NOT NULL,
    amount_ron    numeric(12,2) GENERATED ALWAYS AS (qty * unit_cost_ron) STORED,
    notes         text,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE team_roster (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tour_id            uuid NOT NULL REFERENCES tours (id) ON DELETE CASCADE,
    name               text NOT NULL,
    role_label         text NOT NULL,
    phone              text,
    email              text,
    day_rate_ron       numeric(12,2),
    availability_notes text,
    backup_name        text,
    visibility         text NOT NULL DEFAULT 'managers' CHECK (visibility IN ('team', 'managers')),
    created_at         timestamptz NOT NULL DEFAULT now()
);
