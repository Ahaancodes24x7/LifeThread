# LifeThread prototype

Team Obsidian · TIET Patiala · SBI Life IdeationX 3.0

LifeThread maps what other people rely on you for, then shows how much of it would carry on if you weren't here. The number comes from a deterministic engine, not from AI, and every input can be edited.

## Run it (Windows)

Double-click `start.cmd`, or run the two servers yourself:

```powershell
# terminal 1 — API on http://127.0.0.1:8000
cd prototype\backend
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000

# terminal 2 — app on http://localhost:5173
cd prototype\frontend
npm install
npm run dev
```

Then open:

- http://localhost:5173/demo is the guided walkthrough: ten steps of the live app shown in phone, tablet and laptop frames (or all three together), with Play, Next and Back. No account needed. Demo mode keeps its own copy of the sample, so it never overwrites a visitor's own graph.
- http://localhost:5173/app?demo opens the demo to explore by hand, with the sample persona Ritika, 23. She is illustrative, not a real person.
- http://localhost:5173/app?demo&switch loads Ritika with the job-switch scenario already on.
- http://localhost:5173/bridge?demo and http://localhost:5173/circle?demo show the Protection Bridge and a sample Care Circle without an account.
- http://localhost:5173 starts with an empty graph. Type a story to begin.

To run the tests: `cd prototype\backend && python -m pytest -q`

## Deploying to Vercel

The repo deploys as one Vercel project: the React build is served as static files and the FastAPI backend runs
as one Python function (`api/index.py`) for every `/api/*` route. Config is in `vercel.json`; the function's
packages are in the root `requirements.txt`.

1. Import the repository in Vercel. If the repository root is the `Lifethread` folder, set **Root Directory** to
   `prototype`. Leave the framework preset as "Other"; `vercel.json` sets the build.
2. Add these **Environment Variables** (Project, Settings, Environment Variables):

   | Name | Value | Needed |
   |---|---|---|
   | `LIFETHREAD_DATA_KEY` | base64 of 32 random bytes. Make one with `python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"` | Required. Every instance must share it, or encrypted fields can't be read |
   | `LIFETHREAD_DEV` | `1` | Only for a judges' demo with no email provider: shows each sign-in code on screen. Remove for real users |
   | `RESEND_API_KEY` and `LIFETHREAD_EMAIL_FROM` | a Resend key and a verified sender, e.g. `LifeThread <codes@yourdomain.in>` | Optional: emails real codes. Mobile numbers are not texted (Indian SMS needs a DLT-registered sender) |
   | `ANTHROPIC_API_KEY` | your key | Optional: enables "Read it with AI" |
   | `LIFETHREAD_ORIGIN` | e.g. `https://lifethread.example.in` | Only for a custom domain. Vercel's own URLs are allowed automatically |

3. Deploy. Check `https://<your-app>/api/health` returns `{"ok": true, ...}`.

What changes on Vercel, automatically (see `backend/app/config.py`): the session cookie is `Secure`, the visitor's
IP comes from Vercel's forwarded header (so rate limits are per visitor), and the database is SQLite in `/tmp`.

**Limits to know before demoing:**
- **Accounts are temporary.** `/tmp` is per server instance and is wiped on every redeploy and after the instance
  sleeps. Sign-ups, circles and the consent ledger can disappear, and two people may land on different instances.
  Promise Graphs are unaffected (they live in the browser). For lasting accounts, move to a hosted Postgres; the
  schema is in `deploy/postgres/schema.sql` but the app is not wired to it yet.
- **Voice input is off.** Whisper is too large for a Vercel function, so the mic button is hidden. Typing works.
- **Passkeys** work only on the domain they were created on (the main origin), not on preview URLs.

## The three phases

### Phase 1: working core ✅ done

| Piece | What it does | Where |
|---|---|---|
| Continuity Mirror engine | Present value of growing support and commitments, loans and final expenses. Credit-life cover goes to its own loan first. Remaining cover is used in the order loans → commitments → final expenses → support. Shows a ±1-point return range. Shows the job-switch scenario. Dreams are not counted. Versioned (`1.0.0`) and deterministic. | `backend/app/engine.py` |
| Data model | Typed threads (support, commitment, liability, final, dream) and anchors (group cover, personal cover, savings, credit-life). Inputs are validated with bounds. | `backend/app/models.py` |
| Story extractor (rules-v1) | Reads English and Hinglish: "12 hazaar", "1.2 lakh", "₹6,00,000", "engineering second year" → 3 years left, "papa co-applicant". It never invents an amount; missing values are flagged for the user. Each card keeps the exact words it came from. | `backend/app/extract.py` |
| API | `GET /api/health`, `GET /api/sample`, `POST /api/extract`, `POST /api/mirror` | `backend/app/main.py` |
| Tests | 21 pytest tests covering formula, r = g edge case, credit-life isolation, priority order, job switch, zero gap, empty graph, range, determinism, extraction, API validation | `backend/tests/` |
| App | Story input with Hinglish prompt chips. A confirm-each-card review where you can edit any field. An interactive Promise Graph, where the bright part of each line is the share that is held; tap a node to edit or remove it. The Mirror shows the headline gap, the range, a bar per thread with a "why" explanation, a Today vs. "If I switch jobs" toggle, and editable inflation and return. Data persists in localStorage, and the layout is mobile-responsive. | `frontend/src/` |

The sample checks against the proposal: ₹30.6 lakh in promises, ₹19.1 lakh unheld today (38% held), and ₹29.1 lakh unheld after a job switch (5% held).

### Phase 2: Promise Stories and natural input ✅ done

| Piece | What it does | Where |
|---|---|---|
| Voice input | Mic button (60 s max). The recording is sent to our own server and transcribed in memory by open-source Whisper (`faster-whisper`, "small", CPU), steered to romanised Hinglish so the reader can parse "do lakh". The audio is never written to disk or a database. `POST /api/voice/transcribe` | `backend/app/stt.py`, `frontend/src/lib/recorder.ts` |
| AI story reading (optional) | Off by default; shown only if the server has an Anthropic credential, and opted into per reading. Claude (`claude-opus-5-5`) returns cards in the same `ProposedCard` JSON schema. **Code-side checks decide:** a card is dropped if its quote isn't in the story, and any amount the user didn't write in that quote is cleared and flagged as missing. If the AI is unavailable, refuses or fails, the rules-v1 reader is used and the reason is shown. | `backend/app/ai.py`, `extract.verify_ai_cards` |
| Promise Stories | Four scenes per thread: *Today* (as the person relying on it lives it), an opt-in *continuity check* (plain ledger), *the same day, thread held* (always follows the check; leaving during the check jumps here), and *next steps* (no product, price or insurer). Stateless `POST /api/stories`. | `backend/app/stories.py`, `frontend/src/pages/Stories.tsx` |
| Fact binding | Every number is a `{fN}` placeholder bound to a fact with its source: **your words** (the quote is kept, and the value must really appear in it), **entered** by you, or **engine** (with the version). `check_story` rejects any text with a digit or ₹ outside a placeholder. Tap a number to see its source. | `stories.check_story` |
| AI wording (optional) | Can polish the *Today* and *Replay* wording. Only wording and names are sent, never amounts. Any AI line that adds or drops a fact, or writes a number, is discarded and the template is kept. | `ai.narrate`, `ai.validate_narration` |
| Player | Vertical 9:16, progress bars, tap right or left, arrow keys, Pause (auto-pauses when the tab is hidden). "This feels heavy" pauses the story and shows Tele-MANAS (14416 / 1-800-891-4416), with options to continue without the numbers or close. | `Stories.tsx` |
| Family voice notes | Real recorded voices only, no cloning. The person speaking enters their name and relationship and ticks three consent statements themselves. The note is stored only in this browser (IndexedDB), keyed by account, and plays inside the story. It can be deleted from the story or the privacy centre, is included (as metadata) in export, and is cleared on account deletion. | `frontend/src/lib/voiceNotes.ts` |
| Tests | 26 new tests (74 total): AI off by default, request shape, invented amounts dropped, quotes not in the story dropped, every failure mode falls back to rules, rate limits, audio never stored, CSRF on uploads, size and type limits, every story number bound to a sourced fact, no product words in next steps, stateless stories, AI narration validation. The AI tests use a fake client, so no network is needed. | `backend/tests/test_phase2.py` |

**Turning on the AI paths (optional):** on the server machine run `ant auth login` and set `LIFETHREAD_LLM=1`, or set `ANTHROPIC_API_KEY`. The browser never sees the credential. Without it, everything works with the built-in reader and the fixed templates. `GET /api/capabilities` tells the app what is available.

**Voice model:** the first transcription downloads the Whisper "small" model (about 460 MB) to the Hugging Face cache, then it runs offline. A 7-second clip takes about 6 s on a laptop CPU. Set `LIFETHREAD_STT_MODEL=base` for a faster, less accurate model, or `LIFETHREAD_STT=0` to turn voice off. Sarvam AI or Bhashini could plug in behind `stt.transcribe()`; they are not wired up, because they would send audio to a third party and need their own consent text.

### Phase 3: Care Circle, Protection Bridge and pilot readiness ✅ done (prototype)

| Part | What it does | Where |
|---|---|---|
| Care Circle | Small circles (up to 8) joined by a 7-day invite code. Fixed pacts ("we each map our promises this month"), none about buying. Marking your part done is private unless you tick "let the circle see". Notes are three preset kind messages, one per person per week, and anyone can turn them off without the sender being told. No counts such as "3 of 5 done", and nobody is shown as not done. | `backend/app/circle.py`, `frontend/src/pages/Circle.tsx` |
| Kept apart | Circles use their own database file (`data/circle.db`). Members are stored under an HMAC pseudonym, member ids differ per circle, and the schema has no column for money, cover, policies or purchases. Export includes circles; account deletion leaves every circle. | `circle.py` |
| Protection Bridge | Stateless. From the Mirror result: a cover range, a term long enough for the longest open promise, whether cover survives a job switch, and a co-applicant loan if it isn't held. Four kinds of term cover in plain words, each marked "relates", "may relate", "less related" or "a choice about cost", with the reason from this graph. No premiums, no "best plan", no suitability or eligibility. | `backend/app/bridge.py`, `frontend/src/pages/Bridge.tsx` |
| Product feed | `term_options.json` holds plain descriptions of common kinds of term cover, marked **illustrative**. It is not SBI Life's product list; in a pilot it is replaced by SBI Life's published plans, worded as SBI Life states them. | `backend/app/term_options.json` |
| Share pack | Built in the browser from items the user ticks (none ticked to start). Copy, download or the phone's share sheet. The server never receives it; for signed-in users the ledger records only the kinds of item ("Promises (2)") and the recipient they chose. | `Bridge.tsx` |
| SBI Life link | Opens sbilife.co.in in a new tab with only `utm_source=lifethread&utm_medium=protection_bridge`. Nothing about the person is sent. | `bridge.py` |
| Consent ledger | Append-only, per account: Terms, Privacy Notice, marketing given or withdrawn, each AI request, Share packs, anonymous counts. Each row is hash-chained to the previous one and the Privacy page shows whether the chain is intact. Designed around the DPDP Act 2023 and Rules 2025; needs legal review before a pilot. | `backend/app/ledger.py`, Privacy page |
| Pilot metrics | Off by default; turned on per browser in Privacy. Stores only day, step name and a count: no account, device id or IP. Counts from 1 to 4 show as "fewer than 5". The 30-day regret measure (free-look cancellations among Bridge visitors) is defined, but needs an aggregate from SBI Life, so the prototype can't compute it. | `backend/app/metrics.py`, `GET /api/metrics/summary` |
| PWA | Manifest, icons and a service worker that caches only the app's own files, never `/api/*`. Registered in production builds only (`npm run build` then `npm run preview`). | `frontend/public/` |
| Accessibility | Skip link, a visible focus ring everywhere, reduced-motion support, `lang` switches with the language, labelled form fields, live regions for results. | `styles.css`, `Nav.tsx` |
| Hindi | Language switch in the nav. Covers navigation, landing, footer, and the Bridge and Circle headings. Other screens stay English for now, and a native speaker should review the Hindi before a pilot. | `frontend/src/lib/i18n.tsx` |
| Postgres + RLS | `deploy/postgres/schema.sql`: every account table forced under row-level security keyed to a per-transaction `app.user_id`, a separate sign-in role, an append-only ledger, and Care Circle in its own schema and roles. **Not wired up yet**: the prototype still runs on SQLite. The file parses with Postgres's own parser but hasn't been run against a database. | `deploy/postgres/schema.sql` |
| Tests | 20 new tests (94 total): circle tables absent from the accounts DB, no account ids in the circle DB, no money columns, no buying pacts, private-by-default marks, no aggregates, preset weekly notes and a silent opt-out, per-circle ids, ownership handover, export and deletion, CSRF; Bridge numbers and wording, job-switch and loan cases, link carries no personal data; ledger chain and tamper detection, AI and Share pack records; metrics store nothing but counts. | `backend/tests/test_phase3.py` |

**Not done, and why:**
- **Demo deployment:** publishing a public URL is your call. The production build (`npm run build`) plus the API, behind HTTPS with `LIFETHREAD_COOKIE_SECURE=1` and a real `LIFETHREAD_ORIGIN`, is all that's needed.
- **Switching to Postgres:** needs a database to test against.
- **A real SBI Life feed or lead API:** needs SBI Life.

## Guardrails built into Phase 1

- No AI produces any number. The Mirror's figures come only from `engine.py`.
- Nothing enters the graph until the user confirms it, and the extractor never fills in a value the user didn't say.
- No product, price or call to buy appears anywhere in the app.
- Covers life insurance only, and says so on screen.
- Data stays in the browser. The API stores nothing.

## Accounts, privacy and security (added after Phase 1)

The pages are Landing (`/`), Log in / Sign up (`/auth`), Prototype (`/app`), Privacy & security (`/privacy`), the Privacy Notice (`/legal/privacy`) and the Terms (`/legal/terms`). The theme follows the plum, magenta and gold inspiration designs. It uses system fonts only, with no third-party fonts or scripts.

| Requirement | What's built | Where |
|---|---|---|
| Passwordless login | Email or Indian mobile one-time codes. Passkeys use WebAuthn discoverable credentials with user verification required. An optional Argon2id password can be set only after a recent re-confirmation. | `backend/app/auth.py` |
| Minimal registration | Name plus one verified contact. The users table has no other personal columns, and the API ignores any extra fields sent at sign-up. | `auth.py` `/signup` |
| Explicit consent | Terms, Privacy Notice and marketing are three separate, unticked checkboxes. The first two are required; marketing is optional, can be withdrawn any time, and every change is logged with its version and time. | `auth.py`, `privacy.py`, `Auth.tsx` |
| Account protection | Codes expire after 5 minutes and burn after 5 wrong tries. There is a 30-second resend cooldown and rate limits per contact and per IP. Login alerts go to every contact. Sessions use opaque tokens stored only as hashes, in HttpOnly, SameSite=Strict cookies. Sessions end after 30 minutes idle or 12 hours, or 30 days with "keep me signed in". There is CSRF protection (a custom header plus an Origin check) and re-confirmation for sensitive actions. Recovery by code signs out every other session. You can sign out other sessions. | `auth.py`, `main.py` |
| Privacy controls | View everything held. Export it as JSON, together with this device's graph. Correct your name and add or remove contacts. Revoke sessions. Delete the account immediately; only a receipt with no personal data remains. | `privacy.py`, `Privacy.tsx` |
| No misleading assurances | The UI says "Contact details encrypted at rest", which a test verifies (`test_contact_and_name_encrypted_at_rest`). "Connection encrypted (HTTPS)" appears only when the page is actually served over HTTPS; otherwise a warning is shown. End-to-end encryption is never claimed, and the Privacy Notice explains why. | `security.py`, `Auth.tsx`, `Legal.tsx` |

Tests: `python -m pytest -q` runs 48 tests: 21 for the engine and extractor, and 27 for auth and privacy.

**Dev mode** (`LIFETHREAD_DEV=1`, set by `start.cmd`) prints one-time codes in the API window and shows them in a striped banner. It exists for demos only.

**Not yet production-ready (honest limits):**
- No real SMS or email delivery yet. Plug a DLT-registered SMS gateway and an email provider into `delivery.py`.
- The encryption key is a local file in `backend/data/`. Production needs a KMS or secret store, plus key rotation.
- Local HTTP is not encrypted in transit. Deploy behind HTTPS with `LIFETHREAD_COOKIE_SECURE=1` and `LIFETHREAD_ORIGIN=https://…`.
- Behind a proxy, every user looks like the same IP. Configure trusted forwarded headers before relying on per-IP limits.
- Browser storage of the Promise Graph is not encrypted. The Privacy Notice says so.
- Google, Microsoft and Apple sign-in from the inspiration design are left out, as they need OAuth app registrations.
- Passkeys work on `http://localhost:5173`, not on `127.0.0.1`.
