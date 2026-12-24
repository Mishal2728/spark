<p align="center">
  <img src="docs/assets/spark-hero.svg" alt="Spark — Try products. Give feedback. Community-driven product discovery, early testing, and structured validation platform." width="100%">
</p>

<p align="center">
  <a href="https://github.com/Mishal2728/spark/releases/tag/review-v1.0"><img src="https://img.shields.io/badge/Android_Review_APK-v1.0_(Offline)-293dc5?style=for-the-badge&logo=android&logoColor=white" alt="Download Spark Review APK v1.0"></a>
  <a href="https://github.com/Mishal2728/spark/releases/tag/v1.0"><img src="https://img.shields.io/badge/USB_Bridge_APK-v1.0-191a17?style=for-the-badge&logo=android&logoColor=white" alt="Download Spark USB Bridge APK v1.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django 5.2">
  <img src="https://img.shields.io/badge/Firebase-Auth_%26_Firestore-FFCA28?style=for-the-badge&logo=firebase&logoColor=191a17" alt="Firebase Auth and Firestore">
  <img src="https://img.shields.io/badge/UI_Audit-114_States_Passed-1b8755?style=for-the-badge" alt="114 UI states audited">
</p>

<p align="center">
  <strong>Try real products early. Give honest feedback. Build what people actually need.</strong><br>
  <sub>Discover products across 12 categories · Test prototypes &amp; betas · Vote on features · Share real-world problems · Connect directly with makers</sub>
</p>

---

## Try Spark on Android (Download APK)

> **Want to explore Spark right now without setting up a server?**

| Release | Best For | Requirements | Download |
| --- | --- | --- | --- |
| **Spark Review `v1.0`** *(Latest)* | Anyone reviewing Spark's UI & flows | Android 8.0+ only — works **100% offline** with sample data (no Mac, USB, or internet needed) | [Download `Spark-Review.apk` (670 KB)](https://github.com/Mishal2728/spark/releases/download/review-v1.0/Spark-Review.apk) |
| **Spark `v1.0`** *(USB Bridge)* | Developers running Spark locally | Android 8.0+ **plus** Mac + USB cable + `android/Connect Spark.command` | [Download `Spark.apk` (21 KB)](https://github.com/Mishal2728/spark/releases/download/v1.0/Spark.apk) |

---

## What is Spark? (Why It Exists)

Makers often spend weeks building products without knowing whether they actually solve a real problem or feel clear to use. Meanwhile, everyday users struggle to find genuinely useful new tools, influence what gets built, or tell builders about problems worth solving.

**Spark brings both sides together in one focused, honest community** — replacing scattered Google Forms, noisy launch feeds, and disconnected chat threads with clear testing requests, structured validation feedback, and direct conversations.

<p align="center">
  <img src="docs/assets/spark-flow.svg" alt="How Spark Works: Publish and Ask, Discover and Try, Structured Input, Measure and Ship, with Community Problems looping back to fuel the next build." width="100%">
</p>

---

## Who Benefits & How

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>Everyday Users &amp; Testers</h3>
      <ul>
        <li>Discover practical new products early across <strong>12 categories</strong></li>
        <li>Save favorites, track launches, and follow creators you trust</li>
        <li><strong>Shape product roadmaps</strong> by voting on features &amp; reporting bugs</li>
        <li>Post real-world problems you wish someone would solve</li>
        <li>Message makers directly with ideas or questions</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <h3>Makers &amp; Creators</h3>
      <ul>
        <li>Validate ideas <strong>before over-building</strong> with concrete testing prompts</li>
        <li>Collect structured <strong>2-step feedback</strong> — public reflections + private metrics</li>
        <li>See <strong>honest stats</strong> with exact response counts (no fake vanity scores)</li>
        <li>Track feature requests from <em>Submitted</em> → <em>Implemented</em></li>
        <li>Publish progress updates, logos, covers &amp; screenshot galleries</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <h3>Teams, Partners &amp; Buyers</h3>
      <ul>
        <li>Spot validated products, open-source tools, and active community demand</li>
        <li>Browse <strong>Community Problems</strong> backed by real user reactions</li>
        <li>Start opt-in private inquiries for:
          <ul>
            <li>Collaboration &amp; partnerships</li>
            <li>Licensing &amp; acquisitions</li>
            <li>Asset / ownership transfers</li>
          </ul>
        </li>
      </ul>
    </td>
  </tr>
</table>

---

## Dual-Mode Experience & Architecture

<p align="center">
  <img src="docs/assets/spark-modes.svg" alt="One account switches between My Activity and Creator Studio, powered by Firebase Email/Password, Firestore profile settings, Django 5.2 + SQLite core, REST API v1, and safety/moderation tools." width="100%">
</p>

---

## Key Features & Pluses

| Feature | Why It's Great (Plus) |
| --- | --- |
| **Product Discovery (12 Categories)** | Filter products across *AI tools, Business, Creative projects, Developer tools, Education, Health & wellbeing, Home & everyday life, Physical products, Productivity, Services, Community,* and *Other* — from idea/prototype through beta, launched, and completed. |
| **Two-Step Structured Feedback** | Usefulness score and written reflection stay public so everyone learns, while deeper validation metrics (*solves problem, ease of understanding, satisfaction, regular use, recommend, completed-version interest, purchase interest, missing features, issues*) stay private to the respondent and creator. |
| **Honest Validation Analytics** | Real views, unique visitors, likes, saves, followers, expressed interest, self-reported testers, and rating averages shown with exact response denominators (e.g., *4.6/5 from 12 responses*). |
| **Product Community Hub** | Five organized tabs per product: **Feedback**, **Reviews** (1–5 rating, one per author), **Suggestions** (improvement, feature, bug, UX with voting & lifecycle status), **Discussion**, and **Updates**. |
| **Community Problems Board** | Anyone can post a problem with context, affected users, limitations, expected features, and desired outcome. Members react with *Support*, *I have this problem*, *Interested in a solution*, or *I want to solve this* — plus solution proposals, progress updates, testing invitations, and 3-level nested discussions. |
| **Private Inbox & Notifications** | Context-preserving conversations between participants (kept even if a listing is later deleted) and unread notifications for feedback, replies, status updates, and messages. |
| **Safety, Privacy & Moderation** | Two-way user blocking, 11-kind reporting queue, Django admin moderation tools, rate limiting, CSRF protection, HttpOnly/SameSite cookies, and Fernet-encrypted Firebase refresh tokens. |
| **Accessible, Modern UI** | Crisp light (default white) & dark (black) theme switch, Bricolage Grotesque & Atkinson typography, custom inline SVG art, progressive GSAP 3.13.0 + ScrollTrigger motion (respects reduced motion), and **114 distinct URLs/states audited** across 320px–1920px in Chrome & WebKit ([UI audit](UI-AUDIT.md)). |
| **Versioned REST API (`/api/v1/`)** | Same database, permissions, validation, and services as the web app, secured with Bearer tokens for future mobile and desktop clients. |
| **Clean Hybrid Stack** | Firebase Email/Password handles auth and Cloud Firestore (`sparkProfiles/{uid}`) stores private profile settings; Django + SQLite keep handles, permissions, sessions, and all community records strictly under server-side control. |

---

## Tech Stack

- **Backend:** Python 3.11+, Django 5.2, SQLite (`SPARK_DATA_DIR`), Pillow (uploads), Cryptography (Fernet)
- **Identity & Profile Sync:** Firebase Authentication (Email/Password REST API) + Cloud Firestore (`sparkProfiles/{uid}` with strict owner-only rules)
- **Frontend:** Django templates, shared CSS design tokens (`static/tokens.css`), vanilla JS, inline SVG art, local GSAP 3.13.0 + ScrollTrigger
- **API:** JSON REST API under `/api/v1/` with Bearer token authentication
- **Mobile Preview:** Standalone offline Android WebView APK (`android/Spark-Review.apk`) + developer Mac USB bridge APK (`android/Spark.apk`)
- **Testing & QA:** Django test suite, Firebase emulator integration tests (`demo-spark`), Playwright + axe-core browser audit (`qa/browser_audit.py`)

---

## Developer Documentation

<details>
<summary><strong>1. Run locally</strong></summary>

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

</details>

<details>
<summary><strong>2. Firebase setup &amp; architecture</strong></summary>

Registered app **Spark Web** in `spark-9484c`. Firestore Standard runs in Mumbai (`asia-south1`, default database). The Django server uses the Firebase Auth REST endpoints with the web app configuration. Firestore calls carry the signed-in user’s ID token. No admin key is needed. Use HTTPS outside localhost.

For a new checkout, run these commands after installing Python dependencies. Use the configured data directory instead of `data` if you set `SPARK_DATA_DIR`.

```sh
npx -y firebase-tools@latest login
mkdir -p data
npx -y firebase-tools@latest apps:sdkconfig WEB 1:464573890567:web:7d9e078bcbe11abc3ceaa2 --project spark-9484c --json | python -c 'import json,sys,pathlib; cfg=json.load(sys.stdin)["result"]["sdkConfig"]; pathlib.Path("data/firebase-web.json").write_text(json.dumps(cfg))'
```

Debug mode without a config uses local accounts. Production requires the file. Keep the Django secret stable and private. It protects stored Firebase refresh tokens. Rotate it if compromised and have users sign in again.

Firebase Auth stores the email/password identity. The UID links to a Django user with an unusable local password. Old accounts keep their own credentials. Never merge accounts on a matching email or handle. Firestore stores display name, bio, theme and onboarding state in `sparkProfiles/{uid}`. Spark refreshes its local copy at sign-in and writes profile edits to Firestore. Display name and bio are shown publicly by Django. Handles, interest links, permissions, sessions and community records stay in SQL. Use Spark’s settings for password changes and account deletion. Remote console changes do not immediately invalidate independent Django sessions or API tokens.

Run `python manage.py test` for local regressions. For the integration suite start `firebase emulators:start --only auth,firestore --project demo-spark` in one terminal, then run `SPARK_FIREBASE_EMULATORS=1 python manage.py test accounts.test_firebase` in another. Tests use isolated SQL data. Recheck the prototype rules with `npx -y firebase-tools@latest deploy --only firestore:rules --dry-run --project spark-9484c` before deploying any changes.

</details>

<details>
<summary><strong>3. Using Spark (step-by-step)</strong></summary>

- Browse Discover and Problems before signing in. Create an account to save, follow, vote, post and message.
- Open the account menu and choose **Become a creator** to set up a creator profile. From Creator studio, create a draft, add a description and category, and publish it with a concrete testing request.
- Use a separate account to try a product and answer the two-step feedback form. Usefulness and written reflection are public. Additional validation answers are available to the respondent and creator. The creator sees actual response counts and self-reported testing participation in the product’s validation results.
- Enable the appropriate inquiry options on a product to receive collaboration, purchase, licensing, partnership or asset inquiries. Messages stay between participants.

</details>

<details>
<summary><strong>4. REST API (`/api/v1/`)</strong></summary>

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

</details>

<details>
<summary><strong>5. Moderate, test &amp; appearance notes</strong></summary>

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

</details>
