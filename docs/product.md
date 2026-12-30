# Product brief

## Purpose

`hafiy.my` is Hafiy’s professional home on the web. It should quickly communicate who Hafiy is, what kind of work he does, and why a reader should trust him with complex delivery and operations work.

The site is not trying to be a large portfolio platform. It is a focused personal site: clear positioning, credible experience, selected writing, and a small set of public experiments.

## Primary audience

- Hiring managers and recruiters looking for project, operations, ICT, or delivery leadership experience.
- Potential collaborators who need someone to structure ambiguous work and coordinate execution.
- People interested in AI-native work, agentic AI, and project-management practice.
- Sarawak-focused readers who discover the linked public experiments.

## Positioning

Core message:

> Project & Operations Manager turning complex, multi-stakeholder work into structured execution and predictable outcomes.

Supporting themes:

- 12+ years across project delivery, operations, connectivity, marketing, and digital communities.
- Practical experience with government, enterprise, startup, ICT, connectivity, and infrastructure contexts.
- Comfortable translating ambiguity into plans, operating rhythms, stakeholder alignment, and delivery follow-through.
- Active interest in AI-native workflows and public digital tools.

## Current content model

### Homepage

The homepage is the fast scan:

- portrait and one-line professional pitch;
- email, LinkedIn, X, Threads, and GitHub links;
- compact experience preview (Freelance AI & Digital Projects plus Digital Operations; Telekom Malaysia delivery and operations roles with per-role dates);
- latest writing preview;
- public experiment links.

### Experience page

The experience page carries the credibility detail:

- Independent Consultant work from December 2021 to August 2025;
- Telekom Malaysia roles from January 2013 to November 2021;
- metrics and outcomes around user growth, community feedback, connectivity project delivery, activation backlog reduction, and campaign operations.

### Writing

Writing currently focuses on AI-native work and project execution:

- `The Future of Agentic AI`
- `Build to Learn`
- `Becoming AI-Native`
- `Directing the Build`
- `Agentic AI as a Force Multiplier`

The writing should stay personal, practical, and tied to how work actually gets planned, coordinated, shipped, and improved.

### Experiments

Current linked experiments:

- `PCDS 2030 Project Tracker` at `pcds2030.com`
- `SDE 2030 Blueprint Explorer` at `sde2030.com`
- `AI.Sarawak.News` at `ai.sarawak.news`

These links demonstrate public, Sarawak-aware digital exploration without turning the portfolio into a full product directory.

### Contact

`/contact/` is a compact, mobile-first contact hub for people who need reach and project links quickly (for example after scanning a card). It stays neutral and reusable: centred identity with the site tagline, Contact and Projects sections, WhatsApp (`wa.me/nazirulhafiy`) / Call (`tel:`) / Email / LinkedIn bars, and one Projects list for `pcds2030.com`, `sde2030.com`, `ai.sarawak.news`, plus Kracked Quest, Sifir Sprint, and Cat Balls on `polah.app`. Phone details are reachable via Call; WhatsApp opens the `@nazirulhafiy` username landing. A vCard file remains published at `/contact/nazirul-hafiy.vcf` for direct URL use. It is not a second homepage and does not add a site-wide nav item.

### Site visits dashboard

`/dashboard/` is a minimal public visits page for selected sites (proof of concept: `hafiy.my`, `pcds2030.com`, `sde2030.com`, `ai.sarawak.news`). No site header; browser title `Analytics - Site Visits`, on-page heading Site visits, one “Last updated” line from `data.json`, cards with linked names that open in a new tab and a borderless Period / Visits / Views stats table (Yesterday, Last 7 days, Last 30 days, All time). Link-preview / share text uses `Analytics` and `Public dashboard to my sites.` It reads committed `dashboard/data.json` in the browser — no API tokens in the page — and is refreshed daily at 6:00 AM MYT from Cloudflare Web Analytics. The daily trigger is the Cloudflare Worker `hafiy-dashboard-cron` calling `workflow_dispatch` on the `dashboard data` workflow; that workflow has no GitHub Actions `schedule:`; manual dispatch remains the fallback. Counts are **approximate unique visits and page views** (Cloudflare Web Analytics / RUM), with **bots and Linux user-agents excluded**. The **Total** column is each site’s **opening balance** (visits: Maintainer Bot ledger through 2026-12-02; views: Cloudflare `count` back-fill through the same day) **plus** the sum of daily rows on/after 2026-12-03 — not a rolling window and not a re-query of all retained history every night. Opening balances and per-site start dates live in `scripts/dashboard_data.py`; nightly re-fetches the previous three complete MYT days (yesterday and the two days before it) and overwrites those visits and page views, while older saved days stay frozen except missing-day backfill. `ai.sarawak.news` is filtered by `requestHost` on the shared sarawak.news RUM site tag. Further filter and schema detail lives in `docs/design.md`. It is not a general analytics product, CMS, or homepage feature; keep the site list short.

### Custom 404

Missing portfolio paths should show the site’s own light, header/footer 404 page (`404.html`) instead of GitHub Pages’ default. Keep the message short and neutral, link home, and do not index the page. This does not own or replace routes published from other repositories (`/sifir-sprint/`, `/kracked-quest/`, `/cat-pinball-game/`).

### Games on the same host

`/cat-pinball-game/` is published from its own repository. `/sifir-sprint/` and `/kracked-quest/` are too, and those pages redirect visitors to `https://polah.app/sifir/` and `https://polah.app/kracked/`. None of those games are source files here, and they are not homepage experiments. The contact hub Projects list links the public play URLs on `polah.app` (`/kracked/`, `/sifir/`, `/balls/`) rather than the hafiy.my project-site paths.

## Product principles

- Clarity over volume. A visitor should understand the site within seconds.
- Credibility over hype. Use specific outcomes and context instead of broad claims.
- Static over complex. Keep the maintenance burden low.
- Editorial over flashy. Writing and professional signal matter more than visual novelty.
- Public-proof where useful. Link to real experiments and profiles, but do not overload the homepage.

## Non-goals

- Do not turn the site into a full resume builder, blog engine, general analytics product, or CMS. The narrow `/dashboard/` visits page is an intentional exception; do not expand it into a broader ops console without a clear product reason.
- Do not add analytics, tracking, forms, or third-party scripts without a clear reason.
- Do not introduce a theme toggle. The site is light-only and does not follow system dark preference.
- Do not expand into many project case studies unless the new content is polished and clearly strengthens the professional narrative.

## Success signals

- The homepage explains Hafiy’s professional value in one scan.
- Recruiters or collaborators can find contact links immediately.
- Experience details are specific enough to establish trust.
- Writing feels current and aligned with the AI-native/project-execution positioning.
- The site remains easy to edit by hand.
