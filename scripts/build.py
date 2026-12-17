#!/usr/bin/env python3
"""
Static Site, Google SEO & AI-Search (GEO/AEO) Generator for Dahlson.
Reads editable JSON files in data/ and generates:
  - index.html, about.html, business.html, product.html, contact.html, 404.html
  - products/<category-slug>.html & products/cross-reference.html
  - llms.txt & llms-full.txt
  - robots.txt & sitemap.xml (with Google Image Sitemap extension)
Zero external dependencies (Python 3.8+ standard library only).
"""

import html
import json
import struct
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PRODUCTS_DIR = ROOT / "products"
_IMG_DIM_CACHE = {}


def load_json(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def trim_meta(text: str, max_len: int = 158) -> str:
    s = " ".join(str(text or "").split())
    if len(s) <= max_len:
        return s
    cut = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(".,;:")
    return cut + "."


def get_image_size(rel_path: str):
    """Pure-Python PNG/JPEG/GIF dimension reader to prevent CLS."""
    if not rel_path:
        return None
    clean = rel_path.lstrip("/")
    if clean in _IMG_DIM_CACHE:
        return _IMG_DIM_CACHE[clean]
    p = ROOT / Path(clean)
    result = None
    if p.exists() and p.is_file():
        try:
            data = p.read_bytes()
            if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
                result = struct.unpack(">II", data[16:24])
            elif data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
                result = struct.unpack("<HH", data[6:10])
            elif data[:2] == b"\xff\xd8":
                i, n = 2, len(data)
                while i < n:
                    while i < n and data[i] != 0xFF:
                        i += 1
                    while i < n and data[i] == 0xFF:
                        i += 1
                    if i >= n:
                        break
                    marker = data[i]
                    i += 1
                    if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                        continue
                    if i + 2 > n:
                        break
                    length = struct.unpack(">H", data[i : i + 2])[0]
                    if marker in (
                        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                        0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
                    ):
                        if i + 7 <= n:
                            h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                            result = (w, h)
                            break
                    i += length
        except Exception:
            result = None
    _IMG_DIM_CACHE[clean] = result
    return result


def img_dim_attrs(rel_path: str) -> str:
    dims = get_image_size(rel_path)
    if dims and dims[0] > 0 and dims[1] > 0:
        return f' width="{dims[0]}" height="{dims[1]}"'
    return ""


def json_ld_script(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{raw}\n</script>'


def abs_url(base_url: str, rel: str) -> str:
    base = base_url.rstrip("/")
    rel = rel.lstrip("/")
    return f"{base}/{rel}" if rel else f"{base}/"


def rel_asset(prefix: str, path: str) -> str:
    if not path:
        return ""
    if path.startswith(("http://", "https://", "mailto:", "tel:", "#")):
        return path
    return f"{prefix}{path.lstrip('/')}"


def home_href(prefix: str) -> str:
    return prefix if prefix else "./"


def organization_schema(site: dict) -> dict:
    base = site["baseUrl"].rstrip("/")
    comp = site["company"]
    logo_dims = get_image_size("img/pLogo.png") or (532, 132)
    org = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": f"{base}/#organization",
        "name": site["brandName"],
        "alternateName": site.get("brandNameKo", ""),
        "url": f"{base}/",
        "logo": {
            "@type": "ImageObject",
            "url": f"{base}/img/pLogo.png",
            "width": logo_dims[0],
            "height": logo_dims[1],
        },
        "description": site["description"],
        "foundingDate": comp.get("founded", "2016"),
        "email": comp["email"],
        "telephone": comp["phone"],
        "faxNumber": comp.get("fax", ""),
        "areaServed": "Worldwide",
        "knowsAbout": [
            "Optical Sensors",
            "Photo Micro Sensors",
            "Optical Interrupters",
            "Light Emitting Diodes (LEDs)",
            "Photodetectors and Photodiodes",
            "Ultrasonic Air Bubble Sensors",
            "Laser Headers",
            "Semiconductor OEM Packaging",
        ],
        "address": {
            "@type": "PostalAddress",
            "streetAddress": comp["streetAddress"],
            "addressLocality": comp["city"],
            "addressRegion": comp["region"],
            "postalCode": comp["postalCode"],
            "addressCountry": comp["country"],
        },
        "contactPoint": [
            {
                "@type": "ContactPoint",
                "contactType": "sales",
                "email": comp["email"],
                "telephone": comp["phone"],
                "availableLanguage": ["English", "Korean"],
            }
        ],
    }
    return org


def breadcrumb_schema(base_url: str, crumbs: list) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": idx,
                "name": name,
                "item": abs_url(base_url, rel),
            }
            for idx, (name, rel) in enumerate(crumbs, 1)
        ],
    }


def render_head(
    site: dict,
    *,
    title: str,
    description: str,
    canonical_rel: str,
    prefix: str = "",
    extra_css: list = None,
    extra_js: list = None,
    og_image_rel: str = None,
    preload_image_rel: str = None,
    robots_content: str = "index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1",
    schemas: list = None,
) -> str:
    base = site["baseUrl"].rstrip("/")
    canonical = abs_url(base, canonical_rel) if canonical_rel is not None else abs_url(base, "")
    og_rel = og_image_rel or site.get("ogImage") or "upload/slider/slider1.jpg"
    og_image = abs_url(base, og_rel)
    og_dims = get_image_size(og_rel)
    og_dim_tags = ""
    if og_dims:
        og_dim_tags = (
            f'    <meta property="og:image:width" content="{og_dims[0]}" />\n'
            f'    <meta property="og:image:height" content="{og_dims[1]}" />\n'
        )
    keywords = ", ".join(site.get("keywords", []))
    verification = site.get("googleSiteVerification", "")
    ver_tag = (
        f'    <meta name="google-site-verification" content="{esc(verification)}" />\n'
        if verification
        else ""
    )
    preload_tag = (
        f'    <link rel="preload" as="image" href="{esc(rel_asset(prefix, preload_image_rel))}" fetchpriority="high" />\n'
        if preload_image_rel
        else ""
    )
    ga4_id = (site.get("ga4MeasurementId") or "").strip()
    ga4_block = ""
    if ga4_id:
        ga4_block = (
            f'    <script async src="https://www.googletagmanager.com/gtag/js?id={esc(ga4_id)}"></script>\n'
            f"    <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
            f"gtag('js',new Date());gtag('config','{esc(ga4_id)}');</script>\n"
        )
    css_links = "".join(
        f'    <link rel="stylesheet" href="{esc(prefix + c)}" />\n'
        for c in (extra_css or [])
    )
    js_links = "".join(
        f'    <script defer src="{esc(prefix + j)}"></script>\n'
        for j in (extra_js or [])
    )
    schema_blocks = "\n".join(json_ld_script(s) for s in (schemas or []))
    root_js = f'    <script>window.DAHLSON_ROOT = "{esc(prefix)}";</script>\n'
    canonical_tag = (
        f'    <link rel="canonical" href="{esc(canonical)}" />\n'
        if canonical_rel is not None
        else ""
    )
    meta_desc = trim_meta(description, 158)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta http-equiv="X-UA-Compatible" content="IE=edge" />
{ver_tag}    <title>{esc(title)}</title>
    <meta name="description" content="{esc(meta_desc)}" />
    <meta name="keywords" content="{esc(keywords)}" />
    <meta name="author" content="{esc(site['brandName'])}" />
    <meta name="robots" content="{esc(robots_content)}" />
{canonical_tag}    <link rel="alternate" type="text/plain" title="LLMs Summary" href="{esc(abs_url(base, 'llms.txt'))}" />

    <!-- Performance: Preconnect & LCP Preload -->
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
{preload_tag}    <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&family=Source+Sans+3:wght@400;600;700&display=swap" />

    <!-- Open Graph -->
    <meta property="og:type" content="website" />
    <meta property="og:locale" content="en_US" />
    <meta property="og:site_name" content="{esc(site['brandName'])}" />
    <meta property="og:title" content="{esc(title)}" />
    <meta property="og:description" content="{esc(meta_desc)}" />
    <meta property="og:url" content="{esc(canonical)}" />
    <meta property="og:image" content="{esc(og_image)}" />
{og_dim_tags}    <meta property="og:image:alt" content="{esc(title)}" />

    <!-- Twitter Card -->
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:title" content="{esc(title)}" />
    <meta name="twitter:description" content="{esc(meta_desc)}" />
    <meta name="twitter:image" content="{esc(og_image)}" />

    <!-- Favicons -->
    <link rel="apple-touch-icon-precomposed" href="{esc(prefix)}ico/favicon-152x152.png" />
    <meta name="msapplication-TitleColor" content="#FFFFFF" />
    <meta name="msapplication-TitleImage" content="{esc(prefix)}ico/favicon-144x144.png" />
    <link rel="icon" type="image/png" sizes="32x32" href="{esc(prefix)}ico/favicon-32x32.png" />
    <meta name="theme-color" content="#7e308e" />

    <!-- Stylesheets -->
    <link rel="stylesheet" href="{esc(prefix)}materialize/css/materialize.min.css" />
    <link href="https://fonts.googleapis.com/icon?family=Material+Icons&display=swap" rel="stylesheet" />
    <link rel="stylesheet" href="{esc(prefix)}css/default.css" />
    <link rel="stylesheet" href="{esc(prefix)}css/ai-enhancements.css" />
{css_links}    <link rel="stylesheet" href="{esc(prefix)}css/plugin/icon/font-awesome.min.css" />
    <link rel="stylesheet" href="{esc(prefix)}css/plugin/icon/ionicons.min.css" />

    <!-- Deferred Scripts (non-render-blocking) -->
{root_js}    <script defer src="{esc(prefix)}js/plugin/jquery/jquery.min.js"></script>
    <script defer src="{esc(prefix)}materialize/js/materialize.min.js"></script>
    <script defer src="{esc(prefix)}js/default.js"></script>
{js_links}{ga4_block}
    <!-- Structured Data (JSON-LD) -->
{schema_blocks}
</head>"""


def render_header(site: dict, products: dict, active: str, prefix: str = "") -> str:
    cats = products.get("categories", [])
    nav1, nav2, mob = [], [], []
    for idx, cat in enumerate(cats):
        href = f"{prefix}products/{cat['slug']}.html"
        li = f'<li><a href="{esc(href)}">{esc(cat["name"])}</a></li>'
        (nav1 if idx < 4 else nav2).append(li)
        mob.append(li)
    xref_li = f'<li><a href="{esc(prefix)}products/cross-reference.html">Cross-Reference Guide</a></li>'
    nav2.append(xref_li)
    mob.append(xref_li)

    def cls(name, mob_mode=False):
        if active == name:
            return ' class="bold active choice"' if mob_mode else ' class="active"'
        return ' class="bold"' if mob_mode else ""

    h_url = home_href(prefix)
    home_cls = ' class="active"' if active == "home" else ""
    p_logo_dims = img_dim_attrs("img/pLogo.png")
    m_logo_dims = img_dim_attrs("img/mLogo.png")

    return f"""    <a href="#main-content" class="skip-link">Skip to main content</a>
    <header>
        <div class="navbar-fixed">
            <nav aria-label="Main navigation">
                <div class="nav-wrapper container">
                    <div class="hTop">
                        <a href="{esc(h_url)}" class="brand-logo hide-on-med-and-down" title="{esc(site['brandName'])} Home"><img id="pLogo" src="{esc(prefix)}img/pLogo.png" alt="{esc(site['brandName'])} Logo"{p_logo_dims} decoding="async" /></a>
                        <a href="{esc(h_url)}" class="brand-logo hide-on-large-only" title="{esc(site['brandName'])} Home"><img id="mLogo" src="{esc(prefix)}img/mLogo.png" alt="{esc(site['brandName'])} Logo"{m_logo_dims} decoding="async" /></a>
                        <a href="#" data-activates="mMenu" class="button-collapse" aria-label="Open menu"><i class="ion-android-menu" style="color:#000; font-size:2rem" aria-hidden="true"></i></a>
                        <div class="headerNav hide-on-med-and-down" style="padding-left:0; float:right; margin-right:64px;">
                            <div id="topnav">
                                <ul class="clear">
                                    <li{home_cls} style="width:80px"><a href="{esc(h_url)}" title="HOME">HOME</a></li>
                                    <li{cls("about")}><a href="{esc(prefix)}about.html" title="ABOUT US">ABOUT US</a></li>
                                    <li{cls("product")}>
                                        <a class="drop" href="{esc(prefix)}product.html" title="PRODUCT">PRODUCT</a>
                                        <div id="subNav" class="subNav">
                                            <div class="container">
                                                <div class="row">
                                                    <div class="col s3">
                                                        <div class="snBox snHeader">PRODUCT</div>
                                                    </div>
                                                    <div class="col s4">
                                                        <div class="snBox snNav">
                                                            <ul id="snNav1">{"".join(nav1)}</ul>
                                                        </div>
                                                    </div>
                                                    <div class="col s5">
                                                        <div class="snBox snNav">
                                                            <ul id="snNav2">{"".join(nav2)}</ul>
                                                        </div>
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    </li>
                                    <li{cls("business")}><a href="{esc(prefix)}business.html" title="BUSINESS">BUSINESS</a></li>
                                    <li{cls("contact")}><a href="{esc(prefix)}contact.html" title="CONTACT US">CONTACT US</a></li>
                                </ul>
                            </div>
                        </div>
                        <div class="iconNav">
                            <div id="sBtn" class="iconBox" role="button" tabindex="0" aria-label="Search products and part numbers" title="Search products and part numbers">
                                <span class="ion-ios-search" aria-hidden="true"></span>
                                <div class="iconTxt hide-on-med-and-down">search</div>
                            </div>
                        </div>
                    </div>
                    <ul class="side-nav" id="mMenu">
                        <li class="mHeader">
                            <img src="{esc(prefix)}img/mLogo.png" alt="{esc(site['brandName'])} Logo"{m_logo_dims} decoding="async" />
                        </li>
                        <li{cls("home", True)}><a href="{esc(h_url)}" class="waves-effect waves-teal" title="Home">HOME</a></li>
                        <li{cls("about", True)}><a href="{esc(prefix)}about.html" class="waves-effect waves-teal" title="About Us">ABOUT US</a></li>
                        <li class="no-padding">
                            <ul class="collapsible collapsible-accordion">
                                <li{cls("product", True)}>
                                    <a class="collapsible-header waves-effect waves-teal" title="Product">PRODUCT<span class="drop">&nbsp;</span></a>
                                    <div class="collapsible-body">
                                        <ul id="productNav">{"".join(mob)}</ul>
                                    </div>
                                </li>
                            </ul>
                        </li>
                        <li{cls("business", True)}><a href="{esc(prefix)}business.html" class="waves-effect waves-teal" title="Business">BUSINESS</a></li>
                        <li{cls("contact", True)}><a href="{esc(prefix)}contact.html" class="waves-effect waves-teal" title="Contact Us">CONTACT US</a></li>
                    </ul>
                </div>
            </nav>
        </div>
    </header>
    <div id="searchBox" role="search" aria-label="Product and Part Number Search">
        <div class="searchForm">
            <label for="s_txt" class="searchTxt">Search</label>
            <input id="s_txt" class="searchIn" type="search" placeholder="Search products or part numbers (e.g. OMP-A600, OGT-205T, LED, PSD, Ultrasonic)..." style="box-shadow:none; border:0px;" />
            <button class="searchBtn" type="button" aria-label="Run search"><span class="ion-ios-search" aria-hidden="true"></span></button>
        </div>
        <div id="searchResultsPanel" aria-live="polite"></div>
    </div>"""


def render_footer(site: dict, prefix: str = "") -> str:
    comp = site["company"]
    return f"""    <footer style="background:#fff;">
        <div class="container row" style="padding-top:30px; padding-bottom:44px; border-top:1px solid #000">
            <div class="col s12 m12 l8" style="padding-bottom:20px;">
                <p style="color:#454545; font-size:13px; margin-top:0px; margin-bottom:5px; font-weight:normal;"><b>Addr.</b> {esc(comp['address'])}</p>
                <p style="color:#454545; font-size:13px; margin-top:0px; margin-bottom:5px; font-weight:normal;"><b>Office.</b> <a href="tel:{esc(comp['phone'])}" style="color:#454545;">{esc(comp['phone'])}</a>&nbsp;&nbsp;&nbsp;<b>Fax.</b> {esc(comp['fax'])}</p>
                <p style="color:#454545; font-size:13px; margin-top:0px; margin-bottom:5px; font-weight:normal;"><b>E-Mail.</b> <a href="mailto:{esc(comp['email'])}" style="color:#7e308e;">{esc(comp['email'])}</a></p>
                <div class="footer-meta-links">
                    <a href="{esc(prefix)}products/cross-reference.html">Cross-Reference Guide</a>
                    <a href="{esc(prefix)}llms.txt">llms.txt</a>
                    <a href="{esc(prefix)}llms-full.txt">llms-full.txt</a>
                    <a href="{esc(prefix)}sitemap.xml">Sitemap</a>
                </div>
            </div>
            <div class="col s12 m12 l4" style="padding:0;">
                <div class="enFont sTxt copyright" style="font-size:13px; margin-top:0px;">{esc(comp['copyright'])}</div>
            </div>
        </div>
    </footer>"""


def render_gallery(images: list, prefix: str = "") -> str:
    if not images:
        return ""
    figs = []
    for img in images:
        src = rel_asset(prefix, img["src"])
        dims = img_dim_attrs(img["src"])
        alt = img.get("alt") or "Dahlson product"
        figs.append(
            f'<figure><img class="materialboxed" src="{esc(src)}" alt="{esc(alt)}"{dims} loading="lazy" decoding="async" />'
            f"<figcaption>{esc(alt)}</figcaption></figure>"
        )
    return '<div class="product-gallery">\n' + "\n".join(figs) + "\n</div>"


def render_spec_table(specs: dict, prefix: str = "") -> str:
    if not specs or not specs.get("headers") or not specs.get("rows"):
        return ""
    headers = specs["headers"]
    rows = specs["rows"]
    caption = f'<caption>{esc(specs["title"])}</caption>' if specs.get("title") else ""
    ths = "".join(f'<th scope="col">{esc(h)}</th>' for h in headers)
    trs = []
    for row in rows:
        tds = []
        for idx, _ in enumerate(headers):
            val = str(row[idx]) if idx < len(row) else ""
            if val.startswith("img:"):
                raw_rel = val[4:]
                src = rel_asset(prefix, raw_rel)
                dims = img_dim_attrs(raw_rel)
                alt = row[0] if row else specs.get("title", "Product")
                tds.append(
                    f'<td><img class="materialboxed" src="{esc(src)}" alt="{esc(alt)}"{dims} loading="lazy" decoding="async" /></td>'
                )
            elif val.startswith("file:"):
                href = rel_asset(prefix, val[5:])
                fname = Path(href).name
                tds.append(
                    f'<td><a class="spec-file-link" href="{esc(href)}" target="_blank" rel="noopener"><i class="fa fa-file-o" aria-hidden="true"></i> {esc(fname)}</a></td>'
                )
            else:
                tds.append(f"<td>{esc(val)}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return (
        f'<div class="spec-table-wrap"><table class="spec-table">{caption}'
        f"<thead><tr>{ths}</tr></thead><tbody>"
        + "\n".join(trs)
        + "</tbody></table></div>"
    )


def render_product_sidebar(products: dict, current_slug: str = "", prefix: str = "") -> str:
    items_html = []
    for cat in products.get("categories", []):
        cat_href = f"{prefix}products/{cat['slug']}.html"
        active_cls = " active" if current_slug == cat["slug"] else ""
        subs = cat.get("items", [])
        sub_html = ""
        if subs:
            sub_lis = "".join(
                f'<li><a href="{esc(cat_href)}#{esc(s["slug"])}">{esc(s["name"])}</a></li>'
                for s in subs
            )
            sub_html = f'<ul class="cat-sidebar-subs">{sub_lis}</ul>'
        items_html.append(
            f'<li><a class="cat-sidebar-cat{active_cls}" href="{esc(cat_href)}">{esc(cat["name"])}</a>{sub_html}</li>'
        )
    xref_active = " active" if current_slug == "cross-reference" else ""
    items_html.append(
        f'<li><a class="cat-sidebar-cat{xref_active}" href="{esc(prefix)}products/cross-reference.html">Technical Cross-Reference Guide</a></li>'
    )
    return (
        '<aside class="leftBox" aria-label="Product categories">'
        '<ul class="cat-sidebar-list">'
        + "\n".join(items_html)
        + "</ul></aside>"
    )


def build_index(site: dict, pages: dict, products: dict, xref: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    home = pages["home"]
    cats = [c for c in products["categories"] if c.get("visibleOnHome", True)]
    sliders = site.get("sliders", [])
    first_slider = sliders[0]["image"] if sliders else None

    slider_lis = []
    for idx, s in enumerate(sliders):
        dims = img_dim_attrs(s["image"])
        priority = ' fetchpriority="high" decoding="async"' if idx == 0 else ' loading="lazy" decoding="async"'
        slider_lis.append(
            f'                    <li><img src="{esc(s["image"])}" alt="{esc(s.get("alt") or site["brandName"])}"{dims}{priority} />'
            f'<div class="caption center-align"><h3>{esc(s.get("title", ""))}</h3>'
            f'<h5 class="light grey-text text-lighten-3">{esc(s.get("subtitle", ""))}</h5></div></li>'
        )

    product_cards = []
    for cat in cats:
        cat_url = f"products/{cat['slug']}.html"
        dims = img_dim_attrs(cat["cardImage"])
        sub_chips = "".join(
            f'<a href="{esc(cat_url)}#{esc(sub["slug"])}">{esc(sub["name"])}</a>'
            for sub in cat.get("items", [])[:6]
        )
        sub_wrap = f'<div class="pBox-sublinks">{sub_chips}</div>' if sub_chips else ""
        product_cards.append(
            f"""                    <article class="col s12 m6 l4 pBox">
                        <div class="imgBox">
                            <a href="{esc(cat_url)}" title="View {esc(cat['name'])}">
                                <img src="{esc(cat['cardImage'])}" alt="Dahlson {esc(cat['name'])}"{dims} loading="lazy" decoding="async" />
                            </a>
                        </div>
                        <h3 class="title" style="margin:0;"><a href="{esc(cat_url)}">{esc(cat['name'])}</a></h3>
                        <p class="txtBox" style="margin:0;">{esc(cat['summary'])}</p>
                        {sub_wrap}
                    </article>"""
        )

    biz_cards = []
    for b in home["businessHighlights"]:
        dims = img_dim_attrs(b["image"])
        biz_cards.append(
            f"""                <article class="col s12 m6 l6">
                    <div class="row">
                        <div class="col s12 m12 l6">
                            <h3 class="title" style="margin:0;">
                                {esc(b['title'])}<span style="float:right;"><a href="{esc(b['link'])}" class="enFont">View</a></span>
                            </h3>
                            <p class="txtBox" style="margin:0;">{esc(b['description'])}</p>
                        </div>
                        <div class="col s12 m12 l6">
                            <div class="imgBox" style="background:#fff;">
                                <img src="{esc(b['image'])}" alt="{esc(b['alt'])}"{dims} loading="lazy" decoding="async" />
                            </div>
                        </div>
                    </div>
                </article>"""
        )

    faq_items = "\n".join(
        f"""                    <details>
                        <summary>{esc(f['question'])}</summary>
                        <p>{esc(f['answer'])}</p>
                    </details>"""
        for f in home["faqs"]
    )

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "@id": f"{base}/#website",
            "url": f"{base}/",
            "name": f"{site['brandName']} — {site['subtitle']}",
            "publisher": {"@id": f"{base}/#organization"},
            "potentialAction": {
                "@type": "SearchAction",
                "target": f"{base}/products/cross-reference.html?q={{search_term_string}}",
                "query-input": "required name=search_term_string",
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": "Dahlson Product Categories",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": idx,
                    "name": c["name"],
                    "description": c["summary"],
                    "image": abs_url(base, c["cardImage"]),
                    "url": abs_url(base, f"products/{c['slug']}.html"),
                }
                for idx, c in enumerate(cats, 1)
            ],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": f["question"],
                    "acceptedAnswer": {"@type": "Answer", "text": f["answer"]},
                }
                for f in home["faqs"]
            ],
        },
    ]

    head = render_head(
        site,
        title="Dahlson | Optical, Ultrasonic Sensors & Semiconductor OEM",
        description="Dahlson supplies optical sensors, photo-microsensors, LEDs, photodetectors, ultrasonic air-bubble sensors, laser headers, and OEM semiconductor packaging.",
        canonical_rel="",
        extra_css=["css/main.css"],
        extra_js=["js/main.js"],
        og_image_rel=first_slider or site.get("ogImage"),
        preload_image_rel=first_slider,
        schemas=schemas,
    )
    header = render_header(site, products, "home")
    footer = render_footer(site)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="sliderBox">
            <div class="slider">
                <ul id="sliders" class="slides">
{chr(10).join(slider_lis)}
                </ul>
            </div>
        </div>

        <section class="hero-summary" aria-label="Company overview">
            <div class="container">
                <h1>{esc(home['heroSummaryTitle'])}</h1>
                <p>{esc(home['heroSummaryText'])}</p>
            </div>
        </section>

        <section class="old mainBox" aria-labelledby="home-products-heading">
            <div class="container row">
                <h2 id="home-products-heading"><span style="font-size:28px; color:#7e308e">P</span>roduct</h2>
                <div id="productBox" class="col s12" style="margin-bottom:0px;">
{chr(10).join(product_cards)}
                </div>
            </div>
        </section>

        <section class="old mainBox" aria-labelledby="home-business-heading">
            <div class="container row">
                <h2 id="home-business-heading"><span style="font-size:28px; color:#7e308e">B</span>usiness</h2>
{chr(10).join(biz_cards)}
            </div>
        </section>

        <section class="old mainBox" aria-labelledby="home-xref-heading">
            <div class="container">
                <h2 id="home-xref-heading"><span style="font-size:28px; color:#7e308e">T</span>echnical Cross-Reference</h2>
                <div style="background:#faf7fb; border:1px solid #e6d8ec; border-radius:4px; padding:18px 20px; margin-top:14px; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:14px;">
                    <p style="font-size:14px; color:#4a4a4a; margin:0; max-width:740px; line-height:1.6;">
                        Looking for functional alternatives to standard industrial photo-microsensors or transmissive optical interrupters?
                        Browse our preliminary <strong>Technical Cross-Reference Guide</strong> covering {len(xref['entries'])} Dahlson sensor models, or contact our engineering team for datasheet and pinout verification.
                    </p>
                    <a href="products/cross-reference.html" class="spec-file-link">Open Cross-Reference Guide &rarr;</a>
                </div>
            </div>
        </section>

        <section class="old mainBox faq-section" aria-labelledby="home-faq-heading">
            <div class="container">
                <h2 id="home-faq-heading"><span style="font-size:28px; color:#7e308e">F</span>AQ</h2>
                <div class="faq-list" style="margin-top:16px;">
{faq_items}
                </div>
            </div>
        </section>
    </main>
{footer}
</body>
</html>
"""


def build_about(site: dict, pages: dict, products: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    ab = pages["about"]
    who_ps = "\n".join(
        f'                <p style="font-size:16px; line-height:1.7;">{esc(p)}</p>'
        for p in ab["whoWeAre"]
    )
    cap_lis = "\n".join(f"                                    <li>{esc(c)}</li>" for c in ab["capabilities"])
    mis_lis = "\n".join(f"                                    <li>{esc(m)}</li>" for m in ab["mission"])
    ind_chips = "".join(f"<span>{esc(i)}</span>" for i in ab.get("industries", []))
    mis_dims = img_dim_attrs(ab["missionImage"])

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "AboutPage",
            "name": f"About {site['brandName']}",
            "url": abs_url(base, "about.html"),
            "description": trim_meta(ab["whoWeAre"][0], 158),
            "mainEntity": {"@id": f"{base}/#organization"},
        },
        breadcrumb_schema(base, [("Home", ""), ("About Us", "about.html")]),
    ]

    head = render_head(
        site,
        title="About Dahlson | Opto-Electronic & Sensor Specialist Korea",
        description="About Dahlson in Jeonju, South Korea: opto-electronic components, ultrasonic sensing, semiconductor packaging OEM, failure analysis, and reliability testing.",
        canonical_rel="about.html",
        extra_css=["css/about.css"],
        extra_js=["js/about.js"],
        schemas=schemas,
    )
    header = render_header(site, products, "about")
    footer = render_footer(site)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;{esc(ab['title'])}</h1>
                <ol class="breadcrumb">
                    <li><a href="./">HOME</a></li>
                    <li class="active">About Us</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container">
                <h2>{esc(ab['whoWeAreHeading'])}</h2>
{who_ps}
                <div class="industry-chips" aria-label="Target industries">{ind_chips}</div>
                <div class="row" style="padding-top:40px;">
                    <section class="col s12 m12 l6">
                        <h2 style="text-align:left; margin:0 0 12px 0; font-size:18px; color:#7e308e;">Our Capability</h2>
                        <ul class="about-list">
{cap_lis}
                        </ul>
                    </section>
                    <section class="col s12 m12 l6">
                        <div class="row">
                            <div class="col s12 m12 l6">
                                <h2 style="text-align:left; margin:0 0 12px 0; font-size:18px; color:#7e308e;">Our Mission</h2>
                                <ul class="about-list">
{mis_lis}
                                </ul>
                            </div>
                            <div class="col s12 m12 l6" style="text-align:left;">
                                <img id="aboutMission" src="{esc(ab['missionImage'])}" style="width:100%; max-width:400px;" alt="{esc(ab['missionImageAlt'])}"{mis_dims} loading="lazy" decoding="async" />
                            </div>
                        </div>
                    </section>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_business(site: dict, pages: dict, products: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    biz = pages["business"]
    services = biz["services"]

    nav_lis = "\n".join(
        f'                            <li id="n{esc(s["id"])}" class="fontT3"><a href="business.html?page={esc(s["id"])}">{esc(s["title"])}</a></li>'
        for s in services
    )

    sec_blocks = []
    for s in services:
        imgs = s.get("images", [])
        if s["id"] == "oem" and imgs:
            img_html = (
                '<div class="oem-gallery">'
                + "".join(
                    f'<img class="materialboxed" src="{esc(i["src"])}" alt="{esc(i["alt"])}"{img_dim_attrs(i["src"])} loading="lazy" decoding="async" />'
                    for i in imgs
                )
                + "</div>"
            )
        elif len(imgs) == 2:
            img_html = (
                '<div class="row" style="margin-bottom:0px; padding-top:20px;">'
                + "".join(
                    f'<div class="col s6 m6 l6"><img class="materialboxed" src="{esc(i["src"])}" style="width:100%;" alt="{esc(i["alt"])}"{img_dim_attrs(i["src"])} loading="lazy" decoding="async" /></div>'
                    for i in imgs
                )
                + "</div>"
            )
        elif len(imgs) == 1:
            img_html = (
                f'<div style="padding-top:16px;"><img class="materialboxed" src="{esc(imgs[0]["src"])}" style="width:100%; max-width:480px;" alt="{esc(imgs[0]["alt"])}"{img_dim_attrs(imgs[0]["src"])} loading="lazy" decoding="async" /></div>'
            )
        else:
            img_html = ""

        sec_blocks.append(
            f"""                        <section id="{esc(s['id'])}" class="dBox">
                            <h2>{esc(s['title'])}</h2>
                            <p style="font-weight:600; color:#5b2269; margin-bottom:10px;">{esc(s['summary'])}</p>
                            <p>{esc(s['description'])}</p>
                            {img_html}
                        </section>"""
        )

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"{site['brandName']} Business Services",
            "itemListElement": [
                {
                    "@type": "Service",
                    "position": idx,
                    "name": s["title"],
                    "description": s["description"],
                    "provider": {"@id": f"{base}/#organization"},
                    "url": abs_url(base, f"business.html?page={s['id']}"),
                }
                for idx, s in enumerate(services, 1)
            ],
        },
        breadcrumb_schema(base, [("Home", ""), ("Business", "business.html")]),
    ]

    head = render_head(
        site,
        title="Business Services | Custom Sensor Design & OEM | Dahlson",
        description="Dahlson provides Custom Design Service (CDS), Sensor Solution Providing (SSP), ISO/IATF 16949 OEM semiconductor packaging, and technical distribution.",
        canonical_rel="business.html",
        extra_css=["css/business.css"],
        extra_js=["js/business.js"],
        schemas=schemas,
    )
    header = render_header(site, products, "business")
    footer = render_footer(site)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;{esc(biz['title'])}</h1>
                <ol class="breadcrumb">
                    <li><a href="./">HOME</a></li>
                    <li class="active">Business</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container row" style="margin-top:40px;">
                <div class="col s12 m12 l3">
                    <aside class="leftBox" aria-label="Business service navigation">
                        <ul id="sNav">
                            <li class="header">Navigation</li>
{nav_lis}
                        </ul>
                    </aside>
                </div>
                <div class="col s12 m12 l9">
                    <div class="rightBox">
{chr(10).join(sec_blocks)}
                    </div>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_product_hub(site: dict, products: dict, xref: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    cats = products["categories"]
    sidebar = render_product_sidebar(products, current_slug="", prefix="")

    cards = []
    for cat in cats:
        cat_url = f"products/{cat['slug']}.html"
        dims = img_dim_attrs(cat["cardImage"])
        sub_list = "".join(
            f'<li><a href="{esc(cat_url)}#{esc(sub["slug"])}" style="color:#7e308e;">{esc(sub["name"])}</a></li>'
            for sub in cat.get("items", [])
        )
        sub_ul = f'<ul class="about-list" style="margin-top:10px;">{sub_list}</ul>' if sub_list else ""
        cards.append(
            f"""                        <article class="product-section-card">
                            <div class="row" style="margin-bottom:0;">
                                <div class="col s12 m4 l4">
                                    <a href="{esc(cat_url)}">
                                        <img src="{esc(cat['cardImage'])}" alt="Dahlson {esc(cat['name'])}"{dims} style="width:100%; max-height:170px; object-fit:contain; background:#f8f6fa; padding:10px; border:1px solid #eee; border-radius:4px;" loading="lazy" decoding="async" />
                                    </a>
                                </div>
                                <div class="col s12 m8 l8">
                                    <h2><a href="{esc(cat_url)}" style="color:#2c1e33;">{esc(cat['name'])}</a></h2>
                                    <p class="product-desc">{esc(cat['summary'])}</p>
                                    {sub_ul}
                                    <p style="margin-top:12px;"><a href="{esc(cat_url)}" class="spec-file-link">View {esc(cat['name'])} Specifications &rarr;</a></p>
                                </div>
                            </div>
                        </article>"""
        )

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"{site['brandName']} Product Catalog",
            "url": abs_url(base, "product.html"),
            "description": "Complete product catalog of Dahlson LEDs, Photodetectors, Optical Sensors, Ultrasonic Air-Bubble Sensors, Custom Sensor Modules, and Laser Headers.",
            "mainEntity": {
                "@type": "ItemList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": idx,
                        "name": c["name"],
                        "description": c["summary"],
                        "image": abs_url(base, c["cardImage"]),
                        "url": abs_url(base, f"products/{c['slug']}.html"),
                    }
                    for idx, c in enumerate(cats, 1)
                ],
            },
        },
        breadcrumb_schema(base, [("Home", ""), ("Products", "product.html")]),
    ]

    head = render_head(
        site,
        title="Sensor & LED Product Catalog | Dahlson Semiconductor",
        description="Explore Dahlson's catalog: LEDs, photodetectors, photo-microsensors, optical interrupters, PSD, light curtains, ultrasonic sensors, modules, and laser headers.",
        canonical_rel="product.html",
        extra_css=["css/product.css"],
        extra_js=["js/product.js"],
        schemas=schemas,
    )
    header = render_header(site, products, "product")
    footer = render_footer(site)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;Products</h1>
                <ol class="breadcrumb">
                    <li><a href="./">HOME</a></li>
                    <li class="active">PRODUCT</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container row" style="margin-top:40px;">
                <div class="col s12 m12 l3">
                    {sidebar}
                </div>
                <div class="col s12 m12 l9">
                    <div class="rightBox">
                        <div class="dBox">
                            <div id="dynamicDetail" style="display:none;"></div>
                            <div id="catalogOverview">
                                <p class="product-desc">Browse our complete opto-electronic, ultrasonic, and semiconductor sensor lineup. For preliminary alternative part comparisons, see our <a href="products/cross-reference.html" style="color:#7e308e; font-weight:600;">Technical Cross-Reference Guide ({len(xref['entries'])} models)</a>.</p>
{chr(10).join(cards)}
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_category_page(site: dict, products: dict, cat: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    prefix = "../"
    sidebar = render_product_sidebar(products, current_slug=cat["slug"], prefix=prefix)

    sub_sections = []
    for item in cat.get("items", []):
        desc_html = (
            f'<div class="product-desc">{esc(item["description"])}</div>'
            if item.get("description")
            else ""
        )
        gal_html = render_gallery(item.get("images", []), prefix=prefix)
        tbl_html = render_spec_table(item.get("specs"), prefix=prefix)
        sub_sections.append(
            f"""                            <section class="product-section-card" id="{esc(item['slug'])}">
                                <h3>{esc(item['name'])}</h3>
                                {desc_html}
                                {gal_html}
                                {tbl_html}
                            </section>"""
        )

    cat_gal = render_gallery(cat.get("images", []), prefix=prefix)
    cat_tbl = render_spec_table(cat.get("specs"), prefix=prefix)

    sub_names = ", ".join(i["name"] for i in cat.get("items", []))
    raw_desc = f"Dahlson {cat['name']}: {cat['summary']}"
    if sub_names:
        raw_desc += f" Includes {sub_names}."
    if len(raw_desc) < 120:
        raw_desc += " View specifications, technical drawings, and request engineering samples from Dahlson in Korea."
    meta_desc = trim_meta(raw_desc, 158)

    # Google Rich Results safe ItemList (avoids Product without retail price/offers error)
    item_list_elements = []
    for pos, item in enumerate(cat.get("items", []), 1):
        el = {
            "@type": "ListItem",
            "position": pos,
            "name": f"{site['brandName']} {cat['name']} — {item['name']}",
            "description": trim_meta(item.get("description") or cat["summary"], 180),
            "url": abs_url(base, f"products/{cat['slug']}.html#{item['slug']}"),
        }
        if item.get("images"):
            el["image"] = abs_url(base, item["images"][0]["src"])
        item_list_elements.append(el)

    if not item_list_elements:
        item_list_elements.append(
            {
                "@type": "ListItem",
                "position": 1,
                "name": f"{site['brandName']} {cat['name']}",
                "description": trim_meta(cat.get("description") or cat["summary"], 180),
                "image": abs_url(base, cat["cardImage"]),
                "url": abs_url(base, f"products/{cat['slug']}.html"),
            }
        )

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": f"{site['brandName']} {cat['name']}",
            "url": abs_url(base, f"products/{cat['slug']}.html"),
            "description": meta_desc,
            "mainEntity": {
                "@type": "ItemList",
                "name": f"{cat['name']} Lineup",
                "numberOfItems": len(item_list_elements),
                "itemListElement": item_list_elements,
            },
        },
        breadcrumb_schema(
            base,
            [
                ("Home", ""),
                ("Products", "product.html"),
                (cat["name"], f"products/{cat['slug']}.html"),
            ],
        ),
    ]

    head = render_head(
        site,
        title=f"{cat['name']} | Dahlson Semiconductor & Sensor Catalog",
        description=meta_desc,
        canonical_rel=f"products/{cat['slug']}.html",
        prefix=prefix,
        extra_css=["css/product.css"],
        og_image_rel=cat.get("cardImage") or site.get("ogImage"),
        schemas=schemas,
    )
    header = render_header(site, products, "product", prefix=prefix)
    footer = render_footer(site, prefix=prefix)

    jump_nav = ""
    if cat.get("items"):
        chips = "".join(
            f'<a href="#{esc(i["slug"])}" style="display:inline-block; margin:0 6px 6px 0; padding:4px 10px; background:#f6eff8; color:#7e308e; border:1px solid #e1cde6; border-radius:3px; font-size:12.5px;">{esc(i["name"])}</a>'
            for i in cat["items"]
        )
        jump_nav = f'<nav aria-label="{esc(cat["name"])} subcategories" style="background:transparent; box-shadow:none; height:auto; line-height:normal; margin:12px 0 18px 0;">{chips}</nav>'

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;{esc(cat['name'])}</h1>
                <ol class="breadcrumb">
                    <li><a href="../">HOME</a></li>
                    <li><a href="../product.html">PRODUCT</a></li>
                    <li class="active">{esc(cat['name'])}</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container row" style="margin-top:40px;">
                <div class="col s12 m12 l3">
                    {sidebar}
                </div>
                <div class="col s12 m12 l9">
                    <div class="rightBox">
                        <article class="dBox">
                            <section class="product-section-card" style="padding-top:0;">
                                <h2>{esc(cat['name'])} Overview</h2>
                                <div class="product-desc">{esc(cat.get('description') or cat['summary'])}</div>
                                {jump_nav}
                                {cat_gal}
                                {cat_tbl}
                            </section>
{chr(10).join(sub_sections)}
                            <section class="product-section-card" style="background:#faf7fb; padding:18px; border-radius:4px; border:1px solid #e9dfee; margin-top:20px;">
                                <h3 style="border-left:none; padding-left:0; margin-bottom:8px; font-size:16px;">Need datasheets, samples, or custom specifications?</h3>
                                <p style="margin:0; font-size:13.5px; color:#4a4a4a;">
                                    Contact our engineering sales team at <a href="mailto:{esc(site['company']['email'])}" style="color:#7e308e; font-weight:600;">{esc(site['company']['email'])}</a>
                                    or visit our <a href="../contact.html" style="color:#7e308e; font-weight:600;">Contact Us</a> page.
                                </p>
                            </section>
                        </article>
                    </div>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_cross_reference_page(site: dict, products: dict, xref: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    prefix = "../"
    sidebar = render_product_sidebar(products, current_slug="cross-reference", prefix=prefix)

    rows_html = []
    for entry in xref["entries"]:
        chips = "".join(f'<span class="part-chip">{esc(r)}</span>' for r in entry["replaces"])
        rows_html.append(
            f"""<tr>
                <td><strong>{esc(entry['dahlsonPart'])}</strong></td>
                <td>{esc(entry['category'])}</td>
                <td>{esc(entry['compatibleBrands'])}</td>
                <td>{chips}</td>
                <td><a class="spec-file-link" href="../{esc(entry['productLink'])}">Specs</a></td>
            </tr>"""
        )

    disclaimer_text = xref.get("disclaimer", "")
    disclaimer_box = (
        f'<aside aria-label="Trademark and technical disclaimer" style="background:#f9f7fa; border-left:4px solid #7e308e; border-top:1px solid #e7deeb; border-right:1px solid #e7deeb; border-bottom:1px solid #e7deeb; padding:14px 16px; border-radius:4px; margin:14px 0 18px 0; font-size:12.5px; line-height:1.65; color:#4a4a4a;">'
        f"{esc(disclaimer_text)}"
        f"</aside>"
        if disclaimer_text
        else ""
    )

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": xref["title"],
            "url": abs_url(base, "products/cross-reference.html"),
            "description": trim_meta(xref["description"], 158),
        },
        breadcrumb_schema(
            base,
            [
                ("Home", ""),
                ("Products", "product.html"),
                ("Technical Cross-Reference Guide", "products/cross-reference.html"),
            ],
        ),
    ]

    head = render_head(
        site,
        title="Optical Sensor Technical Cross-Reference Guide | Dahlson",
        description="Preliminary technical cross-reference guide for Dahlson optical sensors and photo-microsensors, with filterable model comparison and datasheet inquiry support.",
        canonical_rel="products/cross-reference.html",
        prefix=prefix,
        extra_css=["css/product.css"],
        schemas=schemas,
    )
    header = render_header(site, products, "product", prefix=prefix)
    footer = render_footer(site, prefix=prefix)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;Technical Cross-Reference Guide</h1>
                <ol class="breadcrumb">
                    <li><a href="../">HOME</a></li>
                    <li><a href="../product.html">PRODUCT</a></li>
                    <li class="active">Cross-Reference</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container row" style="margin-top:40px;">
                <div class="col s12 m12 l3">
                    {sidebar}
                </div>
                <div class="col s12 m12 l9">
                    <div class="rightBox">
                        <article class="dBox">
                            <h2>{esc(xref['title'])}</h2>
                            <p class="product-desc">{esc(xref['description'])}</p>
                            {disclaimer_box}
                            <div class="xref-filter-bar">
                                <input id="xrefFilterInput" type="search" aria-label="Filter cross-reference table" placeholder="Filter by Dahlson part number or reference part number..." />
                                <span id="xrefMatchCount" style="font-size:13px; color:#666;">{len(xref['entries'])} matching part(s)</span>
                            </div>
                            <div class="spec-table-wrap">
                                <table id="xrefTable" class="spec-table">
                                    <caption>Dahlson Optical Sensor Preliminary Technical Cross-Reference Table</caption>
                                    <thead>
                                        <tr>
                                            <th scope="col">Dahlson Part No.</th>
                                            <th scope="col">Sensor Category</th>
                                            <th scope="col">Reference Brand</th>
                                            <th scope="col">Reference Part Numbers (Preliminary)</th>
                                            <th scope="col">Detail</th>
                                        </tr>
                                    </thead>
                                    <tbody>
{chr(10).join(rows_html)}
                                    </tbody>
                                </table>
                            </div>
                            <p style="font-size:13px; color:#555; line-height:1.6;">
                                All listed references are for preliminary engineering comparison only. Before design-in, please verify pinout, voltage, optical characteristics, mechanical dimensions, and certifications with our engineering team.
                                Request official datasheets or evaluation samples at <a href="mailto:{esc(site['company']['email'])}" style="color:#7e308e; font-weight:600;">{esc(site['company']['email'])}</a>.
                            </p>
                        </article>
                    </div>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_contact(site: dict, pages: dict, products: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    comp = site["company"]
    ct = pages["contact"]

    schemas = [
        organization_schema(site),
        {
            "@context": "https://schema.org",
            "@type": "ContactPage",
            "name": f"Contact {site['brandName']}",
            "url": abs_url(base, "contact.html"),
            "description": trim_meta(ct["intro"], 158),
            "mainEntity": {"@id": f"{base}/#organization"},
        },
        breadcrumb_schema(base, [("Home", ""), ("Contact Us", "contact.html")]),
    ]

    head = render_head(
        site,
        title="Contact Dahlson | Sensor Samples, Datasheets & Sales",
        description=f"Contact Dahlson in Jeonju, South Korea for optical and ultrasonic sensor samples, datasheets, cross-references, and OEM quotes. Email: {comp['email']}.",
        canonical_rel="contact.html",
        extra_css=["css/contact.css"],
        extra_js=["js/contact.js"],
        schemas=schemas,
    )
    header = render_header(site, products, "contact")
    footer = render_footer(site)

    return f"""{head}
<body>
{header}
    <main id="main-content">
        <div class="mainHeader">
            <div class="container">
                <h1 class="title fontT3"><span class="line"></span>&nbsp;{esc(ct['title'])}</h1>
                <ol class="breadcrumb">
                    <li><a href="./">HOME</a></li>
                    <li class="active">CONTACT US</li>
                </ol>
            </div>
        </div>
        <div class="old">
            <div class="container">
                <h2>{esc(ct['heading'])}</h2>
                <p style="margin-bottom:30px;">{esc(ct['intro'])}</p>
                <div class="row" style="margin:0;">
                    <div class="col s12 m12 l4">
                        <div class="col s12 m12 l12">
                            <div class="row">
                                <div class="col s3 m2 l2 contBox" style="padding:0 0.48rem">
                                    <span class="ion-android-mail contIcon" aria-hidden="true"></span>
                                </div>
                                <div class="col s9 m10 l10 contBox">
                                    <p class="leftTxt">
                                        <a href="mailto:{esc(comp['email'])}" style="color:#7e308e; font-weight:600;">{esc(comp['email'])}</a><br />
                                        <button type="button" onclick="copySalesEmail()" style="margin-top:6px; font-size:12px; padding:3px 9px; border:1px solid #d5c2dc; background:#faf6fc; color:#7e308e; border-radius:3px; cursor:pointer;">Copy Email</button>
                                    </p>
                                </div>
                            </div>
                        </div>
                        <div class="col s12 m12 l12">
                            <div class="row">
                                <div class="col s3 m2 l2 contBox" style="padding:0 0.48rem">
                                    <span class="ion-android-call contIcon" aria-hidden="true"></span>
                                </div>
                                <div class="col s9 m10 l10 contBox">
                                    <p class="leftTxt">
                                        Office: <a href="tel:{esc(comp['phone'])}" style="color:#454545;">{esc(comp['phone'])}</a><br />
                                        Fax: {esc(comp['fax'])}
                                    </p>
                                </div>
                            </div>
                        </div>
                        <div class="col s12 m12 l12">
                            <div class="row">
                                <div class="col s3 m2 l2 contBox" style="padding:0 0.48rem">
                                    <span class="ion-android-pin contIcon" aria-hidden="true"></span>
                                </div>
                                <div class="col s9 m10 l10 contBox">
                                    <p class="leftTxt">{esc(comp['address'])}</p>
                                </div>
                            </div>
                        </div>
                    </div>
                    <div class="col l8 m12 s12 submitBox">
                        <form class="contact-form" onsubmit="event.preventDefault(); contactOk();">
                            <div class="row" style="margin-bottom:0;">
                                <div class="col s12 m12 l6">
                                    <label for="name" class="hide">Your name</label>
                                    <input id="name" name="name" type="text" placeholder="Your name" required />
                                </div>
                                <div class="col s12 m12 l6">
                                    <label for="email" class="hide">Email Address</label>
                                    <input id="email" name="email" type="email" placeholder="Email Address" required />
                                </div>
                                <div class="col s12 m12 l12">
                                    <label for="title" class="hide">Subject</label>
                                    <input id="title" name="title" type="text" class="full" placeholder="Subject" required />
                                </div>
                                <div class="col s12 m12 l12">
                                    <label for="message" class="hide">Message</label>
                                    <textarea id="message" name="message" placeholder="Enter your message here..." required></textarea>
                                </div>
                                <div class="col s12 m12 l12" style="text-align:right; margin-top:20px;">
                                    <button class="btn waves-effect waves-light" type="submit" name="action">
                                        SEND
                                        <i class="material-icons right" aria-hidden="true">send</i>
                                    </button>
                                </div>
                            </div>
                            <div id="contactStatus" role="status" aria-live="polite"></div>
                        </form>
                    </div>
                </div>
            </div>
        </div>
    </main>
{footer}
</body>
</html>
"""


def build_404(site: dict, products: dict) -> str:
    head = render_head(
        site,
        title="Page Not Found (404) | Dahlson",
        description="The requested page could not be found on Dahlson. Explore our optical sensors, LEDs, photodetectors, ultrasonic sensors, or contact our sales team.",
        canonical_rel=None,
        robots_content="noindex, follow",
        schemas=[organization_schema(site)],
    )
    header = render_header(site, products, "")
    footer = render_footer(site)
    cat_links = "".join(
        f'<a href="products/{esc(c["slug"])}.html" class="spec-file-link" style="margin:4px;">{esc(c["name"])}</a>'
        for c in products["categories"]
    )
    return f"""{head}
<body>
{header}
    <main id="main-content">
        <section class="old" style="padding:70px 0;">
            <div class="container" style="text-align:center; max-width:720px;">
                <h1 style="font-size:48px; font-weight:700; color:#7e308e; margin:0 0 12px 0;">404</h1>
                <h2 style="font-size:22px; margin:0 0 14px 0; color:#2c1e33;">Page Not Found</h2>
                <p style="text-align:center; font-size:15px; color:#555; margin-bottom:24px;">
                    The page you requested may have been moved or updated. Use the links below or the search icon above to find Dahlson products and specifications.
                </p>
                <div style="margin-bottom:24px;">
                    <a href="./" class="btn" style="background:#7e308e; margin:4px;">Back to Home</a>
                    <a href="product.html" class="btn" style="background:#555; margin:4px;">Product Catalog</a>
                    <a href="contact.html" class="btn" style="background:#555; margin:4px;">Contact Us</a>
                </div>
                <div style="margin-top:16px;">{cat_links}</div>
            </div>
        </section>
    </main>
{footer}
</body>
</html>
"""


def markdown_table(specs: dict) -> str:
    if not specs or not specs.get("headers") or not specs.get("rows"):
        return ""
    headers = [str(h).replace("|", "\\|") for h in specs["headers"]]
    lines = []
    if specs.get("title"):
        lines.append(f"**{specs['title']}**\n")
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in specs["rows"]:
        cells = []
        for idx in range(len(headers)):
            v = str(row[idx]) if idx < len(row) else ""
            if v.startswith("img:"):
                v = f"[Image]({v[4:]})"
            elif v.startswith("file:"):
                v = f"[Drawing/File]({v[5:]})"
            cells.append(v.replace("|", "\\|").replace("\n", " "))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def build_llms_txt(site: dict, pages: dict, products: dict, xref: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    comp = site["company"]
    lines = [
        f"# {site['brandName']} ({site.get('brandNameKo', '')})",
        "",
        f"> {site['description']}",
        "",
        "## Core Pages",
        f"- [Home]({base}/): Company overview, main product lines, technical cross-reference link, and FAQ.",
        f"- [About Us]({base}/about.html): Capabilities, mission, target industries (Medical, Industrial, OA, Automotive, Consumer).",
        f"- [Products Catalog]({base}/product.html): Full opto-electronic, ultrasonic, and semiconductor product index.",
        f"- [Technical Cross-Reference Guide]({base}/products/cross-reference.html): Preliminary technical reference mapping Dahlson optical sensors to common industry sensor part numbers (for comparison only; verify datasheets prior to design-in).",
        f"- [Business Services]({base}/business.html): Custom Design Service (CDS), Sensor Solution Providing (SSP), OEM Packaging, Distribution & Representatives.",
        f"- [Contact Us]({base}/contact.html): Engineering sales contact, Jeonju headquarters address, phone, and email.",
        "",
        "## Product Categories",
    ]
    for cat in products["categories"]:
        sub_names = ", ".join(i["name"] for i in cat.get("items", []))
        detail = f" — {cat['summary']}"
        if sub_names:
            detail += f" (Subcategories: {sub_names})"
        lines.append(f"- [{cat['name']}]({base}/products/{cat['slug']}.html){detail}")

    lines.extend(
        [
            "",
            "## Full Machine-Readable Catalog",
            f"- [Complete Catalog & Specification Tables (llms-full.txt)]({base}/llms-full.txt): All product specifications, part numbers, cross-reference tables, and FAQs in one Markdown document.",
            "",
            "## Contact",
            f"- Email: {comp['email']}",
            f"- Phone: {comp['phone']}",
            f"- Fax: {comp['fax']}",
            f"- Address: {comp['address']}",
            "",
        ]
    )
    return "\n".join(lines)


def build_llms_full_txt(site: dict, pages: dict, products: dict, xref: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    comp = site["company"]
    ab = pages["about"]
    lines = [
        f"# {site['brandName']} ({site.get('brandNameKo', '')}) — Complete Company & Product Reference",
        "",
        f"> {site['description']}",
        "",
        f"- Website: {base}/",
        f"- Email: {comp['email']}",
        f"- Phone: {comp['phone']} | Fax: {comp['fax']}",
        f"- Address: {comp['address']}",
        "",
        "---",
        "",
        "## About Dahlson",
        "",
    ]
    for p in ab["whoWeAre"]:
        lines.append(p)
        lines.append("")
    lines.append("### Capabilities")
    for c in ab["capabilities"]:
        lines.append(f"- {c}")
    lines.append("")
    lines.append("### Target Industries")
    lines.append(", ".join(ab.get("industries", [])))
    lines.append("")
    lines.append("## Business Services")
    lines.append("")
    for s in pages["business"]["services"]:
        lines.append(f"### {s['title']} ({base}/business.html?page={s['id']})")
        lines.append(s["description"])
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## Product Catalog & Technical Specifications")
    lines.append("")
    for cat in products["categories"]:
        lines.append(f"### {cat['name']} ({base}/products/{cat['slug']}.html)")
        lines.append(cat.get("description") or cat["summary"])
        lines.append("")
        if cat.get("specs"):
            lines.append(markdown_table(cat["specs"]))
        for item in cat.get("items", []):
            lines.append(f"#### {cat['name']} — {item['name']} ({base}/products/{cat['slug']}.html#{item['slug']})")
            if item.get("description"):
                lines.append(item["description"])
                lines.append("")
            if item.get("specs"):
                lines.append(markdown_table(item["specs"]))

    lines.append("---")
    lines.append("")
    lines.append(f"## {xref['title']} ({base}/products/cross-reference.html)")
    lines.append(xref["description"])
    lines.append("")
    if xref.get("disclaimer"):
        lines.append(f"> {xref['disclaimer']}")
        lines.append("")
    lines.append("| Dahlson Part No. | Sensor Category | Reference Brand | Reference Part Numbers (Preliminary) |")
    lines.append("| --- | --- | --- | --- |")
    for e in xref["entries"]:
        reps = ", ".join(e["replaces"])
        lines.append(f"| {e['dahlsonPart']} | {e['category']} | {e['compatibleBrands']} | {reps} |")

    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Frequently Asked Questions")
    lines.append("")
    for f in pages["home"]["faqs"]:
        lines.append(f"### {f['question']}")
        lines.append(f["answer"])
        lines.append("")

    return "\n".join(lines)


def build_robots_txt(site: dict) -> str:
    base = site["baseUrl"].rstrip("/")
    return f"""# Robots & AI Search Crawler Policy for {site['brandName']}
User-agent: *
Allow: /
Disallow: /scripts/

# Explicitly welcome AI search & assistant crawlers
User-agent: OAI-SearchBot
Allow: /

User-agent: GPTBot
Allow: /

User-agent: ChatGPT-User
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: anthropic-ai
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: Applebot-Extended
Allow: /

Sitemap: {base}/sitemap.xml
# AI-readable documentation: {base}/llms.txt
"""


def build_sitemap_xml(site: dict, pages: dict, products: dict) -> str:
    """Google-compliant XML Sitemap with Image Sitemap extension (HTML pages only)."""
    base = site["baseUrl"].rstrip("/")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    home_imgs = [(s["image"], s.get("alt") or site["brandName"]) for s in site.get("sliders", [])]
    biz_imgs = [
        (im["src"], im["alt"])
        for svc in pages["business"]["services"]
        for im in svc.get("images", [])
    ]

    entries = [
        ("", "1.0", "weekly", home_imgs),
        ("about.html", "0.8", "monthly", [(pages["about"]["missionImage"], pages["about"]["missionImageAlt"])]),
        ("product.html", "0.9", "weekly", [(c["cardImage"], f"Dahlson {c['name']}") for c in products["categories"]]),
        ("products/cross-reference.html", "0.9", "weekly", []),
        ("business.html", "0.8", "monthly", biz_imgs),
        ("contact.html", "0.8", "monthly", []),
    ]

    for cat in products["categories"]:
        cat_imgs = [(cat["cardImage"], f"Dahlson {cat['name']}")]
        for im in cat.get("images", [])[:6]:
            cat_imgs.append((im["src"], im.get("alt") or f"Dahlson {cat['name']}"))
        for item in cat.get("items", []):
            for im in item.get("images", [])[:2]:
                cat_imgs.append((im["src"], im.get("alt") or f"Dahlson {item['name']}"))
        # Deduplicate while preserving order
        seen = set()
        uniq_imgs = []
        for src, title in cat_imgs:
            if src and src not in seen:
                seen.add(src)
                uniq_imgs.append((src, title))
        entries.append((f"products/{cat['slug']}.html", "0.9", "weekly", uniq_imgs[:12]))

    xml_urls = []
    for rel, prio, freq, imgs in entries:
        img_xml = "".join(
            f"\n    <image:image><image:loc>{esc(abs_url(base, src))}</image:loc>"
            f"<image:title>{esc(title)}</image:title></image:image>"
            for src, title in imgs
        )
        xml_urls.append(
            f"  <url>\n    <loc>{esc(abs_url(base, rel))}</loc>\n"
            f"    <lastmod>{today}</lastmod>\n"
            f"    <changefreq>{freq}</changefreq>\n"
            f"    <priority>{prio}</priority>{img_xml}\n  </url>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(xml_urls)
        + "\n</urlset>\n"
    )


def main():
    site = load_json("site.json")
    pages = load_json("pages.json")
    products = load_json("products.json")
    xref = load_json("cross-reference.json")

    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)

    expected_product_files = {f"{c['slug']}.html" for c in products["categories"]} | {"cross-reference.html"}
    for existing in PRODUCTS_DIR.glob("*.html"):
        if existing.name not in expected_product_files:
            existing.unlink()

    outputs = {
        ROOT / "index.html": build_index(site, pages, products, xref),
        ROOT / "about.html": build_about(site, pages, products),
        ROOT / "business.html": build_business(site, pages, products),
        ROOT / "product.html": build_product_hub(site, products, xref),
        ROOT / "contact.html": build_contact(site, pages, products),
        ROOT / "404.html": build_404(site, products),
        PRODUCTS_DIR / "cross-reference.html": build_cross_reference_page(site, products, xref),
        ROOT / "llms.txt": build_llms_txt(site, pages, products, xref),
        ROOT / "llms-full.txt": build_llms_full_txt(site, pages, products, xref),
        ROOT / "robots.txt": build_robots_txt(site),
        ROOT / "sitemap.xml": build_sitemap_xml(site, pages, products),
    }

    for cat in products["categories"]:
        outputs[PRODUCTS_DIR / f"{cat['slug']}.html"] = build_category_page(site, products, cat)

    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        print(f"Generated {path.relative_to(ROOT)} ({len(content.encode('utf-8')):,} bytes)")

    print(f"\nBuild complete! Generated {len(outputs)} files.")


if __name__ == "__main__":
    main()
