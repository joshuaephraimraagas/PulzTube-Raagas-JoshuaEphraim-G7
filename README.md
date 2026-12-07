# PulzTube: Your Personal YouTube Growth and Content Management Assistant

**Course:** CSIT327 (Information Management 2) - Section G7  
**Name:** Joshua Ephraim Raagas  
**School:** Cebu Institute of Technology - University (CIT-U)  
**Instructor:** Frederick L. Revilleza Jr.

---

## 1. Project Overview
PulzTube is a full-stack Django web application designed to help aspiring YouTubers improve their content strategy through structured evaluation, workflow organization, and automated channel growth tracking.

---

## 2. Technology Stack
* **Backend & Frontend:** Full-Stack Django (with Django Templates & Bootstrap 5)
* **Database:** PostgreSQL / Supabase (configured via `.env` with local SQLite fallback for tests/offline dev)
* **External Integration:** YouTube Data API v3 (public channel statistics retrieval with manual fallback) & Groq AI API (with automatic rate-limit handling and rule-based fallback)
* **Authentication:** Custom User model (`accounts.CustomUser`) with Django built-in password hashing

---

## 3. Implemented Features

### Phase 1: Account Feature (`accounts` & Role-Based Dashboards)
* **Account Registration (`/accounts/signup/`):** Required field checks, valid email format, strict case-insensitive unique email & username validation, matching password confirmation, Django password hashing, and flash feedback messages.
* **Login / Logout (`/accounts/login/`, `/accounts/logout/`):** Custom authentication form with invalid credential errors, session termination on logout, and `LoginRequiredMixin` route protection.
* **Role-Based User Dashboard (`CREATOR` vs. `ADMIN`):**
  * Creators route to `/creator/`; Admins/superusers route to `/admin-panel/`.
  * Cross-role URL access is blocked and redirected with warning/error alerts.
* **User Profile (`/accounts/profile/`, `/accounts/profile/edit/`):** Strictly scoped to `request.user` (view & edit personal info, channel name, handle/ID, niche, strategy notes, contact number, and profile photo).

### Phase 2: Core Vertical Slice — Content Planner, 7-Stage Pipeline & YouTube Stats Sync (`dashboard`)
* **Content Planner CRUD (`/planner/`, `/planner/new/`, `/planner/<id>/`, `/planner/<id>/edit/`, `/planner/<id>/delete/`):**
  * **Create & Edit:** Add and update planned videos with validation (minimum 3-character title, valid stage, required non-past `target_date` for `Scheduled`, non-future `target_date` for `Published`).
  * **Read, Search, Filter & Sort:** Search by title, niche, or description; filter across all 7 production stages; sort by newest, oldest, target date, or title.
  * **Delete:** Confirmation step with flash notification.
  * **Per-Creator Isolation:** Creators can only view, update, and delete their own `ContentItem` records (`ForeignKey` to `CustomUser`).
* **7-Stage Content Status Tracking & Audit Trail (`ContentStatusLog`):**
  * Tracks every video through **Idea → Planning → Recording → Editing → Ready → Scheduled → Published**.
  * Quick stage updates enforce the same business rules and automatically record stage transitions in `ContentStatusLog` (`ForeignKey` to `ContentItem` and `CustomUser`).
* **Role-Based Dashboard Integration:**
  * **Creator Dashboard (`/creator/`):** Displays clickable 7-stage pipeline summary cards, recent planned videos, live YouTube Data API v3 channel stats sync (`@handle` or `UC...` Channel ID via `/creator/sync-stats/`), manual snapshot fallback (`/creator/manual-stats/`), and dated `ChannelStat` history.
  * **Admin Dashboard (`/admin-panel/`):** Displays platform-wide user counts, 7-stage pipeline totals across all creators, and recent creator content activity.

### Phase 3: Increment 3 Hardening (`accounts` & `dashboard`)
* **PD2 Issues Resolved (ISS-01 & ISS-02):**
  * Custom PulzTube-themed password change flow (`/accounts/password_change/`) and password-confirmed self-service account deletion (`/accounts/profile/delete/`) linked from `/accounts/profile/`.
  * Automatic SQLite test-runner fallback in `pulztube/settings.py` so `python manage.py test` works out-of-the-box even when `.env` points to Supabase PostgreSQL.
* **Validation & Error Handling:**
  * Server-side validation on all forms (`CustomUserRegistrationForm`, `UserProfileUpdateForm`, `ContentItemForm`, `QuickStatusUpdateForm`, `YouTubeSyncForm`, `ChannelStatForm`), duplicate title+target-date guard, and custom `403`, `403_csrf`, `404`, and `500` templates controlled via `DEBUG` in `.env`.
* **Security & Data Integrity:**
  * Client-side POST double-submit guard, POST-only state changes (including `/accounts/logout/`), `transaction.atomic()` around multi-step saves/deletes, model-level `MinLengthValidator`/`MinValueValidator` constraints, and database indexes on `ContentItem`.

### Phase 4: Full WBS Completion (All 18 In-Scope Features)
* **Creator Dashboard Charts & Live Widgets (`/creator/`):** Chart.js visualizations for **Channel Growth Over Time**, **Videos per Status**, and **Uploads per Month**, plus live widgets for **AI Recommendations**, **Upcoming Uploads / Overdue Alerts**, **Creator Goals**, and **Progress & Streaks**.
* **AI Evaluation Tools, Idea Generator & Growth Recommendations (`/ai/`):**
  * Powered by Groq AI (`GROQ_API_KEY`) with automatic HTTP 429 / offline rule-based fallback and Pillow image metrics for thumbnails.
  * Covers **Niche Evaluation**, **Content Evaluation**, **Title Evaluation**, **Thumbnail Evaluation**, **Keyword & Tag Recommendations**, **Content Idea Generator** (with one-click add to Content Planner), and **Personalized Growth Recommendations** connected to goals and channel stats.
* **Upload Schedule Manager (`/schedule/`):** Visual monthly content calendar with month navigation and quick-schedule form.
* **Reminders & Notifications (`/reminders/`):** Live overdue task, upcoming upload (7-day), and unfinished content alerts plus custom creator reminders CRUD and navbar alert badge.
* **Goal Setting, Progress Tracking & Content History (`/goals/`, `/progress/`, `/history/`):** Personal creator goals CRUD with auto-completion, consistency streaks & creator milestones, and unified searchable/filterable/sortable Content History with saved AI result deletion.
* **Database Design & Regular Backups (`docs/DATABASE_DESIGN.md`, `python manage.py backup_data`):** Complete 3NF ERD, Data Dictionary, per-creator record isolation, and timestamped JSON backup command.

---

## 4. Git Branching Workflow
* `main`: Stable release branch (no direct commits; updated via PR from `develop`).
* `develop`: Integration branch created from `main`.
* Work branches created from `develop` and merged back via Pull Requests:
  * `fix/<issue>`: Bug fixes (e.g., `fix/pd2-outstanding-issues`)
  * `hardening/<area>`: Hardening work (e.g., `hardening/validation-error-pages`, `hardening/security-data-integrity`)
  * `test/<area>`: Automated test suites and documentation (e.g., `test/core-feature-hardening`)

---

## 5. Local Setup Instructions
1. **Activate virtual environment:**
   ```powershell
   .venv\Scripts\activate
   ```
2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
3. **Configure Environment Variables:**
   * Copy `.env.example` to `.env`:
     ```powershell
     copy .env.example .env
     ```
   * Add your Supabase PostgreSQL connection string and optional YouTube Data API v3 key into `.env`:
     ```env
     DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.[YOUR-PROJECT-REF].supabase.co:5432/postgres
     YOUTUBE_API_KEY=your_youtube_data_api_v3_key
     ```
4. **Run Migrations:**
   ```powershell
   python manage.py migrate
   ```
5. **Run the Automated Test Suite:**
   ```powershell
   python manage.py test
   ```
   *(To run verbose tests per app: `python manage.py test -v 2`. Note: `pulztube/settings.py` automatically uses an isolated in-memory SQLite test database during `manage.py test` so tests run cleanly without altering Supabase production data or requiring `CREATEDB` privileges on Supabase.)*
6. **Start the Development Server:**
   ```powershell
   python manage.py runserver
   ```
