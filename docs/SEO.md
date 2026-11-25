# SEO & AEO — Release 1 (Constitution IX)

Release 1 has **no public marketing pages**. Every page is either staff-only (sign-in required) or a private,
signed, expiring share link for one customer (`/s/i/…`, `/s/r/…`, `/s/n/…`). Nothing should be indexed.

How this is enforced:

| Rule | Where |
|---|---|
| `X-Robots-Tag: noindex, nofollow` on every response (pages, JSON, share links, file downloads) | `core/middleware.py` (`NoIndexMiddleware`); Nginx adds it to `/static/` |
| `<meta name="robots" content="noindex, nofollow">` on every page | `templates/base.html` |
| `robots.txt` = `Disallow: /` | `core/views.py` (`robots_txt`), tested in `core/tests` |
| Share pages send `Cache-Control: private, no-store` | `sales/views_public.py` |
| No `sitemap.xml`, no `llms.txt` | not created in Release 1 |

When the first public page is added (a later release), create the `pages` app with `pages/seo.py`
(metadata + JSON-LD helpers), `pages/sitemaps.py`, generated `robots.txt` / `llms.txt` views, and update this
file — private routes (`/manage/`, staff pages, share links) must stay `noindex` and out of the sitemap.
