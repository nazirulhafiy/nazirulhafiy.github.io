# Backlog

Practical next tasks from the current repo audit. Keep this list grounded in maintenance, clarity, and small product improvements.

## Must fix before larger content expansion

- [ ] Remove stale README assumptions from future edits. The old README mentioned an `about.html` page that no longer exists; this has been corrected, but future documentation should keep matching the actual route map.
- [x] Light-only decision: drop system-dark CSS and dual `theme-color` metas; public pages use a single `#ffffff` `theme-color`. (Supersedes dark metadata standardization.)

## Should improve soon

- [ ] Add a lightweight internal-link check to the verification workflow. A small script or manual checklist is enough; avoid adding a heavy toolchain just for this.
- [ ] Review all public pages for repeated header/footer markup and define a safe manual update pattern in the README if the site stays framework-free.
- [ ] Refresh `sitemap.xml` `lastmod` values whenever public pages materially change.
- [x] Contact / experience / writing index share one social card: site title, tagline, `assets/profile.png?v=2` (1024×1024), `twitter:card=summary`. Homepage and `/dashboard/` use `assets/og-card.png?v=20261203a` (1200×630), alt = site title, `twitter:card=summary_large_image`. Article pages keep article-specific OG title/description.
- [x] Site favicon / apple-touch icons use the approved original-photo PFP assets (16/32/48/180 + multi-size ICO), not silhouette redraws. Cache-bust `?v=3`.
- [ ] Review article reading times after any substantial article edits.

## Content opportunities

- [x] Homepage Experience preview: add Freelance `AI & Digital Projects` (Sep 2025 — Present), split Telekom Malaysia into per-role dates (Regional PM / Project Manager / Associate PM), and rename the Kelantan operations title. Full `experience.html` timeline still to reconcile in a follow-up if needed.
- [ ] Add one stronger professional case-study-style page only if there is polished content with clear constraints, actions, and outcomes.
- [ ] Add a short note explaining the PCDS 2030 Project Tracker as a public experiment if it helps connect the experiment to Hafiy’s professional story.
- [ ] Consider one article about applying AI-native workflows to project operations, risk registers, or stakeholder reporting.
- [ ] Keep homepage writing previews current when new articles are published.

## Design polish

- [ ] Test the portrait crop across common mobile widths and high-density displays.
- [ ] Review whether the homepage hero greeting should allow wrapping on very narrow-but-not-stacked widths.
- [x] Dark-mode contrast check retired: site is light-only under both system preferences.
- [x] Interaction polish on shared `styles.css` (custom ease-out, hover media query for transforms, `:active` scale, reduced-motion transform drop). Homepage hero one-shot load entrance from main is preserved separately (see `docs/design.md`).

## Technical cleanup

- [x] After the first successful nightly `dashboard-data` workflow (post-2026-12-03), confirm Dec-3 rows land and Totals move above the opening balances (193 / 3226 / 420 / 772). Seeded trend history (30 days through 2026-12-02) is already committed for all four sites.
- [x] Dashboard cards show page views under visits (stacked at every width; no inline ` · `) for Yesterday / 7d / 30d / Total; views openings + row `views` are additive on `schemaVersion: 2` (visits fields unchanged for Maintainer Bot).
- [x] Review `ai.sarawak.news` visits opening: 500 of 772 matches GraphQL ~500 visits / 510 views on 2026-09-26…10-18 (`requestHost`); visits start stays 19 Oct; views opening starts beacon-live **2026-09-26** (820 through 2 Dec).
- [ ] Remove `.DS_Store` from the repository if it is tracked; otherwise ensure `.gitignore` prevents it from being added.
- [ ] If CSS changes, update the `styles.css?v=` cache-busting query consistently across public pages (currently `v=50` after contact Projects merge / Games section removal).
- [ ] PCDS and SDE declared production-browser favicons share a solid-S silhouette (colour only). Contact page keeps those declared marks as mono sources; no alternate favicon substitution.
- [ ] Homepage LinkedIn still points at the older `/in/hafiy/` profile URL; `/contact/` uses `/in/nazirulhafiy/`. Align the homepage (and JSON-LD `sameAs`) in a follow-up if the newer URL is canonical site-wide.
- [ ] Consider centralizing repeated SVG icons only if duplication becomes painful; avoid adding build tooling solely for this.
- [ ] Keep `robots.txt`, `CNAME`, Google verification file, and sitemap intact during cleanup.

## Done

- [x] Proof-of-concept `/dashboard/` visits page (4 sites: hafiy.my, pcds2030.com, sde2030.com, ai.sarawak.news) with nightly (6:00 AM MYT) Cloudflare RUM refresh into `dashboard/data.json`.
- [x] Custom GitHub Pages `404.html` in site style (absolute asset paths, noindex, shared header/footer, analytics loader, kept out of `sitemap.xml`).
- [x] Created project documentation structure: `AGENTS.md`, `README.md`, `docs/product.md`, `docs/design.md`, and `docs/backlog.md`.
- [x] Removed `CLAUDE.md` after folding the notes that still matched the site into `AGENTS.md`. The `about.html` route and the Exabytes DNS note were already out of date.
- [x] Documented the polah.app redirects on `/sifir-sprint/` and `/kracked-quest/`, and that `/cat-pinball-game/` is published from its own repo.
- [x] Removed legacy `archive.html`, `alt/`, `alt2/`, and `/normah/` from the public site (October 2026). Content was backed up outside the repo before removal.
- [x] Added the docs-check workflow for CSS and JS changes. See `docs/ci-docs-check.md`.
