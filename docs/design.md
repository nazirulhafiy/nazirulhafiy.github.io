# Design guide

## Design intent

The site should feel like a precise, quiet professional notebook: minimal, readable, deliberate, and confident. It should not feel like a generic startup landing page or a dense resume template.

The current public design is closer to editorial documentation than marketing collateral.

## Visual language

- Monochrome palette with soft surfaces and subtle borders.
- Self-hosted Roboto Mono for the interface (`--mono`). Article decks and article bodies use the system sans stack (`--sans`).
- Narrow content measure for readability.
- Generous vertical spacing.
- Dashed underlines and light hover movement as the main interaction language.
- Light-only presentation. The site does not follow `prefers-color-scheme: dark` and has no theme toggle.

## Interaction motion

Portfolio **hover / press** polish is CSS-only (no JavaScript). It is separate from the one-shot load entrance (see Hero / Contact below). Shared tokens in `styles.css`:

| Token | Value | Role |
| --- | --- | --- |
| `--ease-out` | `cubic-bezier(0.23, 1, 0.32, 1)` | Strong ease-out for UI feedback |
| `--duration-ui` | `160ms` | Color / border / background transitions |
| `--duration-press` | `140ms` | Transform / press feedback |
| `--ease-load` | `ease-out` | Evil Rabbit load easing (direct recipe) |
| `--duration-load` | `500ms` | Load entrance duration (Evil Rabbit direct) |
| `--load-rise` | `10px` | Load entrance `translateY` distance |

Rules:

- Transition only the properties that change (never `transition: all`).
- Hover **transforms** (lift / nudge) are gated behind `@media (hover: hover) and (pointer: fine)` so touch devices do not stick mid-lift. Color and underline hover can stay outside that query.
- Pressable bars and similar links (`.contact-bar`, `.inline-links a`, `.section-index-link`, `.project`, writing title links) use `:active { transform: scale(0.97) }` with the press duration.
- Under `prefers-reduced-motion: reduce`, drop interaction transforms (hover lift, press scale, focus nudge) while keeping near-instant color/underline changes via the global short `transition-duration`. The same reduce block also disables load entrances.

## Layout system

- Shared page width is controlled by `--page` in `styles.css`.
- Horizontal padding is controlled by `--gutter`.
- The homepage hero uses a two-column layout on wider screens and stacks on small screens. The homepage has no site header.
- Experience, writing, and article pages share a header: site name plus a primary nav (Experience, Writing, Experiments). At `38rem` and below the nav becomes a CSS checkbox menu. There is no menu script.
- The custom GitHub Pages 404 page (`404.html`) uses that same header and footer, with absolute `/…` asset and nav paths so styles and links still resolve when Pages serves the file under a nested missing URL.
- The contact microsite (`/contact/`) has no site header. It uses a centred portrait, one bio paragraph, stacked rounded-rectangular bars (left square thumbnail + centred title), and a single Projects list that includes public experiment domains plus polah.app play links. It borrows link-hub bar geometry, not third-party branding, and does not change homepage or shared nav on other pages.
- The site visits page (`/dashboard/`) omits the site header (like `/contact/`), keeps the shared footer, and uses portfolio tokens. Title plus one meta line (`Last updated: <D Mon YYYY, h:mm AM/PM>.` from `data.json` `generatedAt`), then cards in a responsive grid: site name as a normal dashed text link that opens in a new tab (`target="_blank"` with `rel="noopener noreferrer"`; visually hidden “(opens in a new tab)” for screen readers), a borderless Period / Visits / Views stats table (Yesterday, Last 7 days, Last 30 days, All time), inline SVG 30-day sparkline (visits). Back home stays same-tab. Page-specific rules in `dashboard/dashboard.css`; behaviour in `dashboard/dashboard.js` (fetch `data.json` only).
- Secondary pages use a centered article-style column.
- Sections are separated by thin borders and clear headings.

When adding new sections, prefer the existing patterns:

- `.section`
- `.section-heading`
- `.writing-list`
- `.post`
- `.project`
- `.history-company`
- `.history-role`
- `.article-page`
- `.article-body`

## Typography

Interface font stack (`--mono`):

```css
"Roboto Mono", ui-monospace, "SFMono-Regular", "Cascadia Code", Consolas, "Liberation Mono", Menlo, monospace
```

Roboto Mono is self-hosted under `assets/fonts/roboto-mono/` (official [googlefonts/RobotoMono](https://github.com/googlefonts/RobotoMono) sources, SIL OFL 1.1 — see `OFL.txt` next to the files; not loaded from Google Fonts/CDN at runtime). Shipped faces are only the weights/styles portfolio CSS uses on body-mono pages: Regular **400**, SemiBold **600**, Bold **700**, and Italic **400** (`.post-meta`). Regular/Bold/Italic are the upstream static `woff2` webfonts; SemiBold is instantiated from the official variable font because upstream does not ship a static 600 face. Do not ship Thin/Light/Medium or unused italics. `--sans` and `.article-deck, .article-body` stay on the system sans stack unchanged.

Article text (`--sans`):

```css
-apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif
```

Guidance:

- Keep headings compact with slight negative letter spacing.
- Keep body text readable and calm; avoid very small paragraph text.
- Use uppercase micro-labels sparingly for dates and section context.
- Prefer short paragraphs and concrete verbs.

## Color and theming

The site is light-only. `:root` sets `color-scheme: light` and the approved light tokens. There is no `prefers-color-scheme: dark` override in `styles.css`. Public pages declare a single `theme-color` of `#ffffff` (no dark media alternate).

Portfolio tokens in `styles.css`:

| Token | Value |
| --- | --- |
| `--background` | `#ffffff` |
| `--surface` | `#f6f6f6` |
| `--foreground` | `#111111` |
| `--muted` | `#5f5f5f` |
| `--border` | `#dedede` |
| `--accent` | `#111111` |
| `--accent-soft` | `#f1f1f1` |

Do not hard-code one-off colors unless there is a strong reason. New UI should stay within these light tokens.

## Components

### Hero

The hero should remain concise:

- square monochrome portrait;
- greeting (`about_lead` in `data/site.json`);
- one professional pitch (`tagline` in `data/site.json`);
- icon contact links in `ul.inline-links` (order: Email, LinkedIn, X, Threads → `https://www.threads.com/@nazirul.hafiy`, GitHub).

**Load entrance (homepage + contact).** Direct copy of evilrabbit.com’s CSS band recipe (user-directed; iterate later if it does not fit). Shared `@keyframes load-enter`: opacity `0` → `1` with `translateY(10px)` → `0`, duration **500ms**, easing **`ease-out`**, fill `forwards`, base `opacity: 0` on each animated element. No blur, no scale. Homepage: `.hero` at 0 delay, then `main > .section` at **100 / 200 / 300ms** (experience → writing → experiments). Contact staged cascade (same `load-enter`): `.contact-intro` at **0**; `.contact-section h2` at **400ms**; Contact bars (`.contact-actions .contact-bar` nth-child 1–4) at **460 / 520 / 580 / 640ms**; `.contact-projects h2` at **700ms**; Projects bars (`.contact-project-list .contact-bar` nth-child 1–6) at **760 / 820 / 880 / 940 / 1000 / 1060ms**. Full entrance settles around **1.6s** (last delay 1060ms + 500ms). Section containers (`.contact-section`, `.contact-projects`) are not animated. Do not animate nav, footer, or experience/writing inner pages. Under `prefers-reduced-motion: reduce`, all load entrances (homepage bands plus contact intro, headings, and bars) are disabled (animation none, opacity 1, no transform) — hafiy requirement even though Evil Rabbit does not gate its fade. CSS-only — no portfolio-page JavaScript.

Homepage `<title>`, meta description, Open Graph / Twitter tags, and footer brand text are filled by `scripts/build.py` from the same file. Do not hand-type those strings in templates, scripts, or docs; `tests/test_site_copy.py` fails CI if they appear elsewhere.

### Favicon (site tab / touch icon)

Browser and touch icons use the approved original-photo PFP crop (full composition and background retained — not a silhouette redraw). Canonical files under `assets/`:

| Path | Role |
| --- | --- |
| `favicon.ico` | Multi-size ICO (16 / 32 / 48); each frame is the matching PNG embedded byte-for-byte |
| `favicon-16.png` | 16×16 PNG |
| `favicon.png` / `favicon-32.png` | 32×32 PNG (identical bytes; HTML declares `favicon.png`) |
| `favicon-48.png` | 48×48 PNG |
| `apple-touch-icon.png` / `favicon-180.png` | 180×180 PNG (identical bytes; HTML declares `apple-touch-icon.png`) |

Public pages declare those links with cache-bust `?v=3`. Do not substitute silhouette marks for the site favicon. `assets/profile.png` is the page portrait (and the social image on contact / experience / writing index) and is separate from the favicon set (do not overwrite it when refreshing icons). `assets/og-card.png` is the 1200×630 Open Graph / Twitter large-card image for the homepage and dashboard. `tests/test_favicon.py` asserts the approved SHA-256 hashes, ICO↔PNG frame parity, and link presence on templates and built pages.

### Social sharing (identity pages)

Homepage (`/`) and the dashboard (`/dashboard/`) use a large social card hardcoded in their templates (and rebuilt HTML):

- image: `assets/og-card.png?v=20261203a` (absolute `https://hafiy.my/assets/og-card.png?v=20261203a`, 1200×630 PNG), alt `{title}` from `data/site.json`
- `og:image:width` / `og:image:height`: `1200` / `630`
- `twitter:card`: `summary_large_image`
- homepage keeps site-title / tagline for `og:title` / `og:description` (and Twitter equivalents) from `data/site.json`; browser `<title>` stays `home_document_title` with the long meta description
- dashboard share/preview text stays page-specific: `og:title` / `twitter:title` = `Analytics`; meta description / `og:description` / `twitter:description` = `Public dashboard to my sites.` Browser `<title>` is **Analytics - Site Visits**; on-page heading stays **Site visits**

Other identity pages (`/contact/`, `/experience.html`, `/posts/`) share one Open Graph / Twitter card contract from `scripts/build.py` tokens (`@@SITE_SOCIAL_IMAGE@@`, `@@SITE_TWITTER_CARD@@`, plus title / tagline from `data/site.json`):

- `og:title` / `twitter:title`: `title` from `data/site.json`
- `og:description` / `twitter:description`: `tagline` from `data/site.json`
- image: `assets/profile.png?v=2` (absolute `https://hafiy.my/assets/profile.png?v=2`, 1024×1024 PNG), alt `Portrait of {title}`
- `twitter:card`: `summary` (square portrait; not `summary_large_image`)

Contact also uses the site title for the browser `<title>` and the tagline for meta description. Experience and writing index keep page-specific browser titles and search meta descriptions. Individual article pages keep article-specific `og:title` / `og:description` and do not use this identity card.

Avoid adding multiple CTAs, badges, or long summaries here.

### Experience preview

The homepage preview should summarize, not duplicate, the full experience page. Keep it focused on the strongest and most recent signals. Current compact list (em dash `—` date ranges, newest first within each company):

- **Freelance** — `AI & Digital Projects` (Sep 2025 — Present) with the Sarawak public-tracker line; then `Digital Operations & Campaign Support` (Dec 2021 — Aug 2025) unchanged.
- **Telekom Malaysia Berhad** — three delivery roles with their own dates: `Regional Project Manager, Sarawak` (Jul 2020 — Nov 2021, keep description), `Project Manager` (Jun 2018 — Jun 2020), `Associate Project Manager` (Apr 2017 — May 2018); then `Business Support & Network Operations Executive, Kelantan` (Apr 2016 — Mar 2017, keep description). The middle two TM roles have no description line unless layout needs one.

### Writing cards

Writing previews should include:

- title;
- date;
- reading time when available;
- one short summary.

### Project links

Experiment links should be simple block links with a title and one-sentence description. Do not add category, location, or other kicker labels above project titles.

### Contact microsite

`/contact/` is a mobile-first link hub rendered from `site/templates/contact/index.html`:

- no top navbar on this page only;
- centred existing portrait (`assets/profile.png`), site title, and the site tagline from `data/site.json` as the single line under the name (`.contact-bio`, same fluid one-line treatment as homepage `.hero-copy`: `container-type` on `.contact-intro`, `font-size: min(0.82rem, 3.2cqi)`, `white-space: nowrap`, `data-one-line`);
- contact portrait (`.contact-avatar`) is **13rem / 208px** on desktop and at mobile 390; homepage hero `.portrait-slot` sizing is unchanged;
- the whole intro (avatar + name + tagline) is one root-relative home link (`.contact-intro-link` → `/`, `aria-label` from `@@SITE_ARIA_HOME@@`); load-enter stays on `.contact-intro`, not the inner link;
- section headings are title-case **Contact** and **Projects** only (no separate Games heading);
- every action uses a `.contact-bar`: rounded rectangle (not a pill), left equal square thumbnail, title centred in the row, no kebab menus;
- contact order: WhatsApp (`https://wa.me/nazirulhafiy` username link), Call (`tel:+60135623005`, same number as vCard `TEL`), Email, LinkedIn — local monochrome PNGs under `assets/contact/` with matched optical size (Call uses the classic handset mark at `assets/contact/phone.png`; same `#111` light treatment as the other bars). No Portfolio bar on this page;
- Projects bars, in order: `pcds2030.com`, `sde2030.com`, `ai.sarawak.news`, **kracked quest** → `https://polah.app/kracked/`, **sifir sprint** → `https://polah.app/sifir/`, **cat balls** → `https://polah.app/balls/`. Visible game titles are lowercase in source (not CSS `text-transform`), matching the lowercase experiment-domain labels. Experiment-domain thumbs use monochrome local marks derived from each site’s currently declared production-browser favicon (`favicon-production-browser.png`; no coloured logos on the page). Shared solid-S silhouettes after mono are acceptable when that is what the live marks are. Game thumbs under `assets/contact/` (`?v=5`): **kracked quest**, **sifir sprint**, and **cat balls** use the approved monochrome marks shipped as exact asset bytes (no recolour/resize at publish time);
- phone number is reachable via the Call `tel:` bar; WhatsApp uses the `@nazirulhafiy` username landing (`wa.me/nazirulhafiy`); `contact/nazirul-hafiy.vcf` remains published for direct URL use but is not linked from the contact bars;
- keep hafiy.my monospace/monochrome light tokens; do not copy third-party branding or invent logos.
- social sharing follows the contact / experience / writing-index card (site title + tagline + `assets/profile.png?v=2`, `twitter:card=summary`); see Social sharing above.

## Navigation

Experience and writing pages use the shared header in `styles.css`:

- wide screens show the links in a row;
- narrow screens (`max-width: 38rem`) show a menu button. Checking `#nav-toggle` opens the nav and a backdrop. Both are `<label>` elements, so the menu works without JavaScript;
- the current page sets `aria-current="page"`.

The homepage does not include this header. The contact page omits the header entirely so the hub stays scan-first. The 404 page includes the shared header but does not mark any nav item as current.

### Custom 404 (`404.html`)

GitHub Pages serves root `404.html` for missing paths on this user site (status 404, URL unchanged). The page is built from `site/templates/404.html` like other portfolio HTML:

- short heading **Page not found** and one supporting line;
- a home link;
- `<meta name="robots" content="noindex">` (and no sitemap entry);
- the shared analytics loader only — no synthetic 404 events;
- absolute paths for CSS, favicons, and in-page links (`/styles.css…`, `/`, `/experience.html`, etc.).

Do not add `/sifir`, `/kracked`, `/sifir-sprint`, `/kracked-quest`, or `/cat-pinball-game` files here; those routes are owned by other repositories (see README).

## Accessibility

Preserve:

- skip links;
- semantic headings in order;
- descriptive `aria-label` values for icon-only links;
- visible `:focus-visible` outlines;
- readable color contrast on the light palette;
- `prefers-reduced-motion` handling.

Avoid interactions that require hover only, precise pointer use, or JavaScript to access important content.

## Content tone

The writing style should be:

- direct;
- grounded;
- practical;
- first-person where appropriate;
- specific about outcomes and constraints.

Avoid inflated claims, buzzword-heavy copy, and generic portfolio language.

## Other paths on the host

`/cat-pinball-game/`, `/sifir-sprint/`, and `/kracked-quest/` are published from other repositories. They are not part of this design system. Where those games send visitors, and why, is in `README.md`.

## Site visits dashboard

`/dashboard/` shows approximate unique visits **and page views** for a small hardcoded site list (PoC: `hafiy.my`, `pcds2030.com`, `sde2030.com`, `ai.sarawak.news`). Site definitions live in `scripts/dashboard_data.py` as one config list (`name`, `siteTag`, visits `openingBalance` + views `views_opening`, optional `hosts`, optional path splits) so new sites are a one-line entry later. Opening-balance integers and start dates are edited in one place at the top of that script (`OPENING_BALANCE_VALUES` / `OPENING_VIEWS_BALANCE_VALUES` / `SITE_OPENING_STARTS`).

**Data.** Daily refresh at 6:00 AM MYT is started by the Cloudflare Worker `hafiy-dashboard-cron` (`workers/dashboard-cron/`, cron `0 22 * * *` UTC), which calls `workflow_dispatch` on `.github/workflows/dashboard-data.yml` for `main`. That workflow has no GitHub Actions `schedule:`; manual `workflow_dispatch` is the fallback (optional input `mode`: `refresh` or one-time `seed-views-opening`). Both the refresh step and the commit step read `mode` from the `DASHBOARD_MODE` environment variable rather than interpolating `${{ github.event.inputs.mode }}` into shell. The job calls `python3 scripts/dashboard_data.py --out dashboard/data.json` with `CLOUDFLARE_ANALYTICS_TOKEN` (repo secret; never printed). The script queries Cloudflare GraphQL `rumPageloadEventsAdaptiveGroups` for account `99c162f57189ba66f8baedb6c9d9a2ed`, reading **`sum { visits }`** and **`count`** (page views; already sample-adjusted — do not multiply by `sampleInterval`), always filtering `{bot:0}` and `{userAgentOS_neq:"Linux"}`, and converts each MYT calendar day to UTC `datetime_geq` / `datetime_lt` (midnight MYT = `…T16:00:00Z`). **Each MYT day is its own aliased field** (`dYYYYMMDD: rumPageloadEventsAdaptiveGroups(limit: 1, …)`) in batches of ~35 aliases — do not query a multi-week window in one field for daily rows (that raises `sampleInterval` and inflates counts). `ai.sarawak.news` uses the shared Web Analytics (RUM) site **sarawak.news** (`siteTag` `d292b3d044cd454f90f5446d28f8d616`, also covers `sarawak.news` / `events.sarawak.news`) and always adds `{requestHost_in:["ai.sarawak.news"]}`.

**Total semantics (opening balance).** Each site carries a fixed visits `openingBalance` — Maintainer Bot’s **ledger all-time** unique-visit figures through **2026-12-02 (MYT)** (from that site’s first Cloudflare day):

| site | visits start | views start | through | visits | views |
| --- | --- | --- | --- | ---: | ---: |
| `hafiy.my` (incl. `www`) | 2026-10-17 | 2026-10-17 | 2026-12-02 | 193 | 210 |
| `pcds2030.com` | 2026-09-03 | 2026-09-03 | 2026-12-02 | 3226 | 4580 |
| `sde2030.com` | 2026-08-20 | 2026-08-20 | 2026-12-02 | 420 | 470 |
| `ai.sarawak.news` | 2026-10-19 | **2026-09-26** | 2026-12-02 | 772 | **820** |

Views openings come from Cloudflare RUM `count` with the **same filters as visits**, back-filled from each site’s **views** start (`SITE_VIEWS_OPENING_STARTS`) through **2026-12-02** via range queries chunked at **`OPENING_VIEWS_CHUNK_MAX_DAYS = 45`** (within Cloudflare’s ~93-day adaptive GraphQL comfort zone; near-93-day single windows inflate). Chunks used for the committed openings: hafiy `2026-10-17…11-30` + `12-01…12-02`; pcds `09-03…10-17` + `10-18…12-01` + `12-02`; sde `08-20…10-03` + `10-04…11-17` + `11-18…12-02`; ai `09-26…11-09` + `11-10…12-02`. One-time: `workflow_dispatch` `mode=seed-views-opening` or `python3 scripts/dashboard_data.py --seed-views-opening` (fills `rows[].views` without changing visits).

`ai.sarawak.news` visits opening **772** = ledger **740** through 28 Nov + **32** live unique visits 29 Nov–2 Dec (MYT). Visits `openingBalance.start` stays **19 Oct 2026** (unchanged for Maintainer Bot). **500** of that 772 is a canvas seed that GraphQL reproduces as ~**500 visits / 510 views** on `requestHost=ai.sarawak.news` for **2026-09-26…10-18** (beacon live on shared RUM site tag `d292b3d044cd454f90f5446d28f8d616` since **26 Sep 2026**). Views opening therefore starts **2026-09-26** (not 19 Oct) so Total views stay ≥ Total visits. SiteTag-only queries without `requestHost` are not used for ai (shared with sarawak.news / events). The page does not render per-site start dates (openings live in `data.json` / docs only).

`dailyStart` = **2026-12-03**. **Total visits = openingBalance.value + sum of row `visits` on/after `dailyStart`.** **Total views = views.openingBalance.value + sum of row `views` on/after `dailyStart`.** Pre-`dailyStart` rows (optional sparkline history) do **not** add to either Total. Nightly writes each post-`dailyStart` day from 3 Dec onward; the previous three complete MYT days can be rewritten when Cloudflare revises Adaptive numbers (still idempotent for a given fetch; no double counting).

**Nightly behaviour.** Each 6:00 AM MYT run (Worker-dispatched via `workflow_dispatch`) loads existing `rows`, (re)fetches the previous **three complete MYT days** (yesterday plus the two days before it; never the partial current day) for **both** visits and views, and overwrites those days for every site, including per-row `views`. Cloudflare Adaptive can revise a just-snapshotted day after 06:00 MYT; the 3-day window picks up those revisions on later nightly (or manual refresh) runs. Missing post-`dailyStart` days inside a ≤ ~7-day window are still backfilled. Already-saved days older than the 3-day window stay frozen except an explicit `--date YYYY-MM-DD`. Each MYT day still uses its own aliased `limit: 1` field and MYT→UTC bounds; three day-queries per site stay within Cloudflare GraphQL limits (the script batches aliases up to `DAY_QUERY_BATCH_SIZE`). Pre-`dailyStart` rows are frozen after `--seed-history` / views seed and are never rewritten by nightly. GraphQL failures abort without rewriting good `data.json`. The workflow commits `dashboard/data.json` only when the file changes (default `GITHUB_TOKEN`, `contents: write`, `github-actions[bot]`). The commit message follows `DASHBOARD_MODE` (`refresh` vs `seed-views-opening`). Schema stays **`schemaVersion: 2`** — additive views fields do **not** require a bump (Maintainer Bot keeps reading visits / `openingBalance` unchanged): `generatedAt`, `dailyStart`, `openingBalanceThrough`, `sites[]` (visits fields plus nested `views: { openingBalance, total, yesterday, last7, last30 }`), flat `rows[]` `{site, date, visits, views}`. Worker deploy notes and the `GH_DISPATCH_TOKEN` secret live in `workers/dashboard-cron/README.md` (Pages excludes `workers/` via `_config.yml`).

**UI.** No navbar. Browser `<title>` is **Analytics - Site Visits** (no site-name suffix). On-page heading **Site visits**, then one lede from `generatedAt`: `Last updated: <D Mon YYYY, h:mm AM/PM>.` (no MYT suffix on the page). Do not put “unique visits approximate” or “totals since …” on the page — those stay in docs. Link-preview / share text (Open Graph, Twitter, and `<meta name="description">`) is page-specific: title `Analytics`, description `Public dashboard to my sites.` — see Social sharing above. Four cards in a 2×2 desktop grid (`repeat(2, …)` from `40rem` up; single column below). Each card: linked site name (global dashed text-link style; `target="_blank"` + `rel="noopener noreferrer"`; visually hidden “(opens in a new tab)” — Back home stays same-tab), then a **borderless** semantic `<table class="dashboard-stats">` with column headings **Visits** / **Views** (same small uppercase muted label style as `30-DAY TREND`; empty Period header visually, `visually-hidden` for a11y) and body rows **Yesterday**, **Last 7 days**, **Last 30 days**, **All time** — period label left, numbers (thousands separators, no “visits”/“views” word beside them) in two aligned columns; no table borders, row lines, or cell lines; card chrome unchanged. 30-day SVG trend under the table (visits-only) — flex column with `.dashboard-trend { margin-top: auto }` so sparklines share one baseline within each row on desktop and the same in-card offset on mobile. No Open pills, no per-card since line, no footer approximate note. Back home: `nav.article-end > a` matching `experience.html`. Cache-bust: shared `styles.css?v=50`, dashboard assets `dashboard.css?v=10` / `dashboard.js?v=9`. Layout-check covers `/dashboard/` at 320 / 375 / 390 / 1280 (exactly four cards; trend alignment; stats-table overflow/clip/sideways-scroll assert with injected 4-digit numbers at every viewport). Emulated dark still shows the approved light appearance (`color-scheme: light`).

**Sampling drift / filters.** Numbers are approximate Cloudflare Web Analytics (RUM) unique visits and page views; bots and Linux user-agents are excluded. Even with one aliased query per MYT day, adaptive sampling on older days can make the rolling **30-day** sum drift between runs. Treat the page as approximate, not a ledger.

**Local dry-run / seed.** The VM / agents usually lack the token. Skeleton with opening balances and empty rows: `python3 scripts/dashboard_data.py --init`. Nightly / normal fill:

```sh
CLOUDFLARE_ANALYTICS_TOKEN='…' python3 scripts/dashboard_data.py --out dashboard/data.json
```

One-time frozen pre-`dailyStart` sparkline / trend history: the **last 30 MYT days through 2 Dec 2026** (2026-11-03 … 2026-12-02), never before each site’s opening start. Re-running `--seed-history` when those rows are already present is a no-op (does not bump `generatedAt` or rewrite the file).

```sh
CLOUDFLARE_ANALYTICS_TOKEN='…' python3 scripts/dashboard_data.py --seed-history --out dashboard/data.json
```

One-time page-view opening + row back-fill (does not change visits):

```sh
CLOUDFLARE_ANALYTICS_TOKEN='…' python3 scripts/dashboard_data.py --seed-views-opening --out dashboard/data.json
```

Do not invent production metrics as if they were real. Do **not** put `--seed-history` or `--seed-views-opening` on the default nightly path (use `workflow_dispatch` `mode=seed-views-opening` only for the one-time views seed).

## Analytics

Portfolio pages (home, experience, writing, contact, dashboard, and the custom 404) get **one** build-time analytics loader from `data/analytics.json`.

**Registry.** `data/analytics.json` (kit shape `version: 1`) holds the shared `internal_cookie` (`sn_internal`), fleet `spa` (`false`), and the `hafiy.my` host entry: GA4 `G-JTQGL6WQYW`, Cloudflare Web Analytics token `57920823ff68472c8e325232c7b86127`, aliases `www.hafiy.my` and `nazirulhafiy.github.io`. `scripts/analytics_registry.py` validates the file.

**Single loader.** `scripts/analytics_loader.py` defines the production loader; `scripts/build.py` substitutes `@@ANALYTICS_LOADER@@` in `site/templates/` with one inline `<script data-sn-analytics-loader>` per page. GA4 and the CF beacon load only on registry hostnames (not `localhost` or arbitrary preview hosts).

**Internal traffic.** `?internal=1` sets `sn_internal=1` (~1 year, `Path=/`, `SameSite=Lax`, plus `Secure` on HTTPS). `?internal=0` clears it. While that cookie is set, GA4 config includes `traffic_type: 'internal'` and the Cloudflare beacon is not loaded. Agents and automation that open the live site should use `?internal=1` (see `AGENTS.md`).

**Enhanced measurement (do not double-count).** GA4 HTTPS outbound clicks already cover WhatsApp, LinkedIn, and Projects outbound links (including `polah.app` play URLs) on `/contact/`. Do not add custom events for those activations. Call (`tel:`) is also left uninstrumented — do not invent a custom Call event.

**Contact custom events (`/contact/` only).** Mailto is not covered by outbound enhanced measurement, so `/contact/` includes one tiny inline `<script data-sn-contact-events>` that listens for activation clicks on the Email bar only:

| Activation | Marker | GA4 event name | Parameters |
| --- | --- | --- | --- |
| Email (`mailto:`) | `data-sn-event="email_click"` | `email_click` | `surface: "contact"` |

These count activation clicks only (not completed mail sends). The listener never calls `preventDefault`, never waits on transport/beacons, and no-ops when `gtag` is missing or throws, so mailto keeps working when analytics is absent, blocked, or off-host (for example localhost). Event parameters must stay nonpersonal: no email, phone, or full contact URLs.

**CI.** After `scripts/build.py`, `scripts/check_analytics_dist.py` fails if any generated page has zero or multiple loaders, if GA4 / CF values drift from the registry, or if cookie / `spa` values drift. `tests/test_contact_events.py` asserts the contact-only event marker and that other built pages do not ship `data-sn-contact-events`. Runtime behaviour is covered by `npm run contact-events-check` (`scripts/contact-events-check.mjs`, Chromium, local static server + injected `gtag`/`dataLayer` stub — no production GA traffic): single emission of `email_click` with `{ surface: "contact" }`, one event per repeated activation (no double registration), unmarked HTTPS / `tel:` bars emit none of these custom events, absent / nonfunction / throwing `gtag` leaves click default actions unprevented (observed via a document bubble probe registered after the page script) and does not leak uncaught errors, emitted params contain no PII, and an isolated cancel-oracle harness proves that probe would catch an intentional `preventDefault`. See [ci-layout-check.md](ci-layout-check.md).

No Content-Security-Policy is set; if one is added, allow `www.googletagmanager.com`, `*.google-analytics.com` and `static.cloudflareinsights.com`.

## Layout check

Pull requests run a Playwright layout check on `/`, `/experience.html`, `/posts/`, `/contact/`, and `/dashboard/` in Chromium and WebKit. See [ci-layout-check.md](ci-layout-check.md).

`[data-box]` marks layout regions the check watches for overlap and clipping (for example the homepage hero text column, section headings, and the experience header row). `[data-one-line]` marks copy that must stay on one line at the tested viewports — notably the homepage `.hero-copy` tagline, which broke in Safari when the role line wrapped after a font-size change ([PR #21](https://github.com/nazirulhafiy/nazirulhafiy.github.io/pull/21)), and the contact `.contact-bio` tagline (same site tagline under a narrower hub measure).

Markers live in `site/templates/`; run `python3 scripts/build.py` after editing them. CI-only Node dependencies are listed in `package.json` at the repo root; production Pages deploy remains static HTML and CSS with no runtime package manager.
