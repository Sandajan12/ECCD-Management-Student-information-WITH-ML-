# AMES System: Current Codebase Context

Reviewed: **2026-11-07**, against code commit **a836697**. Read
[AGENTS.md](AGENTS.md) before planning or changes. Active source, schemas,
migrations, manifests and tests establish contracts; identify and resolve
documentation/code conflicts using the relevant implementation.

Authentication and custom-domain guidance updated **2026-11-13** for the
HttpOnly cookie release and remembered-device removal; see section 6 and explicit migrations 019/020.

## 1. Purpose and account handoff

### Parent home-observation review (local source, 2026-11-16)

New parent web/native submissions use explicit migration 021's
`parent_home_observations`; existing evaluation history is unchanged. Parents may
manually submit any answered subset of KAYA/DI-KAYA. Pending submissions are
parent-locked; declined submissions reopen for manual reassessment/resubmission
while global and section-period editing are open. Both remain excluded from
assessments, scores, dates, completion, ML and exports. The teacher's Pending
Home-Based Assessments dialog saves selected
Accept/Decline decisions; undecided observations remain pending. Pending questions
block ordinary teacher assessment saves/imports. Review follows the current active
section adviser, including transfers, independently of closed parent windows.

Acceptance atomically creates a parent-attributed evaluation with original author
and submission time, without an official teacher testing date. A linked accepted
review confirms carry-forward only while its answer matches the current record.
Accepted PRE/MID KAYA locks later virtual `draft-not save` answers; later periods
still need explicit submission/review. Historical unconfirmed parent KAYA keeps
the teacher exemption. Corrections remove only virtual inheritance, preserving
saved and pending later responses. Regular testing dates and section-wide teacher
prerequisites retain their existing rules.

Separate `home_observations` / `photo_eligible` question metadata never puts pending
answers in saved-answer fields. Another parent's submission has a neutral lock,
without its answer, author or time; independent marks/score gates remain intact.
Eight permissions, synced-family eligibility, section windows, RAM tokens,
encrypted refresh cookies and owner/revision-safe drafts remain mandatory.

Parent website Overview uses a default-collapsed **Assess Home-Based Questions**
card at the bottom, with no duplicate Home Checklist status/action card. Only its
header toggles the outer card. Its fixed Submit Observations bar appears only
while expanded with remaining questions and sits above mobile/tablet navigation.
Each domain has its own accordion and remaining-question count. In PRE/MID/POST,
pending/accepted observations and saved teacher assessments leave the editable
list; declined questions reappear unless a saved assessment still locks them.
Empty domains disappear; no remaining questions shows "All home observations
submitted" without a submit action. Resubmission replaces only the declined
review with a fresh pending ID (rejecting stale teacher decisions), permits new
optional photos, and retains old photo cleanup tombstones. Virtual carried-forward
KAYA stays visible until explicit confirmed submission. Collapsing/reloading never
clears answer/photo drafts; partial submissions remain manual. Both clients block
the entire batch before confirmation and recheck before submission when an editable
question has a photo without KAYA/DI-KAYA. The warning lists domain/number/text;
**Go to question** expands and highlights its controls (web also focuses them).
Parents must mark the question or remove its photo, then manually submit again.
Validation preserves drafts and makes no upload/pending-request writes; ignore
other scopes and saved/pending/restricted rows. Inherited KAYA counts as a mark.
Optional local photo
previews use revocable Blob URLs, preserving the existing private review flow.

Photo uploads no longer consume the five-per-ten-minute export/backup budget.
Authenticated home actions use independent per-account budgets: `home-photo`
(60/minute) and `home-submit` (30/minute), plus the existing general HTTP IP budget.
429s carry Retry-After and action-specific messages; web error handling reserves
export/backup wording for those routes and retains all drafts on throttling.

Optional JPEG/PNG/WebP photos appear only on eligible unsubmitted rows without
an earlier carry source. Validate actual MIME, 5 MiB encoded size, 8192 pixels per
side and 20 megapixels; sanitize to a fresh metadata-free JPEG, downscaled within
2048 pixels. No thumbnails/variants are generated. Server-only settings are
`SUPABASE_STORAGE_URL` (HTTPS project origin), `SUPABASE_STORAGE_SERVICE_KEY` and
`HOME_OBSERVATION_PHOTO_BUCKET` (default `home-observation-proofs`). The bucket
must already exist privately without client policies; the adapter rejects public
buckets. In `ENVIRONMENT=development` only, absent/blank URL and service key
automatically use private gitignored `backend/.local_home_photos/`; partial
configuration and configured-provider failures never fall back. Production never
uses local storage. Internal `local/` object keys keep development reads/deletion
routed correctly after remote configuration changes; existing remote keys remain
remote. There is no static/public photo mount; Vite explicitly denies this
directory through its workspace `/@fs/` file access. Existing authenticated no-store
delivery, review deletion/retries and 24-hour unattached expiry apply to both
backends. Tests use isolated memory/temporary filesystem storage and mocked HTTP.
Web/native upload errors expose server detail while retaining drafts for manual
retry; failed uploads never submit answers or report a confirmed submission.

`home_observation_photos` stores opaque keys/lifecycle metadata, never image bytes.
Only the author/current authorized reviewer can read pending evidence through
authenticated no-store FastAPI endpoints. Saved Accept/Decline commits revoke
reads and queue physical deletion; deletion failures do not undo accepted answers.
Run `uv run --no-project --python .venv312 python -m backend.scripts.cleanup_home_photos`
hourly to retry and expire abandoned unattached uploads after 24 hours; submitted
pending evidence has no automatic expiry. Student/question removal preserves
cleanup intents. Encrypted school backups include metadata with no object keys or
bytes; restore preserves deletion tombstones, revokes old image access and queues
remaining objects for deletion. Missing restored evidence is unavailable without
losing its answer. Provider backup retention/downloaded device copies cannot be
instantly erased by application deletion.

Native uses pinned `react-native-image-picker` 8.3.0, single-image system library
selection without broad media permissions; AsyncStorage stores local URI metadata
only, never base64. Files/answers/review decisions are manual-submit only. Each
upload/submission/review checks its current RAM owner, preserving original-owner
drafts after an account switch. Old
parent payloads remain accepted but now become pending; older APKs need an update
for accurate review wording/photo controls. No APK or deployment is established
by source/unit/browser checks. Local migration verification is recorded in history.

AMES manages early childhood student records, deterministic DepEd ECCD
assessments, teacher/parent access, exports and educational research predictions.
The Node.js-to-Python and JavaScript-to-TypeScript migration is complete. Work
in `backend/` and `frontend/`; removed legacy folders are never prerequisites.

This refresh checked the disputed behavior against source, migration modules,
tracked browser configurations/assets and the active model checksum. It is a
documentation update, not a new application test run. It establishes neither
the configured database's migration ledger nor hosted deployment health.

Dated delivery notes, local observations, test outcomes and hybrid/V2 experiments
are preserved in `AI_CONTEXT_HISTORY.md` (local only). The archive
includes the complete prior context snapshot to preserve the notes' context.
Its old "current", "fresh" and "pending" labels do not override this guide. Audit
and plan files elsewhere also retain their original dates/scope. Do not turn an
old test failure into a current blocker without checking it. No pending code
repair or deployment is established by this documentation pass.

Documentation tracking policy (2026-11-17): only root `AI_CONTEXT.md` and
`AGENTS.md` remain tracked Markdown. Historical notes, plans, audits, deployment
guides and directory READMEs below are optional ignored local copies; fresh clones
do not include them. Use this guide, `AGENTS.md`, and active source/tests as the
shared authority. Do not force-add local Markdown or require it to perform work.

For a new account/session, open this repository and start with:

> Read AGENTS.md and AI_CONTEXT.md first. Inspect Git status and the active code
> relevant to my request. Summarize applicable business rules and any
> documentation/code conflicts before proposing changes. Verify paths and
> commands, preserve existing work, and state what you cannot establish.

A clone supplies committed files. Preserve uncommitted work separately. Ignored
environment files, database contents, encryption keys, private datasets, local
skills and connected-service credentials are separate resources. Never put
secret values in Markdown or prompts. Keep stable LRN encryption/HMAC and backup
keys with protected backups; do not regenerate them during routine setup.

| Detailed guide | Use |
| --- | --- |
| `DEPLOYMENT.md` (local only) | Approved hosting and production configuration |
| `backend/migrations/README.md` (local only) | Schema upgrades and safeguards |
| `backend/scripts/README.md` (local only) | Explicit fresh database provisioning |
| `frontend/README.md` (local only) | Frontend setup and targeted checks |
| `backend/ml/README.md` (local only) | Current RF architecture, evaluation and limits |
| `TEACHER_ECCD_OFFLINE_SCOPE_PLAN.md` (local only) | Teacher-only replay boundary |

## 2. Stack and operation

The isolated Android parent client is now React Native + TypeScript under
`mobile/parent-native-android`; it does not reuse or modify the web frontend or
the older `mobile/parent-android` TWA. Phases 1–2 cover authentication/OTP, eligible
child selection, permission-aware ECCD results/Overview, manual ML insights,
LRN linking, changed-field household profiles, home observations and messaging.
Its native OkHttp bridge persists only the refresh cookie in Keystore-backed
encrypted preferences; access JWT/user state remains in RAM. AsyncStorage holds
child selection, logout pending and account-scoped link/profile/composer/home
drafts using the audited keys/envelopes. Parent drafts never auto-submit or replay;
confirmed saves clean only matching revisions/answers. Home edits require global,
section-period and per-question gates. Messaging payloads use contacts.myId as
parent profile ID, not the account ID; socket auth uses only the RAM access JWT
and reconnects on renewal. Build/signing instructions, API configuration and
validation boundaries are in that directory's README.
Its native UI follows the responsive parent website: bundled Poppins/vector icons,
dynamic system branding (`system_name`), dark header, five bottom tabs, child/link dialogs,
permission-aware status/results cards, structured household forms, sticky manual
saves and keyboard-safe chat. UI_PARITY.md records source references and phone
acceptance limits; native storage/auth/permission services retain their contracts.
Native Overview owns collapsed home-based editing, retains the ML Insights card
and View ECCD Checklist button, and has no Assessment Progress card. Native ECCD
is read-only; official period cards show assessment date, decimal age, standard
score, sum of scaled scores and interpretation without inline domain scores.
The bottom domain matrix remains; the Teacher Access card is omitted. Messaging
stays in its own tab. Child Information derives Adviser
from the current detail's teacher first/last name, with a nonblank fallback.
Data screens use pull-to-refresh without refresh buttons, preserving drafts and
live updates; ML refresh reloads readiness only. Registration offers Father/Mother/
Guardian, and LRN linking omits relationship so the server inherits the account's.
Both parent ECCD views have one read-only list per domain, without answer filters:
DI-KAYA first, then KAYA, then unmarked/restricted questions, retaining original
numbers. Only permitted saved marks affect ordering. Overview highlights retain latest-period server aggregates
across home/school questions and teacher release gates. Assess Home-Based Questions
hides confirmed rows/domains with account/child/period RAM confirmations cleared
on logout; fresh declines reopen them, while resubmitted rows stay hidden even
when refresh fails. Drafts remain revision-safe/manual-only. Only its header collapses the
expanded form. Native permission locks say Locked by teacher; unread remains on
bottom Messages, with compact titles and one home instruction.
Native login is compact, with an inline blue registration link and the website's
Terms acknowledgment/full privacy dialog. Checkbox and Terms link are separate;
Close never accepts, and login/OTP require agreement before sending
`terms_accepted: true`. Only the notice's browser/device wording differs.
Authentication, schema, scoring and ML artifacts retain their contracts. Home
carry-forward uses the per-question rules in section 7 on both parent clients.

| Layer | Implementation / authority |
| --- | --- |
| Backend | FastAPI, Pydantic V2, SQLAlchemy 2 ORM, synchronous PostgreSQL sessions through psycopg2; exact pins in `backend/requirements.txt` |
| Python | Project requests Python 3.12 in `.python-version`; package management uses Astral uv |
| Server | Uvicorn; `backend.main:app` is the Socket.IO ASGI wrapper; `backend.main:api` is FastAPI |
| Security | JWT through python-jose, direct bcrypt hashing, account-bound OTP challenges and rotating refresh-cookie sessions |
| Encryption | AES-256-GCM for LRNs, HMAC-SHA256 for exact LRN lookup, Fernet for encrypted JSON backups |
| Frontend | React 19, TypeScript 6, React Router 7, Vite 8, Axios, Recharts, Socket.IO client |
| Styling | **MUI 9 and Emotion are active**, alongside Tailwind CSS 4, scoped CSS, native components, and Poppins fonts |
| UI architecture | Teacher/parent layouts use MUI ThemeProvider/CssBaseline and `components/teacher/theme.ts`; Chairman/auth/shared UI also use native/Tailwind components |
| JS tooling | pnpm **12.11.2** pinned in root `package.json`; ESLint, Prettier, Playwright |
| Workspace | Root `pnpm-workspace.yaml` includes frontend and retains separate lockfiles; frontend has matching pnpm 12 YAML overrides and its own package-manager pin for isolated installs; automatic dependency verification before scripts is disabled |
| Spreadsheets | openpyxl handles active workbook import/export; pandas is installed |
| ML | V1 sigmoid-calibrated standalone Random Forest, joblib artifact, 18 PRE/demographic inputs (five household fields excluded), five supported POST outcomes; shared teacher/parent inference |
| Migrations | Python migrations 001–024; startup checks required schema without applying migrations. All upgrades, including 016/021/022/023/024, are explicit. 018 retires three branding columns after the matching app is deployed; 023 adds isolated durable model-registry state; 024 adds private training jobs. No active Alembic setup, pyproject.toml, or uv.lock |

Exact dependency versions belong to manifests/lockfiles. Do not assume another
environment named `.venv` uses Python 3.12. Root and frontend workspace YAML
carry pnpm overrides; keep them aligned. Inspect existing environments before
creating/syncing them; `uv pip sync` can remove extras, and
`uv run --no-project` does not automatically install requirements. New
dependencies require explicit approval.

The approved deployment stack is **Vercel + Render + Brevo HTTPS API + Supabase**.
Target only Render **Apolinario Mabini School System** (`backend.main:app`),
Vercel **eccd-management-student-information-with-ml** (ameskinder.com and
www.ameskinder.com), and Supabase **AMES_SYSTEM_ML**. Do not operate on
**AMES-SYSTEM-1** or **ames-system**.
See `DEPLOYMENT.md` (local only), `render.yaml` and `frontend/vercel.json`.
Vercel builds from `frontend`; public API/socket URLs point at the Render HTTPS
origin without `/api`. Backend CORS uses exact origins. Private credentials
belong only in backend/provider settings.

From the repository root, with PostgreSQL and required schema ready, use
separate terminals:

```powershell
uv run --no-project --python .venv312 python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 --env-file backend/.env
pnpm.cmd run frontend
```

The UI defaults to http://localhost:5173; the API uses port 8000. On Windows,
`pnpm.cmd` avoids a blocked PowerShell launcher. Root `pnpm.cmd run dev`
dispatches both scripts; its backend script explicitly selects `.venv312`
through `uv run --no-project --python .venv312 python -m uvicorn`. Install
backend requirements into that same environment. The separate `.venv` may use
another Python version and does not share `.venv312`'s packages.

`backend/config/settings.py` loads `backend/.env`; process variables override
it. Preserve existing configuration and copy templates only when files are absent.

| Setting | Contract |
| --- | --- |
| `DATABASE_URL` / `SUPABASE_DB_URL` | Required PostgreSQL URL; DATABASE_URL takes precedence; engine and SessionLocal are in `config/database.py` |
| `JWT_SECRET` / `SECRET_KEY`, `ALGORITHM` | JWT_SECRET alias has precedence; production requires a strong secret of at least 32 characters; algorithm defaults HS256 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Default/template/Render blueprint 30 minutes; deployed environment overrides must be checked |
| `REFRESH_TOKEN_EXPIRE_MINUTES` | Default/template/Render blueprint 1440 minutes (24 hours); positive and greater than the access lifetime |
| `ENABLE_OTP` | Defaults **true**; production requires true and configured email transport; local development can bypass OTP |
| `ENV` / `ENVIRONMENT` | ENV alias has precedence; defaults production; enables production deployment validation, shared rate limits, HSTS and secure cookies |
| `FRONTEND_URL`, `ALLOWED_ORIGINS`, `CORS_ORIGINS` | Combined comma-separated exact HTTP(S) origins plus localhost defaults for HTTP and Socket.IO; remote production origins require HTTPS |
| `DATABASE_SSL_ROOT_CERT` | Optional explicit trusted CA path; production uses bundled `backend/certs/prod-ca-2021.crt` when the effective setting is absent/empty or `system`. A setting path takes precedence over a URL `sslrootcert` path; explicit URL paths remain supported. Production still requires `sslmode=verify-full`; development is unchanged |
| `BACKUP_ENCRYPTION_KEY` | Stable Fernet key, normally 44 URL-safe base64 characters; invalid keys are rejected |
| `BACKUP_IV` | Required by Settings, unused by the current Fernet implementation |
| `LRN_ENCRYPTION_KEY` | 64 hexadecimal characters; required for LRN protection operations |
| `LRN_HMAC_SECRET` | At least 32 characters; required for exact LRN lookup |
| `MAIL_*` | SMTP account/password/sender/server/port and STARTTLS/SSL settings |
| `EMAIL_TRANSPORT`, `BREVO_API_KEY` | smtp (local-compatible default) or brevo_api (HTTPS 443); production requires credentials and a real MAIL_FROM; Render blueprint selects brevo_api |
| `VITE_API_URL` | Public backend origin without /api; fallback https://api.ameskinder.com |
| `VITE_SOCKET_URL` | Optional chat-origin override; otherwise chat uses API origin |
| `VITE_PARENT_APP_DOWNLOAD_URL` | Optional parent APK link on Login/Registration; blank/unset uses `/downloads/ames-parent.apk` |

Never print or regenerate existing secrets. Preserve LRN encryption/HMAC keys
and the Fernet backup key. Local OTP bypass is a development option, not a
production default or proof of email delivery.
Settings validation hides input values in exception text to keep startup
tracebacks from echoing database credentials or other configured secrets.

Startup checks required schema without applying migrations, including 016/021/022;
017 is checked but explicitly applied (section 4). It seeds the tracked
7-domain/109-question fixture only if both reference tables are empty, and warms
cached ML artifacts. It never calls `create_all` or provisions accounts.
Unavailable/incompatible ML artifacts leave ordinary school workflows available;
prediction requests return sanitized HTTP 503.
`/healthz` and `/api/health` report liveness; `/ready` checks database availability.
None establishes complete deployment acceptance.

## 3. Code ownership and frontend navigation

| Location | Responsibility |
| --- | --- |
| `backend/config/` | Settings, database engine/session dependency |
| `backend/models/` | ORM entities, constraints, protected identity compatibility |
| `backend/schemas/` | Pydantic requests/responses, operation results, strict backup document |
| `backend/routes/` | HTTP handlers and aliases |
| `backend/utils/access.py`, `deps.py` | Ownership, active adviser inheritance, role/question gates |
| `backend/utils/authentication.py`, `account_changes.py`, `security.py`, `email.py` | Sessions, OTP/device lifecycle, credentials, hashing, mail |
| `backend/utils/students.py`, `teachers.py`, `lrn.py` | Masked profiles, guardians, provisioning/assignments, LRN primitives |
| `backend/utils/assessments.py`, `eccd_scorer.py` | Assessment saves, parent masking/cards, deterministic scores |
| `backend/utils/excel.py`, `checklist_workbook.py` | Import, checklist/matrix export, ZIP downloads |
| `backend/utils/rollover.py`, `backups.py` | Archive snapshots/undo and encrypted backup/restore |
| `backend/utils/messaging.py`, `realtime.py` | Conversation authorization and Socket.IO |
| `backend/utils/reference_data.py` | Conditional initialization of existing ECCD JSON |
| `backend/migrations/`, `tests/`, `scripts/` | Schema transitions, tests, local setup/diagnostics |
| `frontend/src/services/api.ts`, `types.ts` | Shared Axios/download/error handling and frontend contracts |
| `frontend/src/context/` | Authentication, school settings, assigned teacher sections |
| `frontend/src/hooks/` | Assessment loading, teacher/parent assessment flows, children/profiles |
| `frontend/src/pages/chairman/`, `teacher/`, `parent/` | Active role-page implementations |
| `frontend/src/layouts/`, `components/` | Role layouts, forms, auth, chat, checklist, sync feedback |
| `frontend/src/utils/` | Durable drafts/files, credential drafts, age display, section metrics |

`App.tsx` mounts /super-admin/*, /teacher/*, /parent/* through role guards.
Backend roles are `super-admin` (Chairman), `admin` (Teacher), `user` (Parent);
frontend guard lists also accept descriptive aliases. Chairman redirects remain.
The teacher question route requires `allow_eccd_question_management`.
Old workspace/shim page directories are absent.

The shared `MainLayout.tsx` drawer renders Chairman Portal and Teacher Portal
at `text-base font-bold text-white` on desktop and mobile; Parent Portal keeps
its existing styling. Limit portal-label styling changes to the intended roles.

System Audit Logs (`/super-admin/audit`) receive explicit ISO-8601 UTC timestamps
through `AuditLogItem` in `schemas/operations.py`, used by `/api/analytics/logs`
and `/api/logs` aliases. Historical naive system-log timestamps mean UTC;
normalize offsets at the response boundary without rewriting stored records.
The page and its CSV share a formatter that treats missing offsets as UTC and
formats both date and time explicitly in `Asia/Manila`, regardless of device zone.

Important routed workflows:

- Teacher Management supports Primary Adviser assignment/handover, account
  archive/restore and the separate question-management toggle; no role selector.
- Student Records supports multi-student transfers without deleting evaluations.
- Teacher/Chairman Question Management shares compact 20–24px page headings,
  content-sized domain cards in a responsive 1/2/3-column grid, and compact question
  rows. Keep these styles local to that page; editing and durable drafts are unchanged.
- Teacher Settings aligns access/account sections under one responsive 20–24px
  page title, with 18px section headings, consistent card gaps/padding and aligned
  password requirements. Preserve all eight access gates and existing save/draft flows.
- Chairman Dashboard, Teacher Management, Student Records, Audit Logs and System
  Settings use the Chairman-scoped page/title styles for aligned 20–24px headings,
  compact responsive actions and consistent content widths. Settings sections use
  18px subheadings and shared card padding; preserve modal warnings and all workflows.
- Teacher/Chairman dashboard filters share validated section/year/period scopes.
  Providers/shared GETs coalesce requests without overwriting unsaved drafts.
- Parent Overview contains home observations; Parent ECCD Checklists shows saved
  results under independent marks access. Score release and editing remain separate.
- Parent/Teacher data loads on mount, explicit saves/manual refresh, and visible
  online focus/visibility/reconnection with a minimum 60-second wake cooldown
  (`hooks/refreshOnWake.ts`). No idle child, assessment, readiness or pending-home
  polling. Child selection still falls back to an eligible sibling or empty state;
  access loss preserves drafts. Parent dashboard effects depend on child/adviser
  primitives, and Teacher provider loads do not repeat on access-token renewal.
- TeacherProvider owns `useHomeObservations` once per account. Review consumers
  share its pending rows/error/refresh and the credential-scoped `sharedGet`
  in-flight request. Initial assessment reads also coalesce; explicit review/save
  refreshes bypass older reads so pre-save snapshots cannot replace confirmed work.
  Settings callbacks remain stable and settings are not polled.

The ignored local `graphify-out/graph.json` predates recent changes. Check
freshness and refresh the relevant AST mapping before shared-code refactors;
do not treat stale graph edges as an exact current caller inventory.

## 4. Current relational model

| Table / model file | Identity and important fields |
| --- | --- |
| users / `models/user.py` | user_id, case-insensitively unique email, password hash, role, active/pending/first-login flags; compatibility OTP columns remain; no username column |
| teachers / `models/teacher.py` | teacher_id, unique nullable user_id, optional unique employee ID, names/class label, eight granular parent flags, separate question-management permission |
| parents / `models/parent.py` | parent_id, unique nullable user_id, guardian name/age/education/occupation; guardian-only records can lack login accounts |
| sections / `models/section.py` | section_id, unique name, adviser compatibility pointer; non-null pre_test_parent_editable=true, mid_test_parent_editable=false, post_test_parent_editable=false |
| section_teachers / `models/section_teacher.py` | Assignment ID, section/teacher FKs, assigned date; Primary Adviser only, Active/Inactive, one active assignment per section (migration 008) |
| students / `models/student.py` | **Integer student_id PK**, encrypted LRN, unique HMAC hash, last four digits, names including middle name, DOB/gender, section, family/contact fields, school year, active flag |
| family_access / `models/parent.py` | Parent/student-ID FKs, relationship type, timezone-aware date_linked/requested_at; status constrained to PENDING/SYNCED, default SYNCED for compatibility |
| eccd_domains, eccd_questions / `models/eccd.py` | IDs, domain FK, question text, sequence_order, is_home_based; unique (domain_id, sequence_order) |
| student_eccd_evaluations / `models/eccd.py` | Evaluation/student/question IDs, nullable teacher_id/parent_id, evaluator_role=teacher/parent, PRE/MID/POST, KAYA/DI-KAYA, compatibility evaluation_date, official teacher_evaluation_date, timezone-aware parent_submitted_at and nullable teacher_marked_at; unique (student_id, question_id, testing_period) |
| messages / `models/message.py` | Teacher/parent FKs, sender role, subject/body, read/archive flags, creation time |
| system_logs / `models/log.py` | User-linked actions, TEXT details including rollover snapshots/chunks, timestamp |
| system_settings / `models/settings.py` | Singleton ID 1; title, primary color and logo, system/principal/chairman names, opening month 1-12, current/previous year, rollover timestamp; 022 renames school_name to system_name; secondary_color/profile_pic_url/login_background retired by explicit 018 |
| email_verifications / `models/email_verification.py` | Account/email/purpose-bound hashed challenge/OTP, expiry, attempts; login/registration/password-change/email-change purposes |

Final schema has **no plaintext students.lrn_number or child student_lrn database
columns**. Hybrid Python compatibility properties in student.py,
student_identity.py, and student_reference.py map operations onto protected
identity. Do not restore plaintext SQL columns. Keep FK/cascade integrity.

Blank enrollment/staff-edit LRNs normalize to null in encrypted/hash/last-four
fields; supplied values require exactly 12 ASCII digits. Workbook import still
requires LRNs for matching, and exports leave absent LRNs blank.
Assigned LRNs are AES-GCM encrypted as iv:tag:ciphertext hex, indexed by
HMAC, and publicly masked as eight bullets plus four digits. Public aliases
`lrn`, `lrn_number`, and `student_lrn` contain masked values or "Pending".
The authorized staff student-detail `lrn_number` is the plaintext/null exception. Frontend
URLs/payloads/drafts use student_id; raw LRNs are enrollment/linking and authorized staff-correction inputs.
Some backend path parameters still say lrn and accept valid LRNs or IDs;
preserve those routes and their protection.

### Migration inventory and safeguards

| Version | Module in `backend.migrations` | Current responsibility |
| --- | --- | --- |
| 001 | phase1 | Protected identity foundations and historical compatibility schema |
| 002 | phase2 | ID-based final schema; remove plaintext LRN compatibility columns |
| 003 | parity_batch1 | Widen section/cached class labels to 100 characters |
| 004 | parity_batch2 | Performance indexes and production shared rate-limit storage |
| 005 | parent_linking | PENDING/SYNCED family links and request timestamps |
| 006 | parent_assessment_access | Section-scoped PRE/MID/POST parent editing windows |
| 007 | eccd_evaluator_tracking | Parent provenance, evaluator role and official teacher dates |
| 008 | adviser_takeover | Adviser-only assignments and one active adviser per section |
| 009 | parent_eccd_marks | Independent default-off checklist marks visibility |
| 010 | parent_predictions | Default-off parent prediction permission |
| 011 | section_ownership | Retire orphaned section ownership and synchronize adviser pointers |
| 012 | auth_security_version | Persistent credential revocation version |
| 013 | email_only_identity | Move Chairman name to settings, remove username, normalize emails and enforce case-insensitive uniqueness |
| 014 | production_performance | Add 18 supporting B-tree indexes; explicit transactional maintenance-window upgrade, included in fresh bootstrap |
| 015 | optional_student_lrn | Allow null protected LRNs while preserving assigned-LRN uniqueness and existing student data |
| 016 | teacher_marked_at | Nullable teacher save timestamp; explicit/bootstrap migration with no historical backfill |
| 017 | eccd_question_sequence | Unique idx_questions_domain_sequence on (domain_id, sequence_order); explicit upgrade preserving question rows |
| 018 | settings_cleanup | Explicitly drop secondary_color/profile_pic_url/login_background, preserving every remaining settings field; deploy matching application before upgrading |
| 019 | refresh_cookie_sessions | Private refresh families, 10-second rotation grace; explicit additive upgrade before deployment |
| 020 | remove_trusted_devices | Explicit removal of retired OTP-bypass table after matching app deployment |
| 021 | parent_home_observations | Explicit pending parent observations/reviews and private-photo cleanup ledger; no historical assessment changes |
| 022 | system_name | Rename school_name to system_name, preserving stored values; future defaults use ECCD Management System |

`backend/main.py::initialize_runtime` checks evaluator provenance first, then
checks 016/021/022 without schema mutations. The teacher timestamp remains nullable,
without a default or historical backfill. Missing or incompatible required schema
stops startup; every upgrade remains explicit.
Migration 011 is an explicit ownership cleanup rather than a startup repair;
014 is explicit and optional for startup. 017 is checked and never auto-applied.

Migration 018 is explicit and never auto-applied. The new backend accepts the
three retired settings columns while its ledger entry is absent, so deploy the
matching backend/frontend before taking a protected database backup and stopping
writers for the check/apply/check workflow in `backend/migrations/README.md`.
After 018 is recorded, startup rejects reintroduced retired columns. The old
backend cannot run after the drop; recovering the removed branding values
requires a pre-upgrade database backup. Do not infer that Supabase has been
upgraded merely because the migration file exists.

Before upgrading 017, stop API writers and inspect the configured database.
When performing an authorized upgrade, use:

```powershell
uv run --no-project --python .venv312 python -m backend.migrations.eccd_question_sequence --check
uv run --no-project --python .venv312 python -m backend.migrations.eccd_question_sequence --apply
uv run --no-project --python .venv312 python -m backend.migrations.eccd_question_sequence --check
```

An awaiting database can fail the first check because uniqueness is missing.
Duplicate groups report domain IDs, sequence values and question IDs. Stop and
review intended unused sequences; never delete questions/evaluations or
automatically renumber records to force an upgrade. The migration refuses
duplicates, locks the ledger/question table, upgrades the index transactionally
and verifies preserved question data. It does not rewrite question rows.
Migration 014 accepts the unique index installed by 017.

For a fresh database, after private settings and `INITIAL_CHAIRMAN_*` values
are configured, the explicit bootstrap is:

```powershell
uv run --no-project --python .venv312 python -m backend.scripts.seed_supabase --apply
```

It applies pending **001–024** in order, seeds matching reference data and
provisions the environment-configured Chairman in one transaction. Repeated
runs preserve accounts/reference rows; conflicting reference data aborts.
Existing databases need missing feature upgrades in order; use the migration
README and modules in the inventory above with `--check`/`--apply`. Phase 2
alone does not add newer feature columns. Do not run historical Phase 1 checks
against the final schema or assume a fresh-install sequence repairs every
historical intermediate schema. Preserve backups and stable keys before upgrades.

`backend/scripts/setup_parity_dev.py` references an absent `seed_development`
module and is not a complete current bootstrap. Use the explicit documented
workflow. Documentation checks must not run provisioning, migrations or resets.

## 5. HTTP contract map

`backend/main.py` registers these families and aliases. JSON contracts live in
schemas; workbook/ZIP/backup endpoints stream bytes. Consult code/OpenAPI for
the complete method/path/query inventory.

| Area | Principal paths | Handler |
| --- | --- | --- |
| Authentication | /api/auth/login, /login-step1, /verify-otp, /register-parent, /update-password, /refresh, /send-otp, /request-otp, /logout | `routes/auth.py` |
| Teacher CRUD/access | /api/teachers/, /active, /archived, /create, user-ID update/archive/unarchive/delete aliases, /me/access, /access-controls, /settings GET/PUT, password request/verify; POST /api/chairman/teachers provisioning alias | `routes/teachers.py`, `chairman.py` |
| Parent linking management | GET /api/teacher/students and /api/teachers/students; POST /api/teachers/students/{student_id}/approve-parent-link, /reject-parent-link, /unlink-parent | `routes/teachers.py` |
| Section parent editing windows | GET/PUT /api/teacher/settings/parent-assessment-access, optional section_id for assigned-section selection | `routes/teachers.py` |
| Teacher analytics | GET /api/teachers/dashboard-filters, /dashboard-pie, /dashboard-stats reuse teacher-gated analytics handlers | `routes/teachers.py`, `analytics.py` |
| Students | /api/students/, /all, /create, /archived, /section/{section_id}, /archive-all, /my-child, /linked, /link, identifier read/update/archive/unarchive/delete aliases | `routes/students.py` |
| Chairman records | /api/chairman/students, /students/transfer, /teachers, /teachers/{teacher_id}/permissions | `routes/students.py`, `chairman.py` |
| Sections | /api/sections/, /{section_id}/assign; /api/chairman/sections, /{section_id}/assign-teacher, /{section_id}/assign | `routes/sections.py`, `chairman.py` |
| Teacher ECCD | /api/eccd/students, /domains-progress, /assessment/{lrn}, /evaluate, /student/{student_lrn}, /section/{section_id}/summary | `routes/eccd.py` |
| Parent ECCD | /api/eccd/parent/assessment/{student_lrn}, /evaluate, /domains-progress/{student_lrn}, /dashboard-stats/{student_lrn}, /progress/{student_lrn} | `routes/eccd.py` |
| Parent children | /api/parents/children, /children/link, /children/{lrn}, /children/{lrn}/eccd-summary | `routes/parents.py` |
| ECCD configuration | /api/eccd-config/ domain/question CRUD and home-based switch; /api/chairman/eccd-data, /eccd-domains, /eccd-questions aliases | `routes/eccd_config.py` |
| Analytics/audit | /api/analytics/filters, /pie-data, /stats, /logs; /api/logs aliases | `routes/analytics.py` |
| Import/checklists | POST /api/teachers/import-students; GET /download/{lrn}, /download-all | `routes/teachers.py` |
| Summary exports | /api/chairman/export-eccd, /sections/{section_id}/export-summary; /api/eccd/section/{section_id}/export, /export-all | `routes/chairman.py`, `eccd.py` |
| Year-scoped ECCD exports | GET /api/eccd/export/cards-zip, /card-single, /section-summary; required school_year plus section_id or student_id | `routes/eccd.py`, `schemas/eccd.py`, `utils/excel.py` |
| Messaging | /api/messages/contacts, /history, /send, POST /, /notify-student, /unread-count, /unread, /read, /mark-read; /link-lrn linking alias | `routes/messages.py`, `students.py` |
| Settings/year | /api/settings, /update, /rollover, /undo-rollover, /revert-school-year; /api/chairman/rollover-year, /undo-rollover | `routes/settings.py` |
| Chairman account | /api/chairman/verify-password, /account | `routes/chairman.py` |
| Backup | /api/backup/export, /restore; /api/chairman/backup/export, /restore | `routes/backup.py` |
| Teacher ML | GET /api/ml/students?section_id=N; POST /api/ml/predict/student/{student_id}, /api/ml/predict/sandbox | `routes/ml.py` |
| Staff ML diagnostics | GET /api/ml/plots/{filename}; allowlisted static PNGs, teacher/Chairman only, no-store | `routes/ml.py` |
| Parent ML | GET /api/ml/parent/readiness/{student_id}; POST /api/ml/parent/predict/{student_id} | `routes/ml.py` |

Shortened paths in each row are relative to that row's API prefix.

Axios uses in-memory bearer tokens, credentials, and a 60-second default
timeout (including login). Bearers attach only to the configured API origin,
including resolved relative URLs; foreign destinations lose Authorization.
Downloads use 120 seconds, decode blob-contained JSON errors, and honor
Content-Disposition. Relevant settings payloads convert to multipart. HTTP
errors expose detail/message; 422 responses retain location/type/message without
echoing sensitive inputs. Protected API 401 `TOKEN_EXPIRED` responses (or an
expired access JWT) use one shared in-flight refresh and retry each rejected
request at most once; incorrect-current-password responses are excluded.
`SESSION_REVOKED`/`INVALID_TOKEN` never trigger renewal. Auth endpoints never
recursively retry; foreign API origins never receive these tokens.

## 6. Authentication, ownership and parent access

Email is the account identity, normalized case-insensitively; profile/settings
names supply greetings/audit actors. No new username fields. Personal passwords
require 8+ characters, uppercase/lowercase and a number, within bcrypt's 72-byte
limit. Teacher temporary passwords use their own 8-character minimum and
mandatory first-login replacement; restricted sessions cannot access ordinary
protected APIs/chat.

The production UI is https://ameskinder.com (and www.ameskinder.com); API and
Socket.IO use https://api.ameskinder.com. CORS explicitly permits both UI origins,
https://ames-ml.vercel.app and localhost:5173, with credentials, explicit methods
and headers, and exposed Date/Retry-After. Production vercel.app visits redirect
to the custom site: Strict cookies cannot authenticate a cross-site preview.

Access JWTs use `tokenType: "session"` and a 30-minute lifetime. React/API service
hold the access token and user profile only in RAM. No token, refresh_token, user
or role goes into localStorage/sessionStorage; exact legacy keys are purged.
Durable drafts remain; retired device-token/preference keys are removed. Axios sends credentials and the RAM
bearer only to the configured API origin; Socket.IO uses that same RAM token.

Login, registration, OTP and credential replacement return `access_token`, its
compatibility alias `token`, and `user`. They deliver refresh JWTs only through
ames_refresh_token: host-only, HttpOnly, Secure in production, SameSite=Strict,
Path=/api/auth, Max-Age=86400 (REFRESH_TOKEN_EXPIRE_MINUTES defaults to 1440).
Secure is disabled only for plain HTTP loopback in development. Refresh JWTs
include sub, credentialVersion, role, sid, jti and exp; they cannot authenticate
protected HTTP/Socket.IO routes. Access JWTs cannot renew sessions.

POST /api/auth/refresh reads only the cookie (no JSON credential), checks exact
Origin or Referer, and reloads/locks the PostgreSQL account and cookie family.
Production rejects missing/untrusted origins. It validates signature, token type,
active/pending state, required profile, role and credential version. The private
auth_refresh_sessions table stores family IDs/current and previous random JTIs,
a 10-second predecessor deadline and expiry; it never stores JWT strings.
During grace, parallel predecessor/current requests receive the same successor
cookie; after grace, predecessors fail. Rotation slides the 24-hour expiry;
there is no absolute login-age cap. First-login restrictions remain enforced.

On F5, AuthProvider shows a loading state and calls credentialed refresh before
mounting protected pages. BroadcastChannel("ames-auth") synchronizes login,
renewal and logout within the same UI origin, without persistent credentials.
Proactive renewal occurs about two minutes before expiry with exposed HTTP Date
clock compensation, focus/visibility/reconnection checks and a shared in-flight
promise. Protected expired 401s retry at most once. SESSION_REVOKED/INVALID_TOKEN,
auth routes and foreign origins never recursively renew. Late responses cannot
restore logged-out/replaced memory. Messaging renewal preserves form subtrees.

Network/timeouts and 408/425/429/5xx preserve memory and drafts and share a
30/60/120-second cooldown, honoring a longer Retry-After; offline renewal pauses.
Startup outages show a recoverable loading state instead of assuming logout.
Only startup session restoration to a parsed API hostname of `localhost`,
`127.0.0.1` or `::1` (including `[::1]`) bypasses `navigator.onLine` and attempts
the local backend; actual request failures retain the existing retry/loading
behavior. Non-loopback APIs, proactive renewal, online/offline listeners and
draft handling keep their existing offline checks and behavior.
Confirmed rejection ends the session with session=expired|revoked|invalid;
ACCOUNT_INACTIVE revokes while ordinary permission 403s do not log users out.
No generic form replay is introduced: only authorized teacher ECCD drafts replay.

POST /api/auth/logout revokes the cookie family and deletes the matching cookie
attributes/path, and expires both legacy device cookies; the next password login requires OTP.
An offline logout sets only the non-sensitive ames_logout_pending helper so F5
cannot resurrect the cookie before server logout succeeds. Credential revocation
deletes all account refresh families. Copied access JWTs can finish their short
lifetime unless account credentials are revoked. Existing browser-storage sessions
must sign in once after this release. Refresh families are excluded from encrypted
backups and cleared on restore, never restored as active sessions.

Migration 019_refresh_cookie_sessions is explicit and additive: apply/check it
before deploying this backend; startup checks and never auto-applies it. Enable
RLS and revoke PUBLIC/anon/authenticated access; only the direct database backend
uses this table. Fresh bootstrap includes 001–024.

JWTs bind to live credentials and persistent security version. Inactive/pending
accounts cannot use protected services. Credential changes, archive/restore and
adviser deactivation revoke prior sessions. OTP challenges are account/email/
purpose-bound, hashed, expire after 10 minutes and allow five incorrect attempts.
Every new production password login requires OTP. Device trust and the 30-day
bypass are removed. Obsolete remember/device/forget fields remain inert API
inputs. New challenges omit remembered-device claims; older claims are ignored.
Successful session delivery/logout expires host-only device_token and
trusted_device_token cookies at their historical root path. Frontend initialization
deletes only ames_device_token, ames_login_remember_device and
ames_registration_remember_device (plus legacy credentials) from both browser
stores, preserving ames_logout_pending and every work draft. Valid refresh
sessions continue working without another OTP until expiry/revocation.
Migration 020_remove_trusted_devices is explicit and never run at startup.
Deploy the matching app first; retain a protected backup, stop API writers, then
run --check, --apply, --check. DROP TABLE RESTRICT refuses external dependencies;
only user_trusted_devices and its own objects are removed. The app works before
and after cleanup. Never run an old backend against the post-020 database. Browser terms acknowledgments persist in
tab storage; supplied `terms_accepted` values are validated while omission
remains API-compatible. This is not a stored database consent ledger.

Ownership uses **Primary Adviser** only: at most one active adviser per section
and one active section per teacher. Moves retire incoming teachers' old active
assignments and clear old pointers. Handovers deactivate displaced advisers
without another active assignment. Restoring an account requires explicit
section reassignment. Substitute/OJT are retired roles and grant no access.
Moves/transfers preserve student records, evaluations, family links and section
editing windows. Assignment changes and audit writes commit atomically.

Question writes use `verify_eccd_question_access`: Chairman unconditionally,
teacher only with `allow_eccd_question_management` (default false).

Parent access inherits through `get_active_adviser_for_student` from the
section's **active Primary Adviser with an active account**. Cached pointers or
historical assignments cannot grant access. Use these eight flags; the staff
question-management flag is separate. Do not add coarse parent booleans.

| Teacher column | Default |
| --- | --- |
| allow_parent_view_student_info | true |
| allow_parent_view_eccd_pre | false |
| allow_parent_view_eccd_mid | false |
| allow_parent_view_eccd_post | false |
| allow_parent_view_eccd_marks | false |
| allow_parent_predictions | false |
| allow_parent_edit_student_info | true |
| allow_parent_edit_home_based_eccd | false |

Parents require a SYNCED family link, an active student and an eligible adviser.
Unavailable existing children return 403; deleted students return 404. Hiding
preserves links, evaluations and device drafts.

First account claims without account-link history become SYNCED; guardian-only
records do not count as prior claims. Following an account claim, unlink or
rejection, new claims become PENDING pending adviser approval. Existing claims
block competing accounts; identical retries retain status. Exact audit metadata
IDs and conservative historical name matching establish history where available.
Deleted logs/renamed learners can leave gaps; do not invent history or backfill.

Score release, marks, editing and prediction are independent gates:

- Unreleased official scores/dates/ages/progress are null, with
  `is_published=false` and **Pending Adviser Release**. A locked latest period
  cannot expose an older released period as a substitute.
- Marks permission allows recorded answers/evaluator roles across configured
  domains/periods without releasing scores or enabling editing. Without it, only
  the authenticated parent's own home observations in globally and section-enabled
  windows may be visible; teacher/other-parent marks remain masked.
- Home writes require global edit permission **and** the section's period window
  (PRE=true, MID=false, POST=false by default). Backend 403 enforcement remains
  mandatory; locked placeholders/disabled frontend actions supplement it.
- Prediction generation requires its separate flag, PRE readiness and independent
  PRE release (section 11); marks permission is not a substitute.

Parent profile saves send changed fields against a persisted baseline. Omitted
fields preserve values; explicit null may clear optional details. Guardian names
cannot be cleared; a new guardian needs a name. Changes to shared guardians check
sibling access and roll back all writes on rejection rather than forking records.
Teacher Settings overlays only explicitly present matching-owner draft booleans
and submits accumulated pending changes. Other fields retain server values.
Settings/links/profile saves require explicit online retry after failures.

Production rate limits use shared PostgreSQL counters; development uses
process-local counters. Login aliases share 15 requests/15 minutes; general API
traffic is 120/minute. Messaging has separate read/read-receipt/send buckets.
Use `backend/utils/rate_limits.py` for exact budgets/alias mapping; preserve
Retry-After/cooldowns and sanitized storage-unavailable 503 behavior.

## 7. Assessments, provenance, dates and analytics

Periods are PRE/MID/POST and answers KAYA/DI-KAYA. Teacher batches validate
questions/periods, lock the student and enforce **PRE < MID < POST** dates before
writes. `backend/utils/assessments.py` separates confirmation from editing:

- Equal-answer teacher saves set official teacher/date fields but preserve
  `evaluator_role` and `teacher_marked_at`, including existing parent
  attribution. They do not invent a new teacher-edit timestamp.
- New/changed teacher marks set teacher provenance and the actual server
  `teacher_marked_at`. Changing an answer with parent submission history requires
  that question in `edited_question_ids`, otherwise 409 before any writes.
  `parent_id` and `parent_submitted_at` remain historical provenance.
- Existing teacher-dated rows in the selected period have official dates normalized
  to the submitted date. Untouched parent-only rows remain without official dates.
- Parent submissions create only new permitted home answers. Identical retries
  are no-ops preserving author/time; changed saved answers return 409, including
  attempts by another linked parent. The whole batch is validated before writes.
  Parent observations never replace teacher identity or official dates.

`now_pht` and date helpers use Philippine time (UTC+8). Official testing dates
are the earliest explicit `teacher_evaluation_date`. Grading display prefers
that date, otherwise parent submission/compatibility dates; fallback never
confirms an official test. Actual save timestamps differ from chosen assessment
dates. Unknown historical teacher timestamps remain null. Import and backup
compatibility retain this distinction.

Teacher period access/saves are section-wide and sequential. MID requires every
active student currently in the section to have all configured PRE indicators
saved (including home/custom questions) and an explicit official teacher PRE date.
POST requires the same for both PRE and MID; PRE blockers take precedence. Saved
parent marks count as answers, but parent/compatibility dates and virtual answers
cannot satisfy prerequisites. There is no additional school-year filter.
`GET /api/eccd/section/{section_id}/period-gates` returns authorized, masked
incomplete-student lists/counts for the teacher dialog. `POST /api/eccd/evaluate`
rechecks existing tables before writes and returns 409 with the prerequisite and
remaining count. The website blocks selection/save and offers Assess Student to
select that student and open the earliest unfinished prerequisite (PRE before
MID), then the first domain with server-unsaved indicators in official checklist
order (Gross Motor through Social-Emotional, followed by custom domains).
This works from the domain overview or another domain; drafts and virtual carried
answers never count as saved. Date-only blockers open the first domain for the
official testing-date save. Pending Home-Based Assessments is a content-sized
header action beside Online/Preview/Download, on one compact row at desktop
widths >=1024px and wrapping on smaller screens, with an amber review icon and
count pill (strong orange for pending rows, softer amber at zero).
Missing gate data keeps MID/POST locked; drafts survive
failures and backend rejection also covers queued teacher submissions. Parent
home routes remain governed by their independent permission/section windows,
without classmates' prerequisites. No schema migration is required.

The Teacher checklist combines Back/domain/count in one header row, followed by
numbered domain pills and compact Student/Period/Grading Date/Decimal Age controls.
Student Autocomplete searches names and the visible masked LRN/suffix only;
Previous/Next follow roster order without wrapping. Navigation retains the other
selection, active period and owner-scoped answer/date drafts, and never saves.
Picker options show the active domain/period's server-saved count; domain pills
show the selected student's counts, with an asterisk for unsaved changes.
Virtual carry-forward/drafts do not inflate saved counts. Missing counts display
an em dash until available, never an assumed zero. Opening the picker reads missing
assessments through the existing credential-scoped shared GET in batches of four;
confirmed selected-student reads replace its snapshot. Wake/sync/review refreshes
invalidate roster snapshots, with no idle polling. Keep the checklist's 96px
bottom padding so the sticky Save Assessment dock clears the final question.
Focused browser coverage is `tests/teacher-eccd-assessment.spec.ts` using
`playwright/playwright.parent-assessment.config.ts`; always select this spec explicitly.

Carry-forward is virtual and per question: saved PRE KAYA prefills MID/POST;
saved MID KAYA prefills POST. Parents cannot downgrade inherited KAYA. Teachers
are locked only by earlier teacher-marked/confirmed KAYA, using evaluator role
`teacher` OR a non-null `teacher_evaluation_date` (equal-answer confirmation
retains parent attribution). Unconfirmed parent home KAYA remains editable by
teachers, including the original period with existing correction confirmation.
A saved teacher MID DI-KAYA resets an earlier unconfirmed parent PRE source into
unanswered POST; it cannot bypass a separate earlier confirmed KAYA lock.
`ChecklistQuestion.carry_forward` contains role-specific `locked`, `editable`,
`restricted` or null values by period. Hidden sources yield neutral restrictions,
preserving independent marks access and all editing gates. Saved `answers`,
scores, dates, exports and completion counts never include virtual answers.
Inherited-only submissions require explicit Save; checklist/home rows say
"draft-not save" on a single line and stay visible until HTTP 200/201. Drafts cannot bypass
locks and remain revision-safe through failures. Existing conflicting records
require reviewed saves. The older `pre_kaya_question_ids` response field remains
for compatibility; current clients use per-question metadata. This rule requires
no migration and is independent of official-domain ML readiness (section 11).

Official scoring uses `backend/eccd_scoring_data.json` for GM/FM/SH/RL/EL/C/SE
and closest-lower lookup fallback. Decimal age uses elapsed years/completed
months and one-decimal ROUND_HALF_UP at the assessment date. Roster/profile age
uses the school-year opening-month baseline where valid, otherwise today.
Never use a static stored age or replace official scores with predictions.
The frontend JSON must remain byte-identical; `test_scoring_asset.py` checks it.

Parent dashboards choose latest evaluated POST > MID > PRE with release gating.
Domains rank by KAYA/recorded answers with alphabetical ties.
`assessmentMastered` requires POST, records and zero DI-KAYA; it does not itself
prove all configured questions are answered. Recorded-item ratios are distinct
from official scaled/standard scores and teacher-confirmed completion.

Teacher dashboards default to explicit PRE and the active section, with no
period fallback. Progress counts active students with every configured question
teacher-dated. Excellence uses recorded KAYA ratio; critical focus uses recorded
DI-KAYA counts. Pending evaluations retain partial/parent-only states and link
by student ID/period/domain. Chairman year/section/period filters share scope.
Chairman stats and pie queries include only active students for the configured
current school year, both with and without an explicit period. Other specific
years include retained active and archived students matching `Student.school_year`;
`All` includes all retained students (including inactive current-year and null-year
rows), counting each student/evaluation once. Missing/blank current-year settings
keep specific-year views active-only without creating settings on reads. Manual
and rollover archives share the same flag and both appear in historical/All views;
permanently deleted records remain absent. Rollover preserves student year/section
and evaluation history. Evaluation attribution still follows the student's stored
year; Teacher authorization and active-student rules remain unchanged, and the
Chairman teacher KPI remains a live active-account count.
Developmental Summary uses the official five keys Delay, Slight Delay, Average,
Slight Advance, Highly Advance (UI expands Advancement wording); cohort-scoped
totals and per-section male/female counts use scoped official scoring. Preserve
omitted-period/interpretation compatibility in `dashboard_analytics.py` and
route validation. Dashboard ratios/support rankings are not official diagnoses.

## 8. Question ordering and Excel import/export

`routes/eccd_config.py` allocates `max(sequence_order)+1` under a
destination-domain row lock for create/cross-domain moves. Text/home edits keep
position; gaps remain. Legacy sequence inputs are optional and ignored. The UI
has no editable sequence field. Migration 017's unique index protects external
writers. Preserve IDs, existing sequences and evaluation references.

Official domains are IDs 1–7 (GM/FM/SH/RL/EL/C/SE). Custom domains are
supplementary: their records cannot supply official checklist/summary dates or
summary header dates, or enter ML readiness, prediction dates/features/item
positions. Never invent official scoring codes for them.

`utils/excel.py` imports .xlsx **Info Sheet** and GM/FM/SH/RL/EL/C/SE tabs,
matches LRNs/domain names/question order, handles Excel date epochs and commits
demographics/guardians/evaluations per student. Invalid students roll back
individually; successful rows remain. Result:
`{ successCount, failedCount, errors: [{ row, error }] }`.
Cross-section updates remain forbidden. Do not assume teacher interactive
batch-date validation also runs in this separate importer.

Section mismatch returns 409/`SECTION_MISMATCH` before writes. Explicit
`overwrite_section` confirmation bypasses only the file-name check, never
ownership/cross-section protection. Confirmation binds file revision and target
section. Cancel/failure/partial import retains workbook/errors; retry requires
explicit online submission.

Limits: 20 MiB upload, 50 MiB expanded ZIP, 128 members, 64 worksheets (including
hidden), 2,000 rows and 250,000 explicit workbook cells. Dimensions/formatting
can reach Excel XFD; bounded reads use 100 Info Sheet and 256 assessment columns.
Extra EasyCD tabs are supported around the import format; this does not add
CHECKLIST-export reimport or establish acceptance of an untested production file.

Tracked blank assets and `backend/assets/templates/manifest.json` define layouts
and hashes:

- Individual `ECCD_Checklist_Blank_Template.xlsx` exports contain **one CHECKLIST
  sheet**. Original-domain mappings remain bounded. Overflow standard questions,
  then custom domains, append copied Gross Motor panels with up to 13 questions
  within that sheet. Repeated identification, row-height adjustment, page breaks
  and extended print area keep panels readable. Answer-cell comments retain save
  timestamps. Preview HTML includes the extended CHECKLIST and reads saved records.
- Custom ISKOR rows show literal KAYA/configured-question ratios, or an em dash
  for unassessed periods. **Custom Domain Results — Supplementary** lists
  configured counts and KAYA/answered counts per period, including saved parent
  observations visible to staff. It requires neither official date nor birth
  date. Unanswered questions are never inferred as DI-KAYA.
- `ECCD_Summary_Matrix_Template.xlsx` exports ten base sheets in order:
  **PR, M, PO, GMF, FMF, SHF, RLF, ELF, CF, SEF**. Domain sheets repeat the cohort,
  include all genders and record numeric 1 for saved K/D marks. Official raw
  scores retain teacher-date/birth-date requirements and the deterministic scorer.
  Overflow groups use copied domain continuation layouts with whole-domain
  totals; custom domains use supplementary continuations without official codes.

Authorized staff exports decrypt LRNs in memory; absent LRNs stay blank.
Cohorts group by section **and individual school year**, batch at most **30
children** per summary workbook and ZIP multiple workbooks. Never drop children
beyond 30. Year-scoped ZIP/summary routes include active/inactive cohorts.
Individual year-scoped downloads require active current-year students; historical
individual requests return 400 directing staff to the section ZIP. Ownership is
checked even for empty sections; absent cohorts return 404. Preserve compatibility
download routes and all PRE/MID/POST content.

Relevant regressions in `backend/tests/`: `test_eccd_question_order.py`,
`test_eccd_card_exports.py`, `test_checklist_workbook.py`, `test_eccd_exports.py`.

### Staff PDF export option

Chairman Student Records' Download ECCD Records, Teacher Management's section
Export summary, and Teacher ECCD's records/summary dialogs offer Excel (.xlsx)
or PDF (.pdf). The existing authenticated `downloadFile` client handles both;
bearers remain in RAM and downloads use blob responses. Excel remains the
default and its workbook generation, filenames and ZIP behavior are unchanged.

All existing staff Excel routes also accept validated `format=pdf`: Chairman
`/api/chairman/export-eccd` and `/sections/{section_id}/export-summary`, ECCD
`/api/eccd/export/card-single`, `/export/cards-zip`, `/export/section-summary`,
`/section/{section_id}/export` and `/export-all`, plus teacher compatibility
`/api/teachers/download/{lrn}` and `/download-all` (shortened paths retain their
family prefix). Authorization and cohort selection run before PDF generation.
PDF cohort scope matches Excel, including all PRE/MID/POST periods, archived-year
rules, and section/year cohorts with 30-child summary parts. Chairman Student
Records' export remains independent of roster year/search filters. Bulk
downloads remain ZIPs containing PDFs; a single summary part for a specific
section is a PDF, while multiple parts/cohorts remain a ZIP.

`utils/pdf.py` uses fpdf2 and the already-installed Matplotlib DejaVu fonts,
without OS font packages. It reads populated Excel workbooks without modifying
them. Chairman individual PDFs retain their existing portrait full-content layout.
Teacher individual and bulk checklist PDFs use the template's landscape,
three-panel front/back structure and its saved break after row 33: the front
contains Social-Emotional, demographics/family details, PRE/MID/POST dates/ages
and official raw/scaled/overall scores; the back contains the other six domains
and a bottom Parent/Teacher Remarks & Signature block. Preserve every KAYA /
DI-KAYA mark and all official scores. Measure merged cells and wrap text within
clean borders using compact 5.5-7pt type so the standard 109-question checklist
occupies exactly two pages. The latest two-page-only requirement supersedes the
earlier supplement approval: omit custom/extra panels and saved-mark timestamp
appendices from Teacher PDFs. Keep header words intact (DI-KAYA breaks only at
its hyphen; RAW/SCALED SCORE break between words). Unusually long edited text may
use an ellipsis in the print copy to enforce the cap; stored data and Excel
content remain intact. Teacher bulk exports remain
ZIPs of each student's PDF, using the identical Excel authorization/cohort rules
(including inactive records when a school-year cohort is selected). Only Teacher
PDF branches in `utils/excel.py` select `teacher_checklist_pdf`; Chairman PDFs,
Excel generation and the shared Section Summary renderer remain unchanged.
The Teacher Download ECCD Records modal places File Format and School Year
side-by-side on desktop and stacked on mobile. A full-width searchable student
Autocomplete defaults to All Students in Section (ZIP), shows all eligible
current-year students in the section when opened, and filters by name or
available LRN (including the displayed masked suffix). Clearing search restores
all choices. Archived years retain section ZIP-only behavior. Individual,
section ZIP and summary downloads continue through the RAM bearer/blob client.
Chairman and Teacher Section Summary PDFs contain only the three official
score-summary sheets PR/PRE, M/MID and PO/POST, one landscape A4 page per period
for a normal 30-child part. Omit all domain question-mark tabs (including custom
and continuation tabs) from summary PDFs; Excel keeps every original tab.
Use 7pt text, tight cell padding and one 17-column table without horizontal
slicing: identity/dates/age, seven raw/scaled pairs, total scaled, standard score
and interpretation; wrap headers at words. Summary metadata appears only at
the top of every page: school and optional school number; report and
PRETEST/MID/POSTTEST; section, school year, teacher and official testing date.
Do not repeat metadata below the student table. Anchor the aligned male/female/
total HA/SA/A/SD/D counts table near the bottom of each period's final page,
above the footer. Reserve bottom space so student rows cannot collide with it.
The renderer fits ordinary 26–32-row inputs on one page per period and supports
50-row vertical overflow with repeated metadata/column headers and counts only
on the final continuation. Actual export cohort batching remains 30 children;
these larger inputs are renderer capacity tests, not a change to downloads.
Each page has Page X of Y and an export timestamp
in Philippine Time (Asia/Manila, UTC+8). Every Teacher checklist, including each
bulk ZIP member, shows Page 1 of 2 / Page 2 of 2. Targeted checks are
`backend/tests/test_pdf_exports.py` and the non-browser
`node --test frontend/tests/pdf-export-options.test.cjs`.

The focused browser spec is `frontend/tests/pdf-exports.spec.ts`, run with
`pnpm.cmd --dir frontend exec playwright test --config playwright/playwright.pdf-exports.config.ts`.
It uses synthetic SQLite records, real signed bearer validation/PDF/XLSX routes,
the existing RAM session helper and HttpOnly cookie delivery; unrelated UI data
is mocked. The original 2026-11-14 run exposed a 36-versus-3 page conflict;
the user resolved it in favor of score-only, three-page section summaries. The
focused rerun passed all three Playwright checks, including the exact page count,
PDF/Excel downloads and RAM bearer/session integrity.
The header/bottom-count refinement also passed all three focused browser checks.
The strict two-page/modal refinement passed all three browser checks, including
desktop side-by-side/mobile stacked format/year fields, ZIP-default student
selection, live name/LRN search and clearing, individual/summary/bulk PDF/Excel
downloads, ZIP member page counts and session integrity. Frontend app TypeScript
checking (`tsc --noEmit -p tsconfig.app.json`) also passed.
`backend/tests/test_pdf_exports.py` passed 19 tests: summary placement/capacity,
all 109 official checklist questions and 327 period checkmarks on exactly two
pages, scores/dates/footer/signature clearance, omitted Teacher custom/timestamp
appendices (including oversized edited text), ZIP scope, role
checks, unchanged Chairman rendering and unchanged workbook content/styles.
This check does not verify cookie renewal or production data/deployments.

Release `2109496` was merged into main and observed live on Render and Vercel on
2026-11-14. Production health/readiness, export schemas, unauthenticated role
protection and CORS passed; deployed UI smoke passed with synthetic API/PDF data.
No authenticated school-data downloads or production inference were tested.
See the dated production-verification entry in AI_CONTEXT_HISTORY.md for exact
deployment IDs, log windows and the distinction from real-JWT local PDF checks.

## 9. Messaging, settings, rollover and backups

Messaging requires active teacher/parent accounts linked through an active child
and active assignment. Socket.IO uses `auth: { token }` and authorized rooms
`teacher-N-parent-M`. **HTTP persistence is authoritative**: committed messages
and exact read receipts push to currently authorized sessions/tabs. Failed
transport delivery does not turn a confirmed save into failure. One connection
per portal tab deduplicates messages. Web transports prefer WebSocket then polling
(`tryAllTransports` preserves fallback); there is no recurring HTTP fallback-read
loop. Socket events refresh unread counts; reconnect and visible online wake
events recover reads with a minimum 60-second cooldown, honoring Retry-After.
Failed sends retain scoped drafts for explicit manual
retry. Read recovery never authorizes automatic replay of message writes.

Push is process-local under the current single-process assumption. Multiple
API processes would need shared event transport; production rate counters are
already shared independently. Preserve cooldowns/Retry-After and live credential/
relationship checks. See `utils/messaging.py`, `realtime.py` and frontend
`MessagingContext.tsx`.

Settings contain the title, primary color, portal logo, system/principal/chairman
names, current year and opening month (default August). Public settings GET can
create singleton defaults, so is not guaranteed read-only. Logos are base64 data
URLs. Secondary color and profile-picture settings are retired; login and
registration always use the bundled `background_pic.webp`. The former background
upload endpoint is removed. New enrollment uses the configured school year.

Login and Registration share a top-right **Download App** link in `AuthBackdrop`,
outside their form cards. Responsive vertical padding prevents overlap, including
short/narrow screens. It opens/downloads separately without submitting or clearing
inputs. `VITE_PARENT_APP_DOWNLOAD_URL` in `frontend/.env` and its template points
to the user-supplied Google Drive sharing page (file ID
`1GjsVuLmhhjKZVLjJPB3ww-Ziou2xNMYd`); users download from Drive after it opens.
Restart Vite/rebuild after changing this setting. The blank/unset same-site
fallback requires copying the signed native APK to ignored
`frontend/public/downloads/ames-parent.apk`.
The APK and `.env` remain outside Git; a source checkout alone supplies no APK.
Focused coverage is `tests/auth-download.spec.ts`, explicitly selected with
`playwright/playwright.parent-assessment.config.ts`; no other specs are needed for this link.

Migration `022_system_name` explicitly renames `system_settings.school_name` to
`system_name`, retaining stored branding and all other settings. Startup checks
022 without applying it; stop API writers for the coordinated schema/backend/client
upgrade and never run the older ORM after renaming. `GET /api/settings` and both
`PUT /api/settings` and `/api/settings/update` use `system_name`. Chairman System
Personalization labels it **System Name:**. Web sidebar/login/document title and
native branding read it; `system_title` remains an independent compatibility field.
Older Chairman `school_name` drafts remain readable until revision-matched save.

`backend/constants.py::OFFICIAL_SCHOOL_NAME` is always **APOLINARIO MABINI
ELEMENTARY SCHOOL**. Checklist/continuation/summary workbooks, HTML previews and
PDFs use it independently of branding; web student School fields use the same
fixed identity. Imports validate supplied school headers in Info Sheet and domain
tabs against this name (case/whitespace-insensitive), before student writes;
historical workbooks without school headers remain supported. Section override
never bypasses school identity validation.

Rollover archives exactly its active batch and records snapshots transactionally.
Undo has a **30-day window**, restores only that batch's IDs and original month
and never globally reactivates older archives. Restore/rollover are explicit
confirmed actions and never automatically replay offline.

Current backups are strict typed JSON in a **Fernet .enc** envelope.
`utils/backups.py` validates before replacing school data, preserves **live users/
credentials**, clears OTP challenges and refresh families, restarts school-data sequences and
commits atomically. Invalid keys/relationships abort. Never generate replacement
keys to bypass failure or accept historical SQL/CBC formats as current restores.
Backup routes remain Chairman-only. New backups omit user_trusted_devices;
old backups discard only that retired top-level collection before strict
validation. No trusted-device or refresh records are imported.

New encrypted backups omit the three retired branding settings. Older backups
remain importable: `SettingsBackupRow` discards exactly `secondary_color`,
`profile_pic_url` and `login_background` before strict validation, while unknown
settings keys are still rejected. Current school-settings submissions use an
explicit field list so old durable drafts cannot resend retired values; drafts
are otherwise retained until revision-matched server confirmation.
New backups export `system_name`; restore maps legacy `school_name` into it.
Conflicting dual-name values and unknown settings keys are rejected before writes.

## 10. Offline durability and development rules

Preserve inputs across reload, network drops, session expiry and access changes.
**Never call `localStorage.clear()`.** Evict only the exact key/revision after
HTTP 200/201 confirmation. Older responses must not erase newer edits. Logout,
child hiding and permission revocation preserve work drafts. Refetches must not
replace unsaved inputs or cross owner/student/section selections.

| Draft | Owner-scoped key |
| --- | --- |
| Teacher ECCD | `eccd_draft_${studentId}_${testingPeriod}_${domainId}_${ownerId}` |
| Parent ECCD | `eccd_draft_${studentId}_${testingPeriod}_${domainId}_home_${ownerId}` |
| Generic form | `ames_draft_${ownerId}_${resource}` |

`frontend/src/utils/drafts.ts` stores owner, values, revision and pending/error
state. `syncDrafts`/`isTeacherEccdDraft` permit automatic replay only with:

1. An online authenticated **teacher (`admin`)** session whose user ID matches
   the owner and that still has a token.
2. A matching teacher ECCD key with positive student/domain/owner IDs and a
   PRE/MID/POST period; parent `_home_` keys do not qualify.
3. Exactly **`POST /api/eccd/evaluate`**, with payload student ID and period
   matching the key, and stored revision still matching the pending snapshot.
4. Server authorization and HTTP 200/201 confirmation before revision-safe cleanup.

The generic relative-`/api/` mutation path/method validator supports manual saves;
it is **not** automatic replay authorization. `SyncStatus.tsx` calls only eligible
teacher ECCD replay on mount/reconnection and reserves its sync action/wording for
those drafts. Parent/Chairman sessions, home observations, settings, links,
messages, sandbox predictions, other forms and uploads require **manual online
submission**, including legacy queued records. Show:

> Your draft is saved on this device. Reconnect and submit again.

Credentials persist in tab-scoped sessionStorage. `fileDrafts.ts` retains selected
files/revisions in IndexedDB; files survive reload but never auto-upload after
reconnect. Partial imports retain workbook/errors. Storage-full feedback must
tell users to keep the page open. Do not add a generic replay worker or purge
old queues. `eccdOfflineSync.ts` is a shared-primitives re-export, not broader
replay permission.

Use explicit TypeScript contracts, avoid `any`, and preserve parent gates.
MUI custom styling belongs in `sx`, with responsive sizing, rounded controls,
soft depth, whitespace and readable typography. Native/Tailwind components remain
supported. Preserve route aliases, response shapes, database constraints,
evaluation history, permission masking, official scoring and durable drafts.

## 11. Current ML service and verification

### Durable model registry and explicit retraining

Chairman Settings ends with **Prediction Model Configuration**, containing
dataset encoding/export and model training/registry panels. Both dataset source
checkboxes default true; if neither the private archive nor frozen baseline is available, the UI automatically
unchecks/disables its option and shows a subtle privacy notice, leaving the
five-category table and manual CSV export available. The saved source preference
is preserved. Each change requests a fresh cancellable preview, with
all five category/origin counts and incomplete/duplicate totals. Single-class or
missing-category previews warn against all-Average training and recommend the
1,500-row synthetic baseline. Export posts the selected flags and downloads the
returned CSV content as `ames_eccd_training_dataset.csv`, displaying the actual
export summary. No base CSV selector is provided in this UI.

Multipart requests to `/api/ml/models/retrain` and
`/api/ml/dataset/export-updated` have a 5.5 MiB total request ceiling, including
form overhead; each CSV retains its separate 5 MiB file limit. JSON and other
requests retain the 50 KiB default unless an existing upload exception applies.

Training accepts a file-picker/drop CSV up to 5 MiB, optional 120-character label
and a default-enabled synthetic anchor. Requests use the existing RAM-token API
client; backend validation errors are displayed without clearing inputs. File,
label and checkbox drafts are owner-scoped and survive reload/offline failure;
training, export, activation and deletion are manual only, without automatic
replay. Training saves an inactive candidate; applying remains a separate action.
Synchronous retraining returns HTTP 200 with the registered candidate; Chairman
Settings uses the HTTP 202 background jobs described below. A success dialog shows
its name, real/synthetic counts, OOF accuracy, macro F1 and nullable real-only
accuracy, explicitly marking it Inactive. Close selects it in the inspector;
Apply This Model Now activates that candidate and refreshes the registry.
Training/export/activation failures show an accessible error dialog with the
backend detail, including structured validation messages and network failures.
Single-category failures include a synthetic-anchor tip and an enable button
that saves the checkbox without submitting training. Inputs/files remain intact.
Retraining validation reports the sole outcome or exact present-category counts
and the five-sample minimum. Missing files/invalid options return descriptive
422 detail; file/body limits return 413 detail without changing upload ceilings.
Focused modal checks use the existing prediction-model Playwright configuration
with `--grep 'retraining (error|success) modal'` and visit only
`/super-admin/settings` (the canonical Chairman settings route).
The inspector shows registry-specific OOF accuracy, macro F1, nullable real-only
accuracy, Brier/log loss/10-bin ECE, source/category counts and Philippine-Time
creation timestamp. Applied models have a green Applied badge and no Delete
control in either list or inspector. Inactive deletion requires the named-model
permanent-removal confirmation; confirmed mutations refresh the registry.
The selected training CSV draft persists in its owner-scoped IndexedDB file
draft; submitted jobs also retain a temporary private CSV as described below.
Returned export content and registry responses remain in RAM. CSV files
contain private pseudonymous microdata despite omitting direct PII.

Focused UI verification uses only
`pnpm.cmd --dir frontend exec playwright test --config playwright/playwright.prediction-model.config.ts`.
This configuration selects only `tests/prediction-model-settings.spec.ts`, with
desktop/mobile projects and a tablet-width Settings check. It mocks API data and
RAM session restoration, visits only `/chairman/settings` and
`/teacher/ml-insights`, and does not establish production JWT acceptance, real
dataset extraction, actual retraining or hosted registry persistence.

With `ML_MODEL_STORAGE=local` (development default),
`backend/ml/artifacts/model_registry.json` is the runtime source for the applied
model, initially `rf_hybrid_1901_5class.joblib`. With `ML_MODEL_STORAGE=supabase`,
the private PostgreSQL `ml_model_registry` singleton is authoritative and new
artifacts live in the private `ML_MODEL_BUCKET` (default `ames-ml-models`).
Registry entries include UTC
creation timestamps, real/synthetic counts, all five category counts, pooled
OOF accuracy, macro/weighted F1, real-only accuracy, per-class results and
numerical calibration scores. Initial calibration scores come from the existing
private hybrid OOF probabilities; the original timestamp is the artifact's file
modification time. Brier score is the mean sum of squared class-probability
errors (range 0–2); ECE uses ten equal-width top-confidence bins. Real-only
accuracy is null for datasets with no real rows. These are research measurements,
not external validation or clinical confidence.

Staff (`admin` / `super-admin`) may use `GET /api/ml/models`, multipart
`POST /api/ml/models/retrain` (`file`, optional `model_name`, boolean
`include_synthetic_anchor`, default true), `POST /api/ml/models/{model_id}/activate`
and `DELETE /api/ml/models/{model_id}`. Retraining accepts UTF-8 `.csv` uploads
up to 5 MiB, either validated encoder exports or exactly the 18 feature columns,
`post_interpretation` and `source`. Encoder learner identities must be unique;
plain feature CSVs cannot establish cross-row learner identity, so their producer
must provide one row per learner. Training CSVs are temporarily stored privately
under opaque job keys in the existing private model bucket, with SHA-256 verification.
The existing independent 1,500-row norm baseline is appended only when the
synthetic-anchor flag is true and no uploaded row has `source=synthetic`.
Existing synthetic rows are retained even when the flag is false. Validate after
this merge: require at least two represented categories and five rows per present
category, otherwise return 400 recommending the synthetic anchor.

Retraining reuses the existing calibrated RF factory and real2/synthetic1 weights.
Five shuffled target-stratified outer folds (seed42) fit all preprocessing,
boundary weighting and three-fold sigmoid calibration on their training partition.
Every row receives one held-out prediction; metrics precede the independent
final all-row fit. No tuning or accuracy gate is added. Candidates with two to
four categories list absent categories as unsupported and return zero probability
for them, preserving the five-field probability response contract. Preserve the
estimator's probability-key order and append absent categories with zeros. New
artifacts use exclusive timestamp/UUID filenames and enter the registry inactive. The
offline hybrid trainer now refuses to overwrite its existing fixed artifact;
use the retraining endpoint for candidates.

Activation validates the candidate, atomically changes the registry and calls
`reload_active_model()` immediately. Every default inference lookup resolves
the registry, including across local worker processes; explicit artifact paths
remain available for tests/offline callers. Local registry writes use process/thread
locking and atomic replacement; Supabase registry writes use a PostgreSQL row lock
and transaction across workers. Failed validation preserves the active entry.
Delete removes an inactive entry and its artifact only; deleting the applied
model returns 400, `Cannot delete the currently applied model`. Other retained
legacy/research artifacts and metrics/plot endpoints remain unchanged; those
endpoints continue to describe the original hybrid evaluation, while `/models`
provides candidate-specific metrics. Do not interpret old plots as new-model
diagnostics.

Production model mutations require `ML_MODEL_STORAGE=supabase`; local mode is
read-only in production to prevent saving candidates to ephemeral Render files.
The existing server-only `SUPABASE_STORAGE_URL` and
`SUPABASE_STORAGE_SERVICE_KEY` also authorize model storage. Provision a separate
private `ames-ml-models` bucket with no client policies and a 50 MiB file limit;
never expose its service key or accept uploaded joblib files. Only the CSV trainer
creates candidates. Upload immutable unique objects before registering their
SHA-256 hashes. A successful registry commit is required before reporting training
success. Failed/uncertain commits retain uploaded objects rather than risk deleting
a committed model; reconcile unreferenced objects manually.

Explicit migration `023_ml_model_registry` creates only `ml_model_registry` and
its ledger entry, seeds the current bundled registry/checksums once, and revokes
public/anon/authenticated table access with RLS and no public policies. Its ORM
metadata is separate from school tables, so school backups/restores do not
include or reset models. Retain a protected backup, pause model mutations, then
run from the repository root with the intended database configured:

```powershell
uv run --no-project --python .venv312 python -m backend.migrations.ml_model_registry --check
uv run --no-project --python .venv312 python -m backend.migrations.ml_model_registry --apply
uv run --no-project --python .venv312 python -m backend.migrations.ml_model_registry --check
```

Enable `ML_MODEL_STORAGE=supabase` / `ML_MODEL_BUCKET=ames-ml-models` on the
approved Render service and deploy the matching backend. Startup only checks 023
when Supabase model storage is selected; an unavailable model registry leaves
ordinary school workflows available and model operations return sanitized 503s.
No startup provisioning or fallback to local model mutations is permitted.
The original model stays bundled; checksum-verified candidates download into a
private OS temporary cache outside web assets. Cache loss/restarts do not change
the database's applied selection. Remote activation remains explicit and active
deletion remains forbidden. Inactive deletion commits a durable cleanup intent;
object-store failures retain that intent without restoring the deleted entry.
Retry cleanup after recovery using:

```powershell
uv run --no-project --python .venv312 python -c "from backend.ml.model_registry import retry_pending_deletions; retry_pending_deletions()"
```

Keep independent protected copies of registry state and referenced model objects;
school-data backups intentionally do not recover them. No Render upgrade is
required; Supabase free storage/egress limits still apply. Temporary training CSVs
are deleted on terminal completion, with durable cleanup retry after storage outages.
Focused checks live in `backend/tests/test_ml_model_registry.py`,
`backend/tests/test_ml_model_storage.py` and `backend/tests/test_ml_registry_migration.py`;
they use temporary registries/artifacts, disposable loopback database schemas and
small real calibrated RFs, never production mutations or school-data retraining.

### Background training jobs (migration 024)

`POST /api/ml/models/retrain` keeps its synchronous HTTP 200 candidate response.
The optional query `background=true` validates the CSV/options, persists the private
upload and returns HTTP 202 with `TrainingJobResponse` before fitting. Both modes
share one database-enforced active job service-wide; competing submissions return
409. Existing 400/413/422 upload/category/option explanations are preserved.
No training, activation or failed submission is automatically replayed.

`ml_training_jobs` stores owner user ID, lifecycle state, stage, integer percentage,
UTC creation/start/finish/heartbeat timestamps, inactive result model ID, safe error,
validated options and temporary CSV key/checksum. It uses the separate runtime
metadata, outside school backup/restore tables. Migration 024 enables RLS and
revokes public/anon/authenticated access without adding client policies. No CSV
bytes, object keys, checksums, options or owner IDs are returned by job endpoints.
Authenticated staff can read only their own latest job at
`GET /api/ml/models/training-jobs/current`, or their own explicit `{job_id}`;
responses are `Cache-Control: no-store`. Other owners' IDs return 404.

Run a separate worker with:

```powershell
uv run --no-project --python .venv312 python -m backend.ml.training_worker
```

API startup checks 024 without applying it and starts an in-process daemon
fallback. A PostgreSQL session advisory lock suppresses daemon claims while a
standalone worker runs. Use a direct/session-pooled PostgreSQL connection, not
transaction pooling, for that worker lease. Queued jobs survive API restarts.
Heartbeats run every 15 seconds independently of fitting; a gap over five minutes
fences the job as interrupted. Stale workers cannot publish a candidate. Production
registration and job success commit in the same transaction under the job and
registry locks. Interrupted/failed jobs require a new manual submission. CSV
deletion failures retain cleanup intents; either worker retries them automatically.
The private model bucket must permit CSV MIME uploads as well as model artifacts;
it must remain private without client policies. No public/signed CSV URLs exist.

Progress follows completed work: 0 queued, 5 validated, 17/29/41/53/65 outer folds
1–5, 70 metrics, 95 final fit, 99 artifact uploaded, 100 registered inactive.
The final registration transaction may make 99 too brief to observe. The existing
400 trees, feature engineering, five outer folds, seed 42, real2/synthetic1 weights
and three-fold sigmoid calibration are unchanged.

Chairman Settings submits background jobs with the existing RAM API client and
standard short request timeout; no 600,000 ms training request remains. It recovers
active/completed jobs on mount, polls current status every five seconds only while
visible and online, and shows determinate progress, stage and elapsed minutes.
Offline/network failures show “Progress unavailable; reconnect to check” and do
not fail or replay a job. Durable form/file drafts remain intact. Recovered inactive
candidates use the existing success dialog and require explicit manual activation.

Before deployment, retain a protected database backup and pause model submissions
and workers. With the intended database configured, review and explicitly execute:

```powershell
uv run --no-project --python .venv312 python -m backend.migrations.ml_training_jobs --check
uv run --no-project --python .venv312 python -m backend.migrations.ml_training_jobs --apply
uv run --no-project --python .venv312 python -m backend.migrations.ml_training_jobs --check
```

Fresh bootstrap includes 024. No hosted upgrade is established by source or
disposable-schema tests. Focused verification uses `test_ml_model_registry.py`,
`test_ml_training_jobs.py`, `test_ml_model_storage.py`, the prediction-model browser
configuration/spec, and both frontend app/node TypeScript projects. Browser API
mocks do not establish hosted worker availability or real long-running training.

### Configurable read-only dataset encoder

`backend/ml/dataset_encoder.py` scans existing tables without flush/commit. Staff
(`admin` / `super-admin`) may call `GET /api/ml/dataset/preview` with boolean
`include_historical_401` and `include_synthetic_1500` query flags (both default
true). `POST /api/ml/dataset/export-updated` accepts the same flags as JSON or
form fields; multipart `base_csv` optionally supplies a previous encoder export.
It returns `summary`, `filename=ames_eccd_training_dataset.csv` and `csv_content`,
with no-store caching. No schema upgrade, dataset persistence, fitting or artifact
replacement occurs during requests.

New DB rows require all 109 official positions (domain IDs 1–7, sequence within
each official capacity) saved in both PRE and POST, an explicit teacher date for
each period, PRE before POST, and exact 37–71-month ages/direct JSON score entries
for both periods. Supplementary items/domains, virtual carry-forward, pending or
declined home observations and unconfirmed historical parent marks cannot fill
missing answers. Matching accepted home reviews can contribute saved marks;
they never supply teacher testing dates. Invalid/incomplete learners are counted
once. Archived completed learners remain eligible. Missing household values are
preserved, with the existing prediction demographic mapping shared by the encoder.

CSV columns are only `record_id`, `learner_hash`, the exact ordered 18 `FEATURES`,
`post_interpretation` (five exact short labels) and `source` (real/synthetic).
DB hashes use SHA-256 of a versioned prefix plus the audit's normalized
surname-first full name, matching current workbook naming; LRNs are never used.
The existing `learner_hash` column also accepts fixed `student_1` through
`student_401` historical labels and `synthetic_1` through `synthetic_1500` labels.
These labels are identifiers only and never model features. Legacy hashed
exports remain readable; known legacy synthetic hashes normalize to fixed labels.
`record_id` additionally hashes the learner hash with a versioned origin
(historical, DB-origin real or synthetic), distinguishing prior-export origins
without exposing identities; `learner_hash` remains the cross-source dedup key.
Same-name identity collisions remain the historical deduplication limitation.
Hashes and feature rows remain learner microdata, with no names, LRNs,
parent names or birthdates. `audit_real_401` additionally writes ignored
`data/real_401_identity_hashes.json`, aligned with and bound to the unchanged
historical CSV checksum. Private archives remain offline on authorized school
storage and need not be provisioned on public cloud servers. The user explicitly
authorized tracking only the immutable `data/hybrid_1901_5class.csv` baseline
(SHA-256 `382eca0a14355b090e6d54a0bb0a5dc0351dbb02c16d5b04d4cc1e4f736465db`).
When the private hash index is absent, read its 401 `source=real` rows in their
fixed original order, preserving all observations and assigning `student_1` to
`student_401`. Report availability true and include 401 historical rows when
selected. The independently generated synthetic anchor uses stable
`synthetic_1` to `synthetic_1500` labels. In fallback mode, name-based deduplication
applies only among DB-origin records; no historical identity mapping is inferred,
so a historical learner later enrolled in the DB may appear in both cohorts.
This publication exception is not a certification of anonymity. All other data
files, identity sidecars, raw workbooks and `.local` files remain ignored.
If neither a complete private archive nor the fallback baseline is available,
preview/export return 200 with
`historical_401_available=false`, `historical_real_count=0` and
`historical_401_notice="The historical student archive and frozen 1,901-row baseline are unavailable on this server."`
in the existing summary. This also excludes historical rows in an uploaded base
CSV, while eligible DB and selected synthetic rows remain available. Availability
is checked independently of the source flags, so disabling the option retains the
offline status/notice. Present files still require checksum/schema validation when
selected; inconsistent assets return 503. Available archives report true/null
status/notice. An existing private index still requires the verified private
CSV/audit; corrupt requested private assets or a mismatched baseline checksum
fail with 503, without fallback from corruption. Historical cached out-of-norm observations remain
unchanged. Synthetic rows reuse the independent seed-42 generator (300/category).

Prior encoder CSVs are allowlist/value validated; identity hashes deduplicate
DB and base rows. Fresh selected sources win over matching
base snapshots; the complete historical cohort replaces historical base snapshots
without comparing identities. With the private index present, historical cached
rows still win over matching DB rows. Previous
nonhistorical real rows absent from the current eligible DB cohort are retained
and counted under `new_db_real_count` (DB-origin real rows). Source flags also
filter base rows using the origin-bound record hash, so DB-only base exports
do not require historical assets. Category counts include zero-valued
categories, each origin plus combined real/total counts, missing categories and
a warning for fewer than two represented categories (including all-Average).
Focused tests: `backend/tests/test_dataset_encoder.py` and
`backend/tests/test_hybrid_1901.py` for backend changes; Chairman configuration UI checks use only the scoped spec above.

### Isolated five-category hybrid dataset

`backend/ml/build_hybrid_1901.py` generates
`backend/ml/data/synthetic_1500_5class.csv`, `hybrid_1901_5class.csv` and
`hybrid_1901_5class_audit.json`. Only the frozen hybrid CSV is tracked by explicit
authorization; the synthetic CSV and audit remain ignored. Preserve the hybrid
CSV byte-for-byte; a regenerated variant must not replace the frozen baseline. Run with
`uv run --no-project --python .venv312 python -m backend.ml.build_hybrid_1901`.
The historical `dataset_builder.py` remains the old 29-real/three-class builder;
do not use it to overwrite this dataset. This isolated builder does not train,
deploy or replace runtime artifacts; the current five-class runtime is described below.

| Exact JSON label | Synthetic | Real | Hybrid |
| --- | ---: | ---: | ---: |
| Delay | 300 | 0 | 300 |
| Slight Delay | 300 | 0 | 300 |
| Average | 300 | 401 | 701 |
| Slight Advance | 300 | 0 | 300 |
| Highly Advance | 300 | 0 | 300 |
| Total | 1,500 | 401 | 1,901 |

Seed 42, independent raw-profile simulation: shared readiness plus domain noise,
nonnegative raw-count growth over 3–8 months, then rejection sampling for 300 per
POST category. These are illustrative trajectories, not measured remediation or
population prevalence. No real student is a generation anchor. All synthetic
PRE/POST raw counts respect the seven item capacities and use exact domain and
standard-score entries from `backend/eccd_scoring_data.json`. Profiles whose sums
fall below published standard-score rows are rejected rather than clamped.
Text years.months uses base-12 months: 5.10=70, 5.0=60. Brackets are 37–48,
49–60 and 61–71 months. Attainable maximum sums are 98/92/84 respectively;
Highly Advance POST rows therefore use the youngest bracket, Slight Advance
uses either of the first two. This structurally associates age with outcomes.
The dataset uses exact short JSON labels, matching the current five-class runtime.

The private real CSV is checksum/schema/count verified against
`real_401_audit.json`. Its 401 deduplicated pairs supersede the old 29 for this
dataset. `audit_real_401.py` can rebuild it from the two ZIP/two XLSX corpus when
missing (31 readable workbooks, one invalid). Exact normalized name and the last
complete occurrence define deduplication; ten source conflicts and two shared-LRN
collisions remain limitations. Real CSV observations contain no names, LRNs,
birthdates, IDs or source paths. They remain learner microdata; the authorized
hybrid CSV publication does not establish that these observations are anonymous.
Real scaled/standard scores are preserved, not reverse-engineered into raw data.
POST ages/raw scores are unavailable; handedness and household inputs remain
missing for both sources, never fabricated. PRE ages include 15 outside norms;
the audit also found 170 out-of-norm POST ages and 14 pairs without parseable dates.
All real POST outcomes are Average (86–117), so real delay/advanced sensitivity
cannot be measured with this cohort.

Both sources use the existing 18-column feature names where observed. Future
training must explicitly select PRE-only X, exclude source/is_synthetic and all
POST columns, fit preprocessing on training folds only, and reserve real learners
before tuning. This dataset does not itself establish leakage-free evaluation.
Focused verification: `backend/tests/test_hybrid_1901.py` checks deterministic
generation, all 1,500 rows against the tables, age/category ceilings and the real
adapter checksum/schema contract. All datasets except the explicitly authorized
frozen hybrid CSV, local privacy helpers and raw workbooks remain ignored.
The older `.privacy-audit.local` allowlist/model checks
describe the separate regression work and are not a gate pass for this builder.

### Standalone Random Forest and exact input contract

### Hybrid five-class review artifacts and held-out results

The authorized hybrid training run uses `backend/ml/train_hybrid_1901.py`:
`uv run --no-project --python .venv312 python -m backend.ml.train_hybrid_1901`.
It calls the existing `train_random_forest.make_pipeline()` unchanged: 400-tree
RF, leaf3, max_features0.8, balanced class weights, seed42, n_jobs1; three-fold
shuffled sigmoid calibration, ensemble=False, fold-local preprocessing and
boundary weighting. Source supplies training weights only (real2, synthetic1).
All 18 ordered input fields below are retained at the public boundary, with the
same five household fields pruned internally. Missing handedness stays missing;
categorical CSV columns are normalized to object dtype for the existing imputer.
The inherited capacity-interval feature transformer converts months/12 to rounded
decimal years for its live-scoring bracket: this differs at some boundaries from
strict text years.months generation. It is intentionally unchanged to satisfy
the exact-main-architecture comparison; it must not be described as a new strict
base12 transformer. Source flags, every POST field and identities stay outside X.

Outer StratifiedKFold(5, shuffle=True, random_state=42) stratifies by combined
POST category and source. Each test fold holds 60 synthetic records per class
and 80 real records (one has81); training sizes1520/1521. Every row is held out
exactly once, including all inner preprocessing/calibration/neighbor-weight fits.
Generation is independent of real learners; no outer-fold hyperparameter search
or accuracy-based publication gate is used. Real pairs are checksum-verified
against the original private401 corpus before evaluation. The final fit on all
1,901 records is separate from these OOF predictions.

| OOF scope | n | Accuracy | Macro precision | Macro recall | Macro F1 | Weighted precision | Weighted recall | Weighted F1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hybrid | 1901 | 0.766439 | 0.743031 | 0.759679 | 0.750454 | 0.769507 | 0.766439 | 0.766887 |
| Real | 401 | 0.962594 | 0.200000 | 0.192519 | 0.196188 | 1.000000 | 0.962594 | 0.980940 |

| Exact label | Hybrid support | Precision | Recall | F1 | Real predicted count |
| --- | --- | --- | --- | --- | --- |
| Delay | 300 | 0.701258 | 0.743333 | 0.721683 | 4 |
| Slight Delay | 300 | 0.546667 | 0.546667 | 0.546667 | 7 |
| Average | 701 | 0.868545 | 0.791726 | 0.828358 | 386 |
| Slight Advance | 300 | 0.743750 | 0.793333 | 0.767742 | 4 |
| Highly Advance | 300 | 0.854938 | 0.923333 | 0.887821 | 0 |

Confusion matrix rows actual and columns predicted, ordered as above:
`[[223,67,10,0,0],[83,164,53,0,0],[12,69,555,59,6],[0,0,21,238,41],[0,0,0,23,277]]`.
Fold accuracies:0.784777,0.784211,0.755263,0.771053,0.736842; mean0.766429,
population SD0.018299. Real accuracy is386/401. All observed real POST outcomes
are Average, so always-Average accuracy is100%; real macro scores include four
zero-support classes (zero_division=0). These results do not estimate real delay
or advanced sensitivity. Simulation balance and norm-driven age associations
are not population prevalence or evidence of remediation efficacy.

Final review artifact: `backend/ml/artifacts/rf_hybrid_1901_5class.joblib`, SHA256
`13102e0fe68a00872da41b5f0a26c03838615a3ad517038917e10cd07383cdf4`.
`evaluation_metrics.json.hybrid_1901` contains this experiment; the
`latest_review_evaluation` pointer identifies it. Existing top-level fields still
describe the historical three-class artifact; runtime metrics use the nested hybrid_1901 section.
Seven regenerated review plots are in `artifacts/plots/hybrid_1901/` (confusion,
per-class metrics, all18 input importance, source distribution, aggregate real
predictions, OOF reliability, fold accuracy). Legacy six plots remain historical evidence. Importance is unnormalized five-repeat training permutation macro-F1
decrease of the complete calibrated pipeline, descriptive only. Pruned fields
and all-missing handedness have zero importance. Detailed local documentation is
`backend/ml/MODEL_DOCUMENTATION.md`; essential guidance stays in these root guides.
Private OOF probabilities/fold assignments stay in ignored
`backend/ml/data/hybrid_1901_oof.csv`. Model metadata records source/data/scoring
hashes, versions and all-row fit count. Focused tests are
`test_hybrid_1901_training.py`, `test_hybrid_1901.py`, `test_ml_pipeline.py`, and
`test_ml_forecast_bounds.py` (35 tests and19 subtests passed).
### Active five-category branch runtime (2026-11-28)

The branch runtime and Teacher ML Insights load
`backend/ml/artifacts/rf_hybrid_1901_5class.joblib` (SHA256
`13102e0fe68a00872da41b5f0a26c03838615a3ad517038917e10cd07383cdf4`).
This activates the existing trusted artifact without retraining or modifying it;
its frozen `review_only` metadata describes its original publication provenance.
The loader validates all 18 inputs, five exact labels, sigmoid calibration and
fitted standalone RF. Restart an already-running API to refresh cached inference.
Student, sandbox and parent responses retain probability percentages, top confidence
and PRE-based guides; parent family/item redactions and permissions remain intact.
Parent web `ParentMlInsights.tsx` and native `AssessmentScreens.tsx` display all
five POST categories as wrapping text badges with category-specific, plain-language
learning guidance. Parent UI does not render probability percentages/charts,
technical interpretation notes, evaluation metrics or staff research notices;
the existing API response shape is unchanged. The parent research notice describes
all five outcomes and the limits of an estimate without historical metric claims.
PRE domain support tiers intentionally remain Delay/Slight Delay/Average and are
separate from the five POST outcomes and official PRE interpretation. Keep parent
eligibility, PRE completion/release gates, manual inference and home activities.
The single focused browser check is `parent five POST categories` in
`tests/parent-assessment.spec.ts`, selected with
`playwright/playwright.parent-assessment.config.ts --project desktop --grep "parent five POST categories"`;
it loops 1280x800, 390x844 and 375x812 on `/parent/ml-insights` using mocked parent
responses and RAM session restoration. Native `tests/ml-insights.test.ts` checks
category/guidance/privacy rendering with mocked hosts; neither proves native
device layout, production authentication or real-model inference.
`GET /api/ml/metrics` is staff-only and projects `hybrid_1901` OOF metrics:
76.64% hybrid (1,901), 96.26% real (401 all Average), 71.40% synthetic (1,500),
per-class precision/recall/F1 and the 5x5 matrix. Real always-Average baseline is
100%; real delay/advanced sensitivity and external validity remain unmeasured.
Seven allowlisted staff-only `/api/ml/plots/{filename}` images come from
`artifacts/plots/hybrid_1901/`; old plot filename aliases resolve to new plots.
Teacher ML Insights displays five category badges/probability segments, batch
category results and the OOF metrics/gallery. This establishes branch behavior,
not deployment. Legacy top-level metrics and old artifacts remain historical.
Focused runtime tests: `test_ml_five_class.py`, `test_ml_forecast_bounds.py`,
`test_ml_api.py` and parent ML gates/redactions in `test_parent_ml.py`.

`rf_full_leaf3` uses 400 trees, minimum leaf size 3, max_features 0.8, balanced
class weights and seed 42, with fold-local preprocessing/weighting and three-fold
sigmoid SupportAwareCalibration. Retained missing inputs use training medians/
modes and unknown-safe encoding. Outside PRE score training support,
probabilities blend toward training priors; this is not measured recovery.

The **18-field API contract** is defined in `backend/ml/common.py` and
`backend/schemas/ml.py`:

| Feature group | Count | Exact inputs |
| --- | --- | --- |
| Seven PRE domain scaled scores | 7 | gm_pre_scaled, fm_pre_scaled, sh_pre_scaled, rl_pre_scaled, el_pre_scaled, cog_pre_scaled, se_pre_scaled |
| PRE composites | 3 | pre_total_scaled, pre_standard_score, pre_delayed_domains_count |
| Age at official PRE date | 1 | age_months_pre (completed months) |
| Child, parent and household demographics | 7 | gender, handedness, mother_education_level, father_education_level, household_occupation_tier, num_siblings, birth_order |

Five household fields (parent education, occupation tier, siblings and birth
order) are excluded before estimator preprocessing; their values and missingness
do not influence the estimator. IDs, names, LRNs, MID/POST measurements and source
labels are excluded. Exact predicted POST labels are Delay, Slight Delay,
Average, Slight Advance and Highly Advance. Deterministic official scoring is unchanged.

### Authorization, readiness and sandbox

Student inference enforces active ownership and all configured PRE answers in
the **seven official domains (IDs 1–7)**, an explicit teacher-confirmed PRE date
and birth date before it. This requires complete official-domain answers and an
official date, not invented teacher dates on every parent row. Custom answers
cannot supply that date or block readiness. Official-domain records alone feed
scores/features; item identifiers for guides are local positions within each
domain. Teacher Predict All orchestrates bounded concurrent individual requests;
there is no batch API or persistent prediction table.

Teacher ML Insights paginates Student Evaluation locally at 10 learners per page,
using the complete authorized `/api/ml/students` response. The default shows all
learners; the Ready PRE only switch filters on the existing `pre_complete` flag,
not prediction-result availability. Apply filtering before pagination, show the
filtered range/count and a specific empty state, and reset to page 1 on filter
changes or roster refresh. Predict All still processes every PRE-ready learner
in the section across all pages. Page/filter changes never run predictions or
clear selected-student drafts/results. The focused non-browser control tests are
`node --test frontend/tests/ml-student-list.test.cjs`.

Parent prediction additionally requires SYNCED/active eligible child access,
`allow_parent_predictions`, PRE readiness and independent
`allow_parent_view_eccd_pre`. Disabled access/unreleased scores return 403;
incomplete PRE returns 400. Readiness reports flags without scores. Parent
responses exclude family inputs/imputation details, checklist marks/item numbers
and teacher-only guide fields. Results are on-demand and not locally persisted
as assessments. Readiness revalidation and stale-sibling guards remain required.

The sandbox accepts raw counts GM13/FM11/SH27/RL5/EL8/C21/SE24 and integer age
**36–71 months**. Official conversion and server-recomputed composites remain
authoritative; compatible scaled-only requests remain supported.
`raw_scores` is not an extra estimator feature. Owner-scoped
`ml_sandbox_raw_v2` drafts survive failures and success; old scaled drafts remain
for reference. Failed predictions await explicit retry, including after reconnect.

`prescriptive_guides.json` supplies PRE-based classroom/home planning activities
independently of the predicted category. Scaled <=6 or explicit DI-KAYA triggers
support; planning tiers are <=3 Delay, 4–6 Slight Delay, >=7 Average. These are not
official developmental scores, diagnoses or evidence of treatment effectiveness.

### Artifact retention and local recovery

Keep the active five-class artifact and seven `plots/hybrid_1901/` images, plus these **18 historical files** at their existing paths under `backend/ml/artifacts/`.
Cleanup must preserve their bytes, model results and research limitations.

| Purpose | Retained paths relative to `backend/ml/artifacts/` |
| --- | --- |
| Current prediction service | `rf_hybrid_1901_5class.joblib`, `prescriptive_guides.json` (retain historical `rf_post_test_model.joblib`) |
| Current evaluation and defense evidence | `evaluation_metrics.json`, `dataset_audit.json`, `MODEL_EVALUATION_REPORT.md`, `real_beneficiary_benchmark.csv`, `real_beneficiary_interventions.json` |
| Current training evidence | `standalone_rf_selection.local`, `standalone_rf_holdout.local` |
| Historical comparison provenance | `hybrid_comparison_metrics.json`, `hybrid_baseline_manifest.json`, `hybrid_baseline_before_standalone_rf.local` |
| Current diagnostic plots (1–3) | `plots/01_confusion_matrix.png`, `plots/02_classification_metrics_f1.png`, `plots/03_feature_importance.png` |
| Current diagnostic plots (4–6) | `plots/04_class_distribution_70_30.png`, `plots/05_real_beneficiary_pre_vs_post_comparison.png`, `plots/06_probability_reliability.png` |

The historical comparison trio remains required provenance: the current trainer
reads the comparison metrics, the current evaluation records their checksum,
and acceptance checks read the baseline manifest. These files describe the
previous hybrid, not the active standalone RF.

The 83 obsolete snapshot/model/experiment/probe files are preserved in the
ZIP-format recovery archive `backend/ml/obsolete-artifacts-2026-11-18.local`,
outside the active artifacts directory. Its internal `SHA256_MANIFEST.json`
records original relative paths, sizes and SHA-256 hashes, plus the retained-file
hashes. Recovery paths are relative to `backend/ml/artifacts/`. Keep this archive
and `md files/ML_ARTIFACT_CLEANUP_PLAN.md` ignored and outside Git; never force-add
them. Preserve an existing archive rather than overwriting it. Local/private
research files are not supplied by a fresh clone.

Before any further cleanup, trace current source/test references, verify every
archived member against its original SHA-256 before removing any originals, and
verify all 18 retained files remain byte-for-byte unchanged afterward. Use exact
resolved paths inside the intended directory, reject links/path escapes, and
preserve uncertain/new files and unrelated workspace edits. Keep `backend/ml/data/`,
original research inputs, ML source, scoring tables and tests. Cleanup never
retrains, regenerates datasets, replaces artifacts or changes runtime paths.

### Tracked diagnostic assets and research limits

The active branch uses `rf_hybrid_1901_5class.joblib` and seven PNGs under
`plots/hybrid_1901/` (01 confusion matrix, 02 classification metrics,
03 feature importance, 04 class distribution, 05 real held-out predictions,
06 probability reliability, 07 CV accuracy). The release must include these
allowlisted artifacts. The following six PNGs remain historical evidence under
`backend/ml/artifacts/plots/`:

- `01_confusion_matrix.png`
- `02_classification_metrics_f1.png`
- `03_feature_importance.png`
- `04_class_distribution_70_30.png`
- `05_real_beneficiary_pre_vs_post_comparison.png`
- `06_probability_reliability.png`

Normal checkouts carry these approved assets. Other research outputs/datasets
retain their ignore rules. `GET /api/ml/plots/{filename}` serves only the
allowlist to teacher/Chairman sessions with `no-store`; legacy names resolve
to corresponding hybrid PNGs. Requests never generate plots or train. Parents
have no gallery; missing/unknown assets return sanitized 404s.

Historical three-class RF evaluation, **not the active branch model**: mixed
holdout 423/459 (92.1569%), macro F1 92.1690%; real holdout 3/8 (37.5%); mixed
training CV accuracy 88.5981%; shared-anchor student-excluded real 9/29; separate
exploratory real-fold evaluation 13/29. All 29 real POST labels are Average and
informed development/generator anchors; always-Average is 29/29. Synthetic
balance is not population prevalence. Independent real-world validity, real
delay sensitivity, clinical confidence and intervention effectiveness are not
established. Former >=90% metric gates and selected probability bands are
diagnostics, not current publication requirements. Preserve portal disclosures.

### Verification commands and tracked inventory

Routine verification must run only specific test files/cases directly connected
to the changes: pytest specific paths and/or `-k`, and Playwright explicit specs
and/or `--grep` with an existing config. Never run the full `backend/tests`
directory or full Playwright suites unless the user explicitly requests a full
regression/pre-release pass. This saves time and token usage. Run relevant checks
from the repository root (home-observation example below):

```powershell
uv run --no-project --python .venv312 python -m pytest backend/tests/test_parent_home_review.py -q
pnpm.cmd --dir frontend exec tsc --noEmit -p tsconfig.app.json
pnpm.cmd --dir frontend exec tsc --noEmit -p tsconfig.node.json
pnpm.cmd --dir frontend run lint
pnpm.cmd --dir frontend run build
git diff --check
```

Do not collect pytest from the repository root; archived modules can collide.
The frontend root tsconfig only references projects; plain `tsc --noEmit`
does not check them. Use explicit browser configurations: there is no
`frontend/playwright.config.ts`. Configurations live in `frontend/playwright/`;
specs and helpers remain in `frontend/tests/`. Paths below are relative to
`frontend/`. Always pass the chosen configuration with `--config playwright/<file>`.
Keep test output under `frontend/test-results/`, frontend servers rooted at
`frontend/`, and disposable backend servers rooted at the repository root.
There are **15 tracked configurations** selecting **23 distinct specs**; some
configurations share specs. This is an inventory, not an executed test count.

| Configuration | Spec | UI origin | Test API | Server management |
| --- | --- | --- | --- | --- |
| `playwright/playwright.audit.config.ts` | `audit-logs.spec.ts` | http://127.0.0.1:5185 | 8773 | Starts disposable API and Vite; desktop/tablet/mobile |
| `playwright/playwright.teacher-management.config.ts` | `teacher-management.spec.ts` | http://127.0.0.1:5184 | 8772 | Starts disposable API and Vite; desktop/mobile |
| `playwright/playwright.parent-ml.config.ts` | `parent-ml.spec.ts` | http://127.0.0.1:5183 | 8771 | Starts disposable API and Vite; spec sets desktop/mobile sizes |
| `playwright/playwright.ml-sandbox.config.ts` | `ml-sandbox.spec.ts` | http://127.0.0.1:5186 | 8774 | Starts disposable API and Vite; desktop/mobile |
| `playwright/playwright.terms-privacy.config.ts` | `terms-privacy.spec.ts` | http://127.0.0.1:5188 | 8775 | Starts disposable API and Vite; desktop/tablet/mobile |
| `playwright/playwright.ml-insights.config.ts` | `ml-insights.spec.ts` | http://localhost:5173 | 8769, started separately | Starts/reuses Vite only; Desktop Chrome project, spec adjusts viewport |
| `playwright/playwright.parent-sync.config.ts` | `parent-sync.spec.ts`, `parent-profile.spec.ts`, `teacher-import.spec.ts`, `offline-scope.spec.ts`, `offline-settings.spec.ts`, `eccd-question-order.spec.ts` | http://127.0.0.1:5190 | Mocked API | Starts Vite; desktop/mobile, no school database |
| `playwright/playwright.auth-security.config.ts` | `auth-security.spec.ts`, `terms-privacy.spec.ts`, `refresh-auth.spec.ts` | http://127.0.0.1:5188 | 8775 | Starts disposable auth-security API and Vite; desktop/mobile |
| `playwright/playwright.messaging.config.ts` | `messaging.spec.ts` | http://127.0.0.1:5191 | 8768 | Starts disposable API and Vite; desktop/mobile |
| `playwright/playwright.performance.config.ts` | `performance.spec.ts` | http://127.0.0.1:5190 | Mocked API | Starts Vite preview of an existing production build; desktop/mobile |
| `playwright/playwright.parent-assessment.config.ts` | `parent-assessment.spec.ts`, `teacher-eccd-assessment.spec.ts`, `auth-download.spec.ts` | http://127.0.0.1:5192 | Mocked API | Starts/reuses Vite; desktop/tablet/mobile |
| `playwright/playwright.eccd-exports.config.ts` | `teacher-eccd-exports.spec.ts` | http://127.0.0.1:5191 | Mocked API | Starts Vite; desktop/tablet/mobile |
| `playwright/playwright.pdf-exports.config.ts` | `pdf-exports.spec.ts` | http://127.0.0.1:5195 | 8776, synthetic SQLite | Starts isolated export API and Vite; Chromium desktop; real export/auth checks, mocked unrelated UI data |
| `playwright/playwright.teacher-dashboard.config.ts` | `teacher-dashboard.spec.ts` | http://127.0.0.1:5194 | Mocked API | Starts/reuses Vite; desktop/laptop/tablet/small-tablet/mobile |
| `playwright/playwright.chairman-dashboard.config.ts` | `chairman-dashboard.spec.ts` | http://127.0.0.1:5193 | Mocked API | Starts/reuses Vite; desktop/laptop/tablet/small-tablet/mobile |

Run configurations separately when ports overlap, including messaging/exports
on 5191. Most real-API suites start disposable API/Vite servers; `ml-insights`
needs its API started separately. Example:

```powershell
pnpm.cmd --dir frontend exec playwright test --config playwright/playwright.parent-assessment.config.ts tests/parent-assessment.spec.ts --grep "home card|throttling"
```

The parent-sync suite uses `tests/helpers/session.ts` to mock session restoration
through `/api/auth/refresh`; register it after broad API routes. Seed only durable
drafts in browser storage. Replay isolation tests set sessions through the API
module's RAM session functions. A fully offline reload waits for session
restoration while retaining drafts; reconnect restores the session before teacher
ECCD replay. Parent forms and Excel uploads still require manual submission.

Database-backed fixtures require configured PostgreSQL and isolated schemas;
inspect isolation before execution. Never deploy `backend/tests/serve_phase3.py`
or aim reset helpers at school data. Mocked browser checks do not establish real
database persistence. SMTP diagnostic scripts can send real mail and are not
ordinary read-only checks.

`backend/tests/test_ml_model.py` and reproduction resources may exist only as
ignored local files. Do not promise clean-clone reproduction of those checks or
retrain/regenerate datasets as documentation verification. Ignored screenshots,
reports and private workbooks are not portable repository memory.

This documentation pass used source inspection and file/hash inventories;
application tests, builds, migrations and model evaluation were not rerun.
Keep dated outcomes in history. Future behavior changes must update matching
current guidance and AGENTS operational rules, record remaining work/checks
honestly and keep delivery narratives out of this current guide.
