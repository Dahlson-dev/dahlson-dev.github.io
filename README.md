# Dahlson Official Website (`dahlson-dev.github.io`)

Static, AI-search-friendly (GEO/AEO/SEO) corporate & product catalog website for **Dahlson** — Semiconductor, Optical Sensor, LED, Photodetector, and Ultrasonic Sensor specialist.

## Key Features
- **File-Based Content Management (No Admin / No DB / No ASP)**: Edit content directly in `data/*.json` (`site.json`, `pages.json`, `products.json`, `cross-reference.json`).
- **Auto-Rebuild on Commit**: GitHub Actions (`.github/workflows/build-site.yml`) runs `python3 scripts/build.py` whenever `data/` changes, keeping pre-rendered HTML and AI discovery files always in sync.
- **AI Search Optimization (GEO / AEO)**:
  - Pre-rendered semantic HTML for every page and dedicated category pages (`products/*.html`)
  - Structured Data (`JSON-LD`): `Organization`, `WebSite`, `Product`, `ItemList`, `Service`, `FAQPage`, `AboutPage`, `ContactPage`, `BreadcrumbList`
  - Machine-readable AI catalog files: [`llms.txt`](llms.txt) & [`llms-full.txt`](llms-full.txt)
  - Visible, searchable [Optical Sensor Part Cross-Reference Guide](products/cross-reference.html)
  - AI crawler-friendly [`robots.txt`](robots.txt) and auto-generated [`sitemap.xml`](sitemap.xml)

## How to Edit Content
See [CONTENT_EDIT_GUIDE.md](CONTENT_EDIT_GUIDE.md) for step-by-step Korean instructions.
