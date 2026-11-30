-- Step 1 review draft, PostgreSQL 17+; NOT applied to any database.
-- Integration prerequisite: the existing auth system owns public.users(id uuid).
-- Inspect its real schema before applying; never create a replacement auth system.
-- Existing stock_master tables also require a reviewed ALTER migration instead.
BEGIN;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'users'
      AND column_name = 'id' AND udt_name = 'uuid'
  ) THEN
    RAISE EXCEPTION 'Integrate existing public.users(id uuid) before applying this draft';
  END IF;
END $$;

ALTER TABLE public.users
  ADD COLUMN IF NOT EXISTS accepted_disclaimer_version text,
  ADD COLUMN IF NOT EXISTS accepted_disclaimer_at timestamptz;

-- Security identity is a PRD prerequisite, not another product module.
-- Provider identifiers/alias mapping are verified by backend tools, never the LLM.
CREATE TABLE public.stock_master (
  security_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ticker varchar(8) NOT NULL UNIQUE,
  aliases text[] NOT NULL DEFAULT '{}',
  name text NOT NULL,
  exchange text NOT NULL,
  security_type text NOT NULL,
  cik varchar(10),
  active boolean NOT NULL,
  verified_at timestamptz NOT NULL,
  CHECK (ticker ~ '^[A-Z]{1,5}([.-][A-Z]{1,2})?$'),
  CHECK (cik IS NULL OR cik ~ '^[0-9]{10}$')
);

-- One row is both a durable job and, on success, an immutable report snapshot.
CREATE TABLE public.research_reports (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  security_id uuid NOT NULL REFERENCES public.stock_master(security_id),
  -- admission_key coalesces refresh work BEFORE the final evidence hash exists.
  -- Include security, ET session, UTC bucket, versions and live/demo mode.
  admission_key text NOT NULL,
  cache_key text,
  status text NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued','fetching','analyzing','validating','completed','partial','failed')),
  stage text NOT NULL DEFAULT 'queued',
  attempt smallint NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 2),
  lease_token uuid,
  lease_until timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  queue_deadline_at timestamptz NOT NULL DEFAULT (now() + interval '60 seconds'),
  started_at timestamptz,
  -- First claim sets min(started_at + 120 seconds, created_at + 180 seconds).
  -- A takeover MUST retain the first claim's deadline_at and started_at.
  deadline_at timestamptz,
  finished_at timestamptz,
  expires_at timestamptz,
  -- Cache expiry and licensed retention are different clocks.
  retain_until timestamptz NOT NULL,
  purged_at timestamptz,
  analysis_as_of timestamptz,
  data_snapshot_jsonb jsonb,
  source_status_jsonb jsonb,
  report_jsonb jsonb,
  error_code text,
  model_version text NOT NULL,
  prompt_version text NOT NULL,
  schema_version text NOT NULL DEFAULT '1.0',
  -- Per-call reservation/settlement/uncertain outcome metadata survives restarts.
  -- Also records input/output tokens, configured rate version and cost in micro-USD.
  token_usage_jsonb jsonb NOT NULL DEFAULT '{"calls":[]}'::jsonb,
  upstream_attempt_count smallint NOT NULL DEFAULT 0
    CHECK (upstream_attempt_count BETWEEN 0 AND 12),
  CHECK (stage = status),
  CHECK ((lease_token IS NULL) = (lease_until IS NULL)),
  CHECK (queue_deadline_at <= created_at + interval '60 seconds'),
  CHECK (deadline_at IS NULL OR (started_at IS NOT NULL
    AND deadline_at <= started_at + interval '120 seconds'
    AND deadline_at <= created_at + interval '180 seconds')),
  CHECK (status NOT IN ('fetching','analyzing','validating') OR
    (attempt >= 1 AND lease_token IS NOT NULL AND deadline_at IS NOT NULL)),
  CHECK ((status IN ('completed','partial','failed')) = (finished_at IS NOT NULL)),
  CHECK (status NOT IN ('completed','partial') OR
    (cache_key IS NOT NULL AND expires_at IS NOT NULL
      AND (report_jsonb IS NOT NULL OR purged_at IS NOT NULL))),
  CHECK (status <> 'failed' OR error_code IS NOT NULL),
  CHECK (expires_at IS NULL OR expires_at <= retain_until),
  CHECK (purged_at IS NULL OR (status IN ('completed','partial','failed')
    AND report_jsonb IS NULL AND data_snapshot_jsonb IS NULL AND source_status_jsonb IS NULL)),
  CHECK (report_jsonb IS NULL OR jsonb_typeof(report_jsonb) = 'object'),
  CHECK (data_snapshot_jsonb IS NULL OR jsonb_typeof(data_snapshot_jsonb) = 'object')
);

CREATE UNIQUE INDEX research_reports_one_active_admission
  ON public.research_reports(admission_key)
  WHERE status IN ('queued','fetching','analyzing','validating');

CREATE UNIQUE INDEX research_reports_one_active_evidence
  ON public.research_reports(cache_key)
  WHERE cache_key IS NOT NULL AND status IN ('queued','fetching','analyzing','validating');

-- Completed keys are not globally unique: an expired snapshot can be regenerated.
CREATE INDEX research_reports_cache_lookup
  ON public.research_reports(cache_key, expires_at DESC)
  WHERE status IN ('completed','partial') AND purged_at IS NULL;

CREATE INDEX research_reports_candidate_cache
  ON public.research_reports(security_id, model_version, prompt_version, schema_version, expires_at DESC)
  WHERE status IN ('completed','partial') AND purged_at IS NULL;

CREATE INDEX research_reports_claim_queue
  ON public.research_reports(created_at, id) WHERE status = 'queued';

CREATE INDEX research_reports_expired_lease
  ON public.research_reports(lease_until)
  WHERE status IN ('fetching','analyzing','validating');

CREATE INDEX research_reports_retention ON public.research_reports(retain_until)
  WHERE purged_at IS NULL;

-- History is the user's request-to-shared-report mapping; no fourth history table.
CREATE TABLE public.analysis_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  report_id uuid NOT NULL REFERENCES public.research_reports(id) ON DELETE RESTRICT,
  idempotency_key uuid NOT NULL,
  -- Hash canonical ticker + disclaimer version; same key/different body => 409.
  request_fingerprint text NOT NULL,
  ticker varchar(8) NOT NULL,
  company_name text NOT NULL,
  cache_hit boolean NOT NULL DEFAULT false,
  quota_state text NOT NULL DEFAULT 'not_charged'
    CHECK (quota_state IN ('not_charged','reserved','settled','released')),
  -- UTC date of reservation, retained when releasing across midnight.
  quota_date date,
  created_at timestamptz NOT NULL DEFAULT now(),
  retain_until timestamptz NOT NULL DEFAULT (now() + interval '30 days'),
  UNIQUE (user_id, idempotency_key),
  CHECK ((quota_state = 'not_charged') = (quota_date IS NULL)),
  CHECK (NOT cache_hit OR quota_state IN ('not_charged','released')),
  CHECK (retain_until <= created_at + interval '30 days')
);

CREATE INDEX analysis_runs_history
  ON public.analysis_runs(user_id, created_at DESC, id DESC);
CREATE INDEX analysis_runs_report_access ON public.analysis_runs(user_id, report_id);
CREATE INDEX analysis_runs_quota ON public.analysis_runs(user_id, quota_date)
  WHERE quota_state IN ('reserved','settled');
CREATE INDEX analysis_runs_retention ON public.analysis_runs(retain_until);

-- Only the initiating run reserves a daily generation slot; joiners are free.
CREATE UNIQUE INDEX analysis_runs_one_payer
  ON public.analysis_runs(report_id) WHERE quota_state IN ('reserved','settled');

COMMENT ON TABLE public.research_reports IS
  'Durable queue + report cache. Worker claims with FOR UPDATE SKIP LOCKED. Final writes require matching lease_token, unexpired lease and deadline. Validated reports are immutable; only licensed-retention purge may clear their payloads.';
COMMENT ON TABLE public.analysis_runs IS
  'Private history. API derives user_id from verified auth. Serialize admission on users row, enforce <=1 active report/user and <=3 reserved+settled generations/UTC date.';
COMMENT ON COLUMN public.research_reports.token_usage_jsonb IS
  'Durable cost journal. Budget mutation serializes on a PostgreSQL transaction advisory lock; reserve before provider call, settle afterwards, charge uncertain outcomes conservatively. Redis is an acceleration layer, not the only budget authority.';

COMMIT;
