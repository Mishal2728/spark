# Spark

Spark is a community-driven **product discovery, early testing, and structured validation platform** that connects makers and creators with real users. One account supports both public participation and a dedicated Creator Studio workspace.

## Why Spark Exists (Purpose)

Makers often build products without knowing whether they solve a real problem, are easy to understand, or are worth using regularly. Meanwhile, everyday users struggle to find practical new products, influence what gets built, or share real-world problems with builders who can solve them. Spark bridges that gap in one focused place — replacing scattered surveys, noisy launch feeds, and disconnected chat threads with honest testing requests, structured feedback, and direct conversations.

## What Spark Is Used For

- **Product discovery** — Browse and search products across 12 categories (`AI tools`, `Business`, `Creative projects`, `Developer tools`, `Education`, `Health and wellbeing`, `Home and everyday life`, `Physical products`, `Productivity`, `Services`, `Community`, and `Other`) from idea and prototype stages through beta, launch, and completion.
- **Early testing & validation** — Creators publish concrete testing requests and availability states (`Available`, `By invitation`, `Coming soon`, `Unavailable`) so real users can try products and submit structured validation responses.
- **Community problem discovery** — Anyone can post a real-world problem (context, who it affects, current limitations, expected features, desired outcome) so creators can validate demand before building.
- **Direct creator collaboration & deal flow** — Built-in private messaging supports product questions plus opt-in inquiries for collaboration, acquisition/purchase, licensing, partnerships, and asset or ownership transfers.

## Key Features & Advantages (Pluses)

- **Dual-mode single account** — Switch cleanly between **My activity** (member/tester view) and **My products** (Creator Studio) from one account.
- **Full product lifecycle & media** — Save drafts, publish listings with problem/solution/audience/features/tags, upload logo, cover, and screenshot galleries, post changelog/progress updates, and archive or delete listings cleanly.
- **Two-step structured validation feedback** — Usefulness and written reflection stay public, while deeper validation metrics (solves problem, ease of understanding, satisfaction, regular use, recommendation, completed-version interest, purchase interest, missing features, and issues) stay available to the respondent and creator.
- **Honest validation analytics** — Creator stats report real views, unique visitors, likes, saves, followers, expressed interest, self-reported testers, rating averages with exact response counts/denominators, and contribution totals — no inflated vanity scores.
- **Product community hub** — Dedicated tabs for Feedback, Reviews (1–5 rating, one per author), Suggestions (improvement, feature request, bug report, UX) with community voting and creator status tracking (`Submitted` → `Under review` → `Accepted` → `Planned` → `In progress` → `Implemented` / `Declined`), threaded Discussions, and Updates.
- **Community Problems board** — React with `Support`, `I have this problem`, `Interested in a solution`, and (for creators) `I want to solve this`; submit Solution proposals, Progress updates, or Testing invitations linked to real products; and discuss in nested threads (up to 3 levels deep).
- **Private inbox & notifications** — Context-preserving conversations between participants (even if a listing is later deleted) and unread notifications for feedback, suggestions, status changes, replies, and messages.
- **Personal library & profiles** — Like, save, follow products or creators, express interest, mark products as tried, customize category interests, manage active sessions, and review personal activity in one dashboard.
- **Safety, privacy & moderation** — User blocking (filters content and interactions both ways), multi-target reporting (products, users, reviews, feedback, suggestions, discussions, replies, problems, proposals, comments, messages), staff moderation queue and Django admin controls, rate limiting, CSRF protection, HttpOnly/SameSite cookies, and encrypted Firebase refresh tokens.
- **Accessible, responsive UI** — Light (default white) and dark (black) theme switch, Bricolage Grotesque & Atkinson typography, custom inline SVG illustrations, progressive GSAP/ScrollTrigger motion (respects reduced motion), and 114 distinct URLs/states audited across 320px–1920px viewports in Chrome and WebKit with automated WCAG 2.0/2.1 A/AA checks (see [UI audit](UI-AUDIT.md)).
- **Versioned REST API (`/api/v1/`)** — Shares the same Django database, permissions, validation, and services as the web app, authenticated via Bearer tokens for future mobile or web clients.
- **Clean hybrid architecture** — Firebase Email/Password handles authentication and Firestore (`sparkProfiles/{uid}`) stores private profile settings (display name, bio, theme, onboarding state), while Django + SQLite keep handles, permissions, sessions, and all community records under strict server-side control.

## How Users Benefit

- **For Everyday Users & Testers** — Discover useful products early, save and follow favorites, influence product roadmaps by voting on suggestions and sharing real issues, voice problems that need solving, and connect directly with makers.
- **For Creators & Makers** — Validate ideas before over-building, recruit real testers with clear prompts, get honest structured feedback with real response denominators, manage feature requests and release updates in one hub, and open optional channels for collaborators, partners, licensing, or acquisition.
- **For Teams, Collaborators & Buyers** — Find validated products, open-source tools, and underserved community problems in one place, and initiate private inquiries directly inside the platform.

## Tech Stack

- **Backend:** Python 3.11+, Django 5.2, SQLite (local data directory via `SPARK_DATA_DIR`), Pillow for uploads, Cryptography (Fernet) for encrypted Firebase refresh tokens
- **Identity & Profile Sync:** Firebase Authentication (Email/Password REST API) + Cloud Firestore (`sparkProfiles/{uid}` with strict owner-only security rules)
- **Frontend:** Django templates, shared CSS design tokens (`static/tokens.css`), vanilla JS, inline SVG art, local GSAP 3.13.0 + ScrollTrigger
- **API:** JSON REST API under `/api/v1/` with Bearer token authentication
- **Quality & Safety:** Django test suite, Firebase emulator integration tests (`demo-spark`), Playwright/axe-core browser audit (`qa/browser_audit.py`)

## Run locally

Use Python 3.11 or newer. From this directory, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

On Windows, activate with `.venv\Scripts\activate`. Open [Spark locally](http://127.0.0.1:8000/). The app uses Django, SQLite and local uploads. Firebase handles email sign-in and private account profiles. Configure the registered web app before running the server. Optional links added by creators open the listed external products.

The first migration includes product categories. Accounts, products, reviews and engagement start empty. Spark stores the database, uploads and development session secret under `data/`. Set `SPARK_DATA_DIR` to an absolute directory to use a different local data directory. Back up the entire directory to preserve the database and its uploaded images together.

## Firebase

Registered app **Spark Web** in `spark-9484c`. Firestore Standard runs in Mumbai
(`asia-south1`, default database). The Django server uses the Firebase Auth
REST endpoints with the web app configuration. Firestore calls carry the signed-in
user’s ID token. No admin key is needed. Use HTTPS outside localhost.

For a new checkout, run these commands after installing Python dependencies.
Use the configured data directory instead of `data` if you set SPARK_DATA_DIR.

```sh
npx -y firebase-tools@latest login
mkdir -p data
npx -y firebase-tools@latest apps:sdkconfig WEB 1:464573890567:web:7d9e078bcbe11abc3ceaa2 --project spark-9484c --json | python -c 'import json,sys,pathlib; cfg=json.load(sys.stdin)["result"]["sdkConfig"]; pathlib.Path("data/firebase-web.json").write_text(json.dumps(cfg))'
```

Debug mode without a config uses local accounts. Production requires the file.
Keep the Django secret stable and private. It protects stored Firebase refresh
tokens. Rotate it if compromised and have users sign in again.

Firebase Auth stores the email/password identity. The UID links to a Django
user with an unusable local password. Old accounts keep their own credentials.
Never merge accounts on a matching email or handle. Firestore stores display
name, bio, theme and onboarding state in `sparkProfiles/{uid}`. Spark refreshes
its local copy at sign-in and writes profile edits to Firestore. Display name
and bio are shown publicly by Django. Handles, interest links, permissions,
sessions and community records stay in SQL. Use Spark’s settings for password
changes and account deletion. Remote console changes do not immediately
invalidate independent Django sessions or API tokens.

Run `python manage.py test` for local regressions. For the integration suite
start `firebase emulators:start --only auth,firestore --project demo-spark`
in one terminal, then run
`SPARK_FIREBASE_EMULATORS=1 python manage.py test accounts.test_firebase`
in another. Tests use isolated SQL data. Recheck the prototype rules with
`npx -y firebase-tools@latest deploy --only firestore:rules --dry-run --project spark-9484c`
before deploying any changes.

## Use Spark

- Browse Discover and Problems before signing in. Create an account to save, follow, vote, post and message.
- Open the account menu and choose **Become a creator** to set up a creator profile. From Creator studio, create a draft, add a description and category, and publish it with a concrete testing request.
- Use a separate account to try a product and answer the two-step feedback form. Usefulness and written reflection are public. Additional validation answers are available to the respondent and creator. The creator sees actual response counts and self-reported testing participation in the product’s validation results.
- Enable the appropriate inquiry options on a product to receive collaboration, purchase, licensing, partnership or asset inquiries. Messages stay between participants.

## API for future clients

The website and `/api/v1/` use the same Django database, permissions, form validation and domain services. List responses include `items`, `page`, `pages` and `total`. JSON successes wrap the result in `data`. Errors include `error.code`, `error.message`, and field details when applicable.

```sh
curl http://127.0.0.1:8000/api/v1/products/
```

Send JSON with `email`, `username` and `password` to `POST /api/v1/auth/register/`. Use `email` and `password` for `POST /api/v1/auth/login/`. Older username-only accounts can still use `username` and `password`. Send the returned token as `Authorization: Bearer <access_token>` on authenticated requests. Store it in the platform's credential store, use HTTPS outside localhost, and replace it with the new token returned after a password change. Browser cookies continue to authenticate only the website.

Paths below are relative to `/api/v1/`. Keep the trailing slash.

| Area | Resources |
| --- | --- |
| Accounts | `auth/logout/`, `account/`, `account/password/`, `account/creator/`, `account/mode/`, `account/preferences/`, `account/sessions/` |
| Profiles and safety | `profiles/{username}/`, its `follow/` and `block/` actions, `account/followed-creators/`, `account/blocked/`, `reports/{kind}/{id}/` |
| Discovery and publishing | `categories/`, `products/`, `products/{slug}/`; product subresources for `archive/`, `updates/`, `media/` and `activities/{kind}/` |
| Feedback | Product subresources `feedback/`, `contributions/` and `analytics/`; thread resources `feedback/{id}/` and `contributions/{id}/` with replies, votes and status as applicable |
| Community | `problems/`, `problems/{id}/` and its reactions, proposals and comments; `conversations/` and `conversations/{id}/messages/` |
| Notifications | `notifications/`, `notifications/{id}/read/`, `notifications/read-all/` |

Use `?q=...` and `?page=...` to search and paginate supported lists. Create a product draft with `POST products/`, or set `publish: true` when the listing has its required fields. Upload an image with multipart fields `kind` and `image` at `products/{slug}/media/`. Reactions and follows use `PUT` to add and `DELETE` to remove. On start, set `SPARK_API_TOKEN_SECONDS` to shorten the default 30-day token lifetime.

## Moderate and test

Create a local administrator by running `python manage.py createsuperuser`. Sign in at [Administration](http://127.0.0.1:8000/admin/). The Report queue shows submitted cases and platform totals. Use Manage reports to resolve, dismiss or hide reported content. Manage categories, listings, creators, account suspensions and community content from the admin sections.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The included server and development configuration are intended for localhost. Django's development server uses a process-local rate limiter. If you configure the application for another environment, set `SPARK_DEBUG=0`, `SPARK_SECRET_KEY` and `SPARK_ALLOWED_HOSTS`. That configuration uses secure cookies and expects HTTPS and separate static file serving.

### Appearance and motion

Spark starts in white, including on devices set to dark mode. The header switch stores a signed-in member’s preference on their profile. Guests get a first-party preference cookie. Legacy `system` values use white on the web. `POST /theme/` accepts `light` or `dark` and requires a CSRF token.

The illustrations are inline SVG. The local copies of GSAP 3.13.0 and ScrollTrigger in `static/vendor` retain their [standard license](https://gsap.com/standard-license) notices. Scroll effects are progressive enhancements. Core navigation, forms and content work without the animation scripts, and reduced motion skips the timelines.

The [UI audit](UI-AUDIT.md) records the shared component rules, browser checks, test coverage and remaining verification limits.
