# PulzTube: Your Personal YouTube Growth and Content Management Assistant

**Course:** CSIT327 (Information Management 2) - Section G7  
**Product Owner:** Joshua Ephraim Raagas  
**Institution:** Cebu Institute of Technology - University (CIT-U)  
**Project Sponsor:** Joemarie Amparo  

---

## 1. Project Overview
PulzTube is a full-stack Django web application designed to help aspiring YouTubers improve their content strategy through structured evaluation, workflow organization, and automated channel growth tracking.

---

## 2. Technology Stack
* **Backend & Frontend:** Full-Stack Django (with Django Templates & Bootstrap 5)
* **Database:** PostgreSQL / Supabase (configured via `.env` with local SQLite fallback for tests/offline dev)
* **External Integration:** YouTube Data API v3 (public channel statistics retrieval with manual fallback)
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

---

## 4. Git Branching Workflow
* `main`: Stable release branch (no direct commits; updated via PR from `develop`).
* `develop`: Integration branch created from `main`.
* `feature/<feature-name>`: Feature branches created from `develop` and merged back via Pull Requests.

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
6. **Start the Development Server:**
   ```powershell
   python manage.py runserver
   ```
