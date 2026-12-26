-- LifeThread pilot schema for PostgreSQL 15+, with row-level security.
--
-- STATUS: written for the pilot, not yet wired up. The prototype runs on SQLite (backend/app/db.py and
-- backend/app/circle.py). To switch, the data layer needs a Postgres driver and the session setting below
-- on every request. Test this file against a real database before relying on it.
--
-- How the isolation works:
--   * The API connects as role lifethread_app, which is NOT the table owner and cannot bypass RLS.
--   * At the start of every request transaction the API runs
--         SELECT set_config('app.user_id', '<account uuid>', true);   -- for a signed-in request
--     ('true' = local to this transaction, so it can't leak to the next request on a pooled connection.)
--   * Every policy compares rows to that setting. A request that forgets to set it sees no rows at all.
--   * Field-level encryption stays in the application (AES-GCM, as today): name_enc, value_enc and
--     contact_enc hold ciphertext, so a database dump alone reveals no names or contacts.
--   * Care Circle tables live in a separate schema owned by a separate role, and reference members only
--     by pseudonym (HMAC of the account id). No foreign key or column links them to accounts.

BEGIN;

CREATE ROLE lifethread_owner NOLOGIN;
CREATE ROLE lifethread_app LOGIN;      -- set a password or use IAM auth outside this file
CREATE ROLE lifethread_auth LOGIN;     -- sign-in flows only: codes, tickets, sessions before a user is known
CREATE ROLE circle_owner NOLOGIN;
CREATE ROLE circle_app LOGIN;

CREATE SCHEMA accounts AUTHORIZATION lifethread_owner;
CREATE SCHEMA circle AUTHORIZATION circle_owner;
REVOKE ALL ON SCHEMA accounts FROM PUBLIC;
REVOKE ALL ON SCHEMA circle FROM PUBLIC;
GRANT USAGE ON SCHEMA accounts TO lifethread_app, lifethread_auth;
GRANT USAGE ON SCHEMA circle TO circle_app;
-- the accounts roles get nothing in the circle schema, and the circle role nothing in accounts
SET ROLE lifethread_owner;

CREATE FUNCTION accounts.current_user_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;

CREATE TABLE accounts.users (
  id uuid PRIMARY KEY,
  name_enc text NOT NULL,
  password_hash text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE accounts.contacts (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('email', 'phone')),
  value_enc text NOT NULL,
  value_idx text NOT NULL UNIQUE,          -- HMAC blind index, for sign-in lookup
  verified_at timestamptz NOT NULL,
  is_primary boolean NOT NULL DEFAULT false
);

CREATE TABLE accounts.consents (
  id bigserial PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  purpose text NOT NULL CHECK (purpose IN ('terms', 'privacy_notice', 'marketing')),
  version text NOT NULL,
  granted boolean NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE accounts.consent_ledger (
  seq bigserial PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  action text NOT NULL CHECK (action IN ('given', 'withdrawn', 'recorded')),
  purpose text NOT NULL,
  data jsonb NOT NULL,
  recipient text NOT NULL,
  notice_version text NOT NULL,
  at timestamptz NOT NULL DEFAULT now(),
  prev_hash text NOT NULL,
  row_hash text NOT NULL
);
CREATE INDEX ON accounts.consent_ledger (user_id, seq);

CREATE TABLE accounts.sessions (
  hash text PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL,
  last_seen timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  auth_at timestamptz NOT NULL,
  method text NOT NULL,
  device text NOT NULL,
  ip_prefix text NOT NULL,
  remember boolean NOT NULL DEFAULT false
);

CREATE TABLE accounts.login_events (
  id bigserial PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  at timestamptz NOT NULL DEFAULT now(),
  method text NOT NULL,
  device text NOT NULL,
  ip_prefix text NOT NULL
);

CREATE TABLE accounts.passkeys (
  id text PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES accounts.users(id) ON DELETE CASCADE,
  public_key bytea NOT NULL,
  sign_count bigint NOT NULL,
  label text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_used timestamptz
);

-- not tied to a user yet: used only by the sign-in role
CREATE TABLE accounts.otps (
  id bigserial PRIMARY KEY,
  contact_idx text NOT NULL,
  purpose text NOT NULL,
  code_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  attempts int NOT NULL DEFAULT 0,
  used boolean NOT NULL DEFAULT false
);
CREATE TABLE accounts.tickets (
  hash text PRIMARY KEY,
  contact_kind text NOT NULL,
  contact_enc text NOT NULL,
  contact_idx text NOT NULL,
  purpose text NOT NULL,
  expires_at timestamptz NOT NULL
);
CREATE TABLE accounts.rate_events (key text NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON accounts.rate_events (key, at);
CREATE TABLE accounts.deletion_receipts (id text PRIMARY KEY, deleted_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE accounts.metric_counts (day date NOT NULL, event text NOT NULL, n int NOT NULL, PRIMARY KEY (day, event));

-- ── row-level security: a signed-in request sees and changes only its own rows ──
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['contacts', 'consents', 'consent_ledger', 'sessions', 'login_events', 'passkeys'] LOOP
    EXECUTE format('ALTER TABLE accounts.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE accounts.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY own_rows ON accounts.%I FOR ALL TO lifethread_app
                      USING (user_id = accounts.current_user_id())
                      WITH CHECK (user_id = accounts.current_user_id())', t);
  END LOOP;
END $$;

ALTER TABLE accounts.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE accounts.users FORCE ROW LEVEL SECURITY;
CREATE POLICY own_row ON accounts.users FOR ALL TO lifethread_app
  USING (id = accounts.current_user_id()) WITH CHECK (id = accounts.current_user_id());

-- the consent ledger is append-only: no updates or deletes by the app (deleting the account cascades)
CREATE POLICY no_update ON accounts.consent_ledger AS RESTRICTIVE FOR UPDATE TO lifethread_app USING (false);

-- the sign-in role creates accounts and sessions, and looks up contacts by blind index only
GRANT SELECT, INSERT, UPDATE, DELETE ON accounts.otps, accounts.tickets, accounts.rate_events TO lifethread_auth;
GRANT INSERT ON accounts.users, accounts.consents, accounts.consent_ledger, accounts.login_events TO lifethread_auth;
GRANT INSERT, SELECT ON accounts.sessions TO lifethread_auth;
GRANT SELECT (id, user_id, value_idx) ON accounts.contacts TO lifethread_auth;
GRANT INSERT ON accounts.contacts TO lifethread_auth;
GRANT SELECT (id, public_key, sign_count, user_id) ON accounts.passkeys TO lifethread_auth;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA accounts TO lifethread_auth, lifethread_app;
-- policies for the sign-in role: it may write rows for the account it is creating or signing in,
-- which it names with the same app.user_id setting once known
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['consents', 'consent_ledger', 'sessions', 'login_events'] LOOP
    EXECUTE format('CREATE POLICY auth_insert ON accounts.%I FOR INSERT TO lifethread_auth
                      WITH CHECK (user_id = accounts.current_user_id())', t);
  END LOOP;
END $$;
CREATE POLICY auth_insert ON accounts.users FOR INSERT TO lifethread_auth WITH CHECK (id = accounts.current_user_id());
CREATE POLICY auth_lookup ON accounts.contacts FOR SELECT TO lifethread_auth USING (true);
CREATE POLICY auth_insert ON accounts.contacts FOR INSERT TO lifethread_auth WITH CHECK (user_id = accounts.current_user_id());
CREATE POLICY auth_lookup ON accounts.passkeys FOR SELECT TO lifethread_auth USING (true);
CREATE POLICY auth_session ON accounts.sessions FOR SELECT TO lifethread_auth USING (true);

GRANT SELECT, INSERT, UPDATE, DELETE ON accounts.users, accounts.contacts, accounts.consents, accounts.sessions,
  accounts.login_events, accounts.passkeys TO lifethread_app;
GRANT SELECT, INSERT ON accounts.consent_ledger TO lifethread_app;
GRANT INSERT ON accounts.deletion_receipts TO lifethread_app;
GRANT SELECT, INSERT, UPDATE ON accounts.metric_counts TO lifethread_app;   -- counts only, no user column

RESET ROLE;

-- ── Care Circle: separate schema, separate roles, pseudonymous members ──
SET ROLE circle_owner;

CREATE FUNCTION circle.current_member() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.member_ref', true), '') $$;   -- HMAC pseudonym, never the account id

CREATE TABLE circle.circles (
  id uuid PRIMARY KEY,
  name text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  invite_hash text UNIQUE,
  invite_expires timestamptz
);
CREATE TABLE circle.members (
  circle_id uuid NOT NULL REFERENCES circle.circles(id) ON DELETE CASCADE,
  member_ref text NOT NULL,
  display_name text NOT NULL,
  role text NOT NULL CHECK (role IN ('owner', 'member')),
  joined_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (circle_id, member_ref)
);
CREATE TABLE circle.pacts (
  id uuid PRIMARY KEY,
  circle_id uuid NOT NULL REFERENCES circle.circles(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('map_promises', 'check_work_cover', 'family_talk', 'revisit_after_change')),
  created_by text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  ends_at timestamptz NOT NULL
);
CREATE TABLE circle.pact_marks (
  pact_id uuid NOT NULL REFERENCES circle.pacts(id) ON DELETE CASCADE,
  member_ref text NOT NULL,
  shared boolean NOT NULL DEFAULT false,
  at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (pact_id, member_ref)
);
CREATE TABLE circle.nudges (
  id uuid PRIMARY KEY,
  circle_id uuid NOT NULL REFERENCES circle.circles(id) ON DELETE CASCADE,
  from_ref text NOT NULL,
  to_ref text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('hello', 'did_mine', 'ask_me')),
  at timestamptz NOT NULL DEFAULT now(),
  seen boolean NOT NULL DEFAULT false
);
CREATE TABLE circle.prefs (member_ref text PRIMARY KEY, nudges_off boolean NOT NULL DEFAULT false);

CREATE FUNCTION circle.my_circles() RETURNS SETOF uuid LANGUAGE sql STABLE SECURITY DEFINER SET search_path = circle AS
$$ SELECT circle_id FROM circle.members WHERE member_ref = circle.current_member() $$;

ALTER TABLE circle.circles ENABLE ROW LEVEL SECURITY;
ALTER TABLE circle.members ENABLE ROW LEVEL SECURITY;
ALTER TABLE circle.pacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE circle.pact_marks ENABLE ROW LEVEL SECURITY;
ALTER TABLE circle.nudges ENABLE ROW LEVEL SECURITY;
ALTER TABLE circle.prefs ENABLE ROW LEVEL SECURITY;

-- members see only circles they belong to (joining by invite goes through a SECURITY DEFINER function, not shown)
CREATE POLICY mine ON circle.circles FOR ALL TO circle_app USING (id IN (SELECT circle.my_circles()));
CREATE POLICY mine ON circle.members FOR SELECT TO circle_app USING (circle_id IN (SELECT circle.my_circles()));
CREATE POLICY self_write ON circle.members FOR ALL TO circle_app USING (member_ref = circle.current_member())
  WITH CHECK (member_ref = circle.current_member());
CREATE POLICY mine ON circle.pacts FOR ALL TO circle_app USING (circle_id IN (SELECT circle.my_circles()));
-- a mark is visible to others only when its owner chose to share it
CREATE POLICY visible ON circle.pact_marks FOR SELECT TO circle_app
  USING (member_ref = circle.current_member() OR (shared AND pact_id IN
         (SELECT id FROM circle.pacts WHERE circle_id IN (SELECT circle.my_circles()))));
CREATE POLICY own ON circle.pact_marks FOR ALL TO circle_app USING (member_ref = circle.current_member())
  WITH CHECK (member_ref = circle.current_member());
-- a note is readable only by the person it was sent to
CREATE POLICY inbox ON circle.nudges FOR SELECT TO circle_app USING (to_ref = circle.current_member());
CREATE POLICY send ON circle.nudges FOR INSERT TO circle_app
  WITH CHECK (from_ref = circle.current_member() AND circle_id IN (SELECT circle.my_circles()));
CREATE POLICY own ON circle.prefs FOR ALL TO circle_app USING (member_ref = circle.current_member())
  WITH CHECK (member_ref = circle.current_member());

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA circle TO circle_app;
GRANT EXECUTE ON FUNCTION circle.my_circles(), circle.current_member() TO circle_app;

RESET ROLE;
COMMIT;
