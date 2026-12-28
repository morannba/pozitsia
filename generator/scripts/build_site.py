"""Build static model+year pages from the aggregate JSON made by aggregate.py.

Usage: build_site.py AGG_JSON OUT_DIR [--site-url https://example.co.il] [--lead-endpoint off]
Pages: index.html, <slug>/index.html (model hub), <slug>/<year>.html, sitemap.xml, robots.txt, style.css
"""
from urllib.parse import quote
import argparse, datetime, html, json, os, re
from collections import Counter

ap = argparse.ArgumentParser()
ap.add_argument("agg"); ap.add_argument("out")
ap.add_argument("--site-url", default="https://example.co.il")
ap.add_argument("--site-name", default="תיק רכב")
ap.add_argument("--lead-endpoint", default="", help="lead forms post to Web3Forms; pass 'off' for a preview build that sends nothing")
ap.add_argument("--chat-endpoint", default="", help="POST URL of the model Q&A chat; no chat box when empty")
ap.add_argument("--contact-email", default="", help="contact address shown on the privacy page")
ap.add_argument("--gtm-id", default="", help="Google Tag Manager container id, e.g. GTM-XXXXXXX")
ap.add_argument("--ga-id", default="", help="GA4 measurement id, e.g. G-XXXXXXX")
ap.add_argument("--articles", default="", help="dir of long-tail article JSON files (see longtail.py)")
ap.add_argument("--images", default="", help="images.json: {slug: {file, credit, license, source}}; files copied under img/")
ap.add_argument("--indexable", default="", help="file with the URLs open to Google, one per line; every other page gets noindex and stays out of the sitemap (gradual waves)")
ap.add_argument("--no-segment-years", action="store_true", help="skip segment x year pages (staged rollout)")
ap.add_argument("--new-images", default="", help="new_images.json: current-generation photos for new/ pages (files under img/)")
ap.add_argument("--new-cars", default="", help="new_cars.json from newcars.py: adds new/ pages (price lists + deliveries)")
ap.add_argument("--prev", default="", help="currently published site dir: keeps datePublished, keeps old pages' date when nothing but the date changed, keeps old comparison pairs")
a = ap.parse_args()
D = json.load(open(a.agg, encoding="utf-8"))
BASE = {int(k): v for k, v in D["baseline"].items()}
MODELS = D["models"]
BY_SLUG_ALL = {m["slug"]: m for m in MODELS}
TODAY = datetime.date.today()
NEW = json.load(open(a.new_cars, encoding="utf-8")) if a.new_cars else None    # new-car pages (newcars.py)
IMAGES = json.load(open(a.images, encoding="utf-8")) if a.images and os.path.exists(a.images) else {}
NEW_BY_SLUG = {nm["slug"]: nm for nm in NEW["models"]} if NEW else {}
NEW_IMAGES = json.load(open(a.new_images, encoding="utf-8")) if a.new_images and os.path.exists(a.new_images) else {}

def figure(m, cls="hero", y=None):
    """Model photo with license credit, or nothing until images.json has one."""
    im = IMAGES.get(m["slug"])
    if not im:
        return ""
    alt = f"{name(m)} {y}" if y else f"{name(m)} יד 2"
    return (f'<figure class="{cls}"><img src="../img/{e(im["file"])}" alt="{e(alt)}" width="1200" height="675" loading="{"eager" if cls == "hero" else "lazy"}" decoding="async">'
            f'<figcaption>תמונה להמחשה, ייתכן שמדור אחר של הדגם. צילום: {e(im["credit"])}, <a href="{e(im["source"])}" rel="nofollow noopener">{e(im["license"])}</a> (Wikimedia Commons)</figcaption></figure>')
def image_ld(m):
    im = IMAGES.get(m["slug"])
    if not im: return None
    return {"@type": "ImageObject", "contentUrl": f"{SITE}/img/{im['file']}", "width": 1200, "height": 675, "caption": name(m),
            "creditText": im["credit"], "acquireLicensePage": im["source"], "license": im["source"]}
TODAY_HE = TODAY.strftime("%d.%m.%Y")
SITE = a.site_url.rstrip("/")
e = html.escape

def fmt(n): return f"{n:,.0f}" if isinstance(n, (int, float)) else "–"
def fpct(n): return (f"{n:.1f}".rstrip("0").rstrip(".") + "%") if isinstance(n, (int, float)) else "–"
def OWN(y): return "ידיים בממוצע"
def name(m): return f"{m['brand']} {m['model']}"
SEG_HE = {"mini": "מיני", "small": "קטנים", "compact": "משפחתיים", "suv": "פנאי-שטח", "mpv": "משפחתיים גדולים", "premium": "פרימיום", "psuv": "פנאי-שטח יוקרתיים"}
PREV = a.prev
INDEXABLE = {l.strip() for l in open(a.indexable, encoding="utf-8") if l.strip()} if a.indexable else None
def indexable(url): return INDEXABLE is None or url in INDEXABLE
def prev_doc(url):
    p = os.path.join(PREV, url) if PREV else ""
    return open(p, encoding="utf-8").read() if p and os.path.exists(p) else None
FIX_HE = {"טיפול": "טיפול במוסך", "בדיקה": "בדיקה במוסך", "החלפה": "החלפת חלק"}

def compare(v, base, lower_better=True, tol=0.10):
    """'good' / 'bad' / 'same' compared to the same-year average."""
    if v is None or not base: return None
    r = v / base
    if abs(r - 1) <= tol: return "same"
    return "good" if (r < 1) == lower_better else "bad"

def verdict(m, p):
    b = BASE[p["year"]]; age = TODAY.year - p["year"]; n = name(m); pros, cons, notes = [], [], []
    c = compare(p["off_road_pct"], b["off_road_pct"])
    if age >= 5 and c:
        txt = f"{fpct(p['off_road_pct'])} מהרכבים משנת {p['year']} כבר ירדו מהכביש, לעומת {fpct(b['off_road_pct'])} בממוצע לרכבים פרטיים מאותה שנה."
        (pros if c == "good" else cons if c == "bad" else notes).append(txt)
    c = compare(p["km_median"], b["km_median"])
    if c:
        txt = f"קילומטראז' חציוני בטסט האחרון: {fmt(p['km_median'])} ק\"מ, לעומת {fmt(b['km_median'])} בממוצע לשנתון."
        (pros if c == "good" else cons if c == "bad" else notes).append(txt)
    c = compare(p["owners_avg"], b["owners_avg"])
    if c:
        since = "" if p["year"] >= 2017 else " מאז 2017"
        txt = f"בממוצע {p['owners_avg']:.1f} ידיים לרכב{since}, לעומת {b['owners_avg']:.1f} בממוצע לשנתון."
        (pros if c == "good" else cons if c == "bad" else notes).append(txt)
    if p["ex_lease_pct"] is not None and b["ex_lease_pct"]:
        c = compare(p["ex_lease_pct"], b["ex_lease_pct"], tol=0.15)
        txt = f"{fpct(p['ex_lease_pct'])} מהרכבים הגיעו מליסינג או מהשכרה, לפי מקוריות הרכב. ממוצע לשנתון: {fpct(b['ex_lease_pct'])}."
        (pros if c == "good" else cons if c == "bad" else notes).append(txt)
    if p["open_recall_cars"] and (p["open_recall_pct"] or 0) >= 0.5:
        cons.append(f"ל-{fmt(p['open_recall_cars'])} רכבים ({fpct(p['open_recall_pct'])}) יש ריקול שעדיין לא תוקן. כדאי לבדוק את הרכב הספציפי לפני קנייה.")
    elif p["open_recall_cars"]:
        notes.append(f"רק {fmt(p['open_recall_cars'])} רכבים מהשנתון עם ריקול פתוח. בכל זאת כדאי לבדוק לפי מספר רכב.")
    if len(pros) > len(cons): head = f"לפי הנתונים, {n} {p['year']} עומדת טוב מול רכבים מאותה שנה."
    elif len(cons) > len(pros): head = f"לפי הנתונים, ב{n} {p['year']} יש כמה נקודות שכדאי לבדוק לפני קנייה."
    else: head = f"לפי הנתונים, {n} {p['year']} דומה לממוצע של רכבים מאותה שנה."
    return head, pros, cons, notes

CSS = """:root{--bg:#f7f7f4;--surface:#fff;--ink:#1a1a1a;--muted:#5f6368;--line:#e6e4dc;--plate:#f5c518;--plate-ink:#111;--icon:#b98500;
--accent:#8a5300;--accent-soft:#fff6d1;--bar:#e0a800;--good:#1f8a4c;--good-soft:#e7f5ec;--warn:#b5410b;--warn-soft:#fdeee6;
--f-display:"Rubik","Assistant",system-ui,sans-serif;--f-body:"Assistant",system-ui,sans-serif;color-scheme:light}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--f-body);font-size:17px;line-height:1.6}
a{color:var(--accent)}
.wrap{max-width:860px;margin:0 auto;padding-inline:16px}
header.top{background:var(--surface);border-bottom:3px solid var(--plate)}
header.top .wrap{display:flex;gap:16px;align-items:center;justify-content:space-between;padding-block:12px}
.logo{font-family:var(--f-display);font-weight:800;font-size:22px;color:var(--ink);text-decoration:none}.logo span{background:var(--plate);color:var(--plate-ink);border:2px solid var(--plate-ink);border-radius:5px;padding:0 6px;margin-inline-start:4px}
header nav a{color:var(--muted);text-decoration:none;font-size:15px}
main{padding-block:24px 48px;display:grid;gap:20px}main>*{min-width:0}
.crumbs{font-size:14px;color:var(--muted)}.crumbs a{text-decoration:none}
h1{font-family:var(--f-display);font-weight:800;font-size:clamp(28px,6vw,42px);line-height:1.15;margin:4px 0 8px;text-wrap:balance}
.lede{color:var(--muted);margin:0;max-width:62ch}
.play .pv{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:6px 0 10px}.play .pv b{font:800 44px/1 Rubik,sans-serif;color:var(--ink)}.play .pv span{color:var(--muted)}
.pbars{display:flex;align-items:flex-end;gap:4px;height:160px;border-bottom:1px solid var(--line);direction:ltr}
.pb{flex:1;position:relative;height:100%;cursor:pointer}.pb i{position:absolute;bottom:0;left:12%;right:12%;background:#d9d6cc;border-radius:4px 4px 0 0;transition:height .3s,background .2s}
.pb.on i{background:var(--plate)}.pb em{position:absolute;left:0;right:0;border-top:2px dashed var(--ink);opacity:.45}.pb span{position:absolute;top:100%;left:0;right:0;text-align:center;font-size:11px;color:var(--muted);margin-top:2px}
.pb.on span{color:var(--ink);font-weight:700}.play input[type=range]{width:100%;margin:26px 0 6px;accent-color:#111;height:28px}
.play .pt{font-weight:600;margin:4px 0 10px}.pstats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:0}.pstats div{background:var(--bg);border-radius:8px;padding:8px 10px}.pstats dt{font-size:13px;color:var(--muted)}.pstats dd{margin:0;font-weight:700;font-size:18px}
.lg{display:inline-block;width:14px;height:10px;vertical-align:middle;border-radius:2px}.lg.s{background:var(--plate)}.lg.a{border-top:2px dashed var(--ink);height:0;opacity:.6}
@media(min-width:700px){.pstats{grid-template-columns:repeat(4,1fr)}}
.hp{display:none}.lead .err{color:#b3261e;margin:6px 0 0;font-weight:600}
.recalls{list-style:none;margin:0;padding:0;display:grid;gap:10px}.recalls li{background:var(--bg);border-radius:8px;padding:10px 12px}.recalls .meta{display:block;color:var(--muted);font-size:14px}.recalls p{margin:6px 0 0}.recalls .fix{font-size:14px;color:var(--muted)}
.bottomline{background:var(--accent-soft);border-inline-start:4px solid var(--plate);border-radius:8px;padding:14px 16px;margin:10px 0;line-height:1.7;max-width:75ch}.bottomline b{color:var(--accent)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.chip{background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:15px;font-variant-numeric:tabular-nums}
.chip b{font-family:var(--f-display)}.chip.warn{background:var(--warn-soft);border-color:transparent;color:var(--warn)}
.years{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px}
.years a{flex:0 0 auto;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:6px;padding:6px 12px;font-weight:600;text-decoration:none;font-variant-numeric:tabular-nums}
.years a[aria-current]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
section.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:20px}
h2{font-family:var(--f-display);font-weight:700;font-size:22px;margin:0 0 12px;text-wrap:balance}
h3{font-size:17px;margin:14px 0 6px}
.verdict .head{font-size:19px;font-weight:700;margin:0 0 10px}
.verdict ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.verdict li{padding:8px 12px;border-radius:6px;background:var(--bg)}
.verdict li.pro{background:var(--good-soft)}.verdict li.pro::before{content:"✓ ";color:var(--good);font-weight:700}
.verdict li.con{background:var(--warn-soft)}.verdict li.con::before{content:"! ";color:var(--warn);font-weight:700}
.specs{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0 24px;margin:0}
.specs div{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid var(--line);padding-block:9px}
.specs dt{color:var(--muted)}.specs dd{margin:0;font-weight:700;font-variant-numeric:tabular-nums;text-align:left}
.price{display:flex;flex-wrap:wrap;gap:24px;align-items:baseline}
.price .big{font-family:var(--f-display);font-size:34px;font-weight:800;font-variant-numeric:tabular-nums}
.note{font-size:14px;color:var(--muted)}
.pricebar{background:var(--surface);border:2px solid var(--plate);border-radius:12px;padding:14px 16px;margin:12px 0;display:grid;gap:10px;max-width:75ch}
.pricebar .row{display:flex;flex-wrap:wrap;gap:10px 28px;align-items:flex-end}
.pricebar .p{display:grid;gap:2px}.pricebar .p span{font-size:14px;color:var(--muted)}
.pricebar .p b{font-family:var(--f-display);font-size:30px;font-weight:800;line-height:1.15;font-variant-numeric:tabular-nums;color:var(--ink)}
.pricebar .p a{font-size:14px}.pricebar .note{margin:0}
.pricebar .yp{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px}
.pricebar .yp a{flex:0 0 auto;display:grid;text-align:center;border:1px solid var(--line);border-radius:8px;padding:6px 10px;text-decoration:none;color:var(--ink);font-size:14px}
.pricebar .yp a b{font-variant-numeric:tabular-nums}.pricebar .yp a span{color:var(--muted);font-size:13px}
@media (max-width:600px){.pricebar .p b{font-size:26px}}
.lead{background:var(--accent-soft);color:var(--ink);border:2px solid var(--plate);border-radius:10px;padding:22px;display:grid;gap:14px}
.lead h2{color:var(--ink);margin:0}.lead p{margin:0;color:var(--muted)}
.lead form{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.lead label{display:grid;gap:4px;font-size:14px;font-weight:600}
.lead input,.lead select{font:16px var(--f-body);padding:9px 10px;border-radius:6px;border:1px solid var(--line);background:#fff;color:var(--ink);width:100%}
.lead button{font:700 17px var(--f-body);border:0;border-radius:6px;background:var(--plate-ink);color:var(--plate);padding:10px;cursor:pointer;align-self:end}
.lead .done{background:#fff;border-radius:6px;padding:12px}
.lead small{opacity:.8;font-size:13px}
.upd{color:var(--muted);font-size:14px;margin:-4px 0 10px}
.chat{display:grid;gap:12px}.chat h2{margin:0}.chat .qs{display:flex;flex-wrap:wrap;gap:8px}
.chat .qs button{font:600 14px var(--f-body);border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:999px;padding:7px 12px;cursor:pointer;text-align:right}
.chat .log{display:grid;gap:8px;max-height:420px;overflow-y:auto}.chat .log:empty{display:none}
.chat .m{padding:10px 12px;border-radius:10px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
.chat .m.u{background:var(--plate-ink);color:#fff;justify-self:start;max-width:85%}.chat .m.a{background:var(--bg);border:1px solid var(--line)}
.chat .m.w{color:var(--muted)}.chat form.ask{display:flex;gap:8px}
.chat form.ask input{flex:1;min-width:0;font:16px var(--f-body);padding:10px;border-radius:6px;border:1px solid var(--line)}
.chat form.ask button,.chat .offer button{font:700 16px var(--f-body);border:0;border-radius:6px;background:var(--plate-ink);color:var(--plate);padding:10px 14px;cursor:pointer}
.chat .offer{background:var(--accent-soft);border:2px solid var(--plate);border-radius:10px;padding:12px;display:grid;gap:8px}
.chat .offer form{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
.chat .offer input{font:16px var(--f-body);padding:9px;border-radius:6px;border:1px solid var(--line);width:100%}
.chat small{color:var(--muted);font-size:13px}
.recall{border-inline-start:4px solid var(--warn);padding:4px 14px;margin-bottom:12px}
.recall h3{margin:0;font-size:16px}.recall p{margin:2px 0 0;color:var(--muted);font-size:15px}
.bars{display:grid;gap:10px}
.bar{display:grid;grid-template-columns:130px 1fr 56px;gap:10px;align-items:center;font-size:15px}
.bar .track{background:var(--bg);border-radius:4px;height:14px;overflow:hidden}
.bar .fill{height:100%;background:var(--muted);border-radius:4px}
.bar.me .fill{background:var(--bar)}.bar.me{font-weight:700}.bar.avg .fill{background:var(--line)}
.bar .v{font-variant-numeric:tabular-nums;text-align:left}
.mix{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:4px 24px}
.mix ul{margin:0;padding-inline-start:18px}
details{border-bottom:1px solid var(--line);padding-block:10px}summary{cursor:pointer;font-weight:700}details p{margin:6px 0 0;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:15px}
th,td{text-align:right;padding:8px 6px;border-bottom:1px solid var(--line)}th{color:var(--muted);font-weight:600}
.tablewrap{overflow-x:auto}
.mbars{display:flex;align-items:flex-end;gap:3px;height:160px;padding-top:8px}.mb{flex:1;display:flex;flex-direction:column;justify-content:flex-end;height:100%;position:relative}.mb i{display:block;background:var(--line);border-radius:3px 3px 0 0;min-height:2px}.mb.cur i{background:var(--bar)}.mb span{position:absolute;bottom:-20px;font-size:11px;color:var(--muted);white-space:nowrap}.mbars{margin-bottom:24px}
.segtops{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}.segtops ol{margin:0;padding-inline-start:20px;line-height:1.8}
.cats{display:flex;justify-content:center;gap:8px;margin:6px 0 4px;flex-wrap:wrap}.cats a{background:var(--plate);color:var(--plate-ink);font-weight:700;border-radius:999px;padding:6px 18px;text-decoration:none}
.cars-sec{margin-block:18px}.sec-h{display:flex;align-items:baseline;justify-content:space-between;gap:12px}.sec-h h2{margin:0 0 10px}.sec-h a{font-size:15px;white-space:nowrap}
.cars{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}
.car{display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--line);border-radius:10px;overflow:hidden;text-decoration:none;color:var(--ink)}
.car img,.car .ph{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;background:var(--line)}
.car .ph{display:grid;place-items:center;font-style:normal;font-family:var(--f-display);font-size:22px;color:var(--muted);background:linear-gradient(135deg,#eceae2,#dcd9ce)}
.car b{font-family:var(--f-display);font-size:16px;padding:8px 10px 0}.car span{color:var(--muted);font-size:13px;padding:2px 10px 10px}
.car:hover{border-color:var(--icon)}
.soon{background:var(--surface);border:1px dashed var(--line);border-radius:10px;padding:16px;display:grid;gap:4px}.soon b{font-family:var(--f-display);font-size:18px}.soon span{color:var(--muted)}
@media (max-width:520px){.cars{grid-template-columns:repeat(2,1fr);gap:8px}.car b{font-size:15px}.car span{font-size:12px}}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}
.grid a{display:block;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px;text-decoration:none;color:var(--ink)}
.grid a b{font-family:var(--f-display);font-size:18px;display:block}.grid a span{color:var(--muted);font-size:14px}
.related{display:flex;flex-wrap:wrap;gap:8px}.related a{background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:4px 12px;text-decoration:none;font-size:15px}
figure{margin:0}figure img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;border-radius:10px;background:var(--line)}
figure figcaption{font-size:12px;color:var(--muted);margin-top:4px}figure.thumb img{aspect-ratio:16/9;max-height:320px}
.picks{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.pick{border:1px solid var(--line);border-radius:8px;padding:12px;display:grid;gap:4px}.pick b{font-family:var(--f-display);font-size:20px}
.pick span{font-size:14px;color:var(--muted)}.pick.warn{background:var(--warn-soft);border-color:transparent}
footer nav.foot{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:10px}footer nav.foot a{color:var(--muted)}
footer{color:var(--muted);font-size:14px;padding-block:20px;border-top:1px solid var(--line)}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.ic{width:22px;height:22px;fill:none;stroke:var(--icon);stroke-width:2;stroke-linecap:round;stroke-linejoin:round;vertical-align:-4px;margin-inline-end:8px;flex:none}
.lead .ic{stroke:var(--icon)}
.search{position:relative;flex:1;max-width:340px}
.search .ic{position:absolute;inset-inline-start:10px;top:50%;transform:translateY(-50%);width:18px;height:18px;margin:0;stroke:var(--muted)}
.search input{width:100%;font:16px var(--f-body);padding:8px 12px 8px 12px;padding-inline-start:36px;border:1px solid var(--line);border-radius:999px;background:var(--bg);color:var(--ink)}
.search input:focus{outline:2px solid var(--plate);border-color:transparent;background:#fff}
.search ul{position:absolute;inset-inline:0;top:calc(100% + 6px);margin:0;padding:6px;list-style:none;background:#fff;border:1px solid var(--line);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.08);z-index:10;max-height:60vh;overflow:auto}
.search li a{display:block;padding:8px 10px;border-radius:6px;color:var(--ink);text-decoration:none}
.search li a:hover,.search li a.on{background:var(--accent-soft)}
.hero{text-align:center;padding-block:28px 8px;display:grid;justify-items:center;gap:6px}.hero .lede{margin-inline:auto}
.search.big{max-width:620px;width:100%;margin-top:18px}
.search.big input{font-size:19px;padding-block:16px;padding-inline-start:52px;border:2px solid var(--plate);background:#fff;box-shadow:0 6px 20px rgba(245,197,24,.25)}
.search.big .ic{width:24px;height:24px;inset-inline-start:18px;stroke:var(--icon)}
.search.big ul{text-align:start}
.hint{font-size:14px;color:var(--muted);margin:6px 0 0}
.search li.none{padding:8px 10px;color:var(--muted)}
@media (max-width:480px){.bar{grid-template-columns:96px 1fr 48px}}
"""


def _svg(d): return '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">' + "".join(f'<path d="{x}"/>' for x in d) + '</svg>'
IC = {
 "check": ["M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0", "m8 12 3 3 5-6"],
 "shield": ["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"],
 "gauge": ["m12 14 4-4", "M3.34 19a10 10 0 1 1 17.32 0"],
 "wrench": ["M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"],
 "tag": ["M12 2H2v10l9.29 9.29a1 1 0 0 0 1.41 0l8.59-8.59a1 1 0 0 0 0-1.41z", "M7.5 7.5h.01"],
 "alert": ["M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z", "M12 9v4", "M12 17h.01"],
 "car": ["M3 17v-5l2.5-6h13L21 12v5z", "M3 12h18", "M7 17v2", "M17 17v2", "M7 14.5h.01", "M17 14.5h.01"],
 "umbrella": ["M22 12a10 10 0 0 0-20 0z", "M12 12v8a2 2 0 0 0 4 0", "M12 2v1"],
 "wallet": ["M3 6h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H3z", "M3 6l3-3h11v3", "M16 13h2"],
 "help": ["M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0", "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3", "M12 17h.01"],
 "link": ["M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7", "M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"],
 "star": ["M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"],
 "cal": ["M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M16 2v4", "M8 2v4", "M3 10h18"],
 "chart": ["M3 3v18h18", "M8 17V9", "M13 17V5", "M18 17v-6"],
 "factory": ["M2 20V9l6 4V9l6 4V4h8v16z", "M17 16h1", "M12 16h1", "M7 16h1"],
}
H2_ICON = [("בשורה התחתונה","check"),("יתרונות וחסרונות","check"),("אמינות","shield"),("קילומטראז","gauge"),("מפרט","wrench"),("מנועים","wrench"),
 ("מחיר","tag"),("ריקולים","alert"),("איך נראות","car"),("איך נראים","car"),("כמה עולה לבטח","umbrella"),("שוקלים לקנות","wallet"),
 ("שאלות נפוצות","help"),("עוד באתר","link"),("מדריכים","help"),("הרשימה","check"),("היתרונות","check"),("איך בודקים","help"),("מה לבדוק","check"),("מאיפה","link"),("המאגרים","link"),("דירוגים","star"),("השנתונים הבולטים","star"),("לפי שנת","cal"),("כל השנתונים","cal"),
 ("להשוות","chart"),("חלופות","chart"),("לפי יצרן","factory"),("לפי סוג","car"),("כל הדגמים","car"),("דגמים","car")]
def add_icons(html):
    def f(mt):
        t = mt.group(1)
        for k, ic in H2_ICON:
            if t.startswith(k): return "<h2>" + _svg(IC[ic]) + t
        return mt.group(0)
    return re.sub(r"<h2>([^<]+)", f, html)
SEARCH_SVG = _svg(["M19 11a8 8 0 1 1-16 0a8 8 0 1 1 16 0", "m21 21-4.3-4.3"])
FAVICON = "data:image/svg+xml," + quote('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#f5c518"/><path d="M6 21v-5l3-7h14l3 7v5zM6 16h20M10 21v3M22 21v3" fill="none" stroke="#111" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/></svg>')

WEB3FORMS_KEY = "4787cd2e-e46f-48c2-aabe-cf38d67b1ad3"  # public by design (Web3Forms), delivers to moran's Gmail; same key as 510kdb
LEAD_JS = """<script>
const W3F=%s;
document.querySelectorAll('form[data-lead]').forEach(f=>f.addEventListener('submit',async ev=>{ev.preventDefault();
 const data=Object.fromEntries(new FormData(f));data.page=location.pathname+location.search;const btn=f.querySelector('button');
 if(!W3F){f.outerHTML='<div class="done">תצוגה מקדימה: הטופס עוד לא מחובר, שום דבר לא נשלח.</div>';return}
 const done=()=>{if(window.fbq)fbq('track','Lead',{content_name:data.type||''});window.dataLayer=window.dataLayer||[];window.dataLayer.push({event:'generate_lead',lead_type:data.type||'',car:data.car||'',page_path:location.pathname});
  f.outerHTML='<div class="done">תודה! הפרטים התקבלו ונחזור אליך בהקדם.</div>'};
 if(data.company_fax){done();return}
 btn.disabled=true;let ok=false,msg='משהו השתבש. אפשר לנסות שוב.';
 const body=Object.assign({},data,{access_key:W3F,subject:'תיק רכב ליד: '+({insurance:'ביטוח',finance:'מימון',newcar:'רכב חדש',buyer:'קונה רכב'}[data.type]||data.type||'')+(data.car?' - '+data.car:''),from_name:'tikrehev.co.il',botcheck:''});delete body.company_fax;
 try{const r=await fetch('https://api.web3forms.com/submit',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(body)});const j=await r.json();ok=!!j.success;if(!ok&&j.message)msg=j.message}catch(e){}
 if(!ok){btn.disabled=false;let er=f.querySelector('.err');if(!er){er=document.createElement('p');er.className='err';f.appendChild(er)}er.textContent=msg;return}
 done()}));
</script>""" % json.dumps(WEB3FORMS_KEY if a.lead_endpoint != "off" else "")

GA_TAG = (f'<script async src="https://www.googletagmanager.com/gtag/js?id={a.ga_id}"></script>'
          f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','{a.ga_id}');</script>") if a.ga_id else ""

GTM_HEAD = ("<script>(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':new Date().getTime(),event:'gtm.js'});"
            "var f=d.getElementsByTagName(s)[0],j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;"
            "j.src='https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);})"
            f"(window,document,'script','dataLayer','{a.gtm_id}');</script>") if a.gtm_id else ""
GTM_BODY = (f'<noscript><iframe src="https://www.googletagmanager.com/ns.html?id={a.gtm_id}" height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>') if a.gtm_id else ""

def search_box(root, cls="search", ph="חיפוש דגם, למשל מאזדה 3 2018"):
    return f'<div class="{cls}" data-root="{root}">{SEARCH_SVG}<input type="search" placeholder="{ph}" aria-label="חיפוש דגם ושנה" autocomplete="off"><ul hidden></ul></div>'

LAUNCH = {"compare/": "2026-11-30", "guides/": "2026-11-22", "info/": "2026-11-22"}
ART_PUB = {}
def published(canonical):
    """First publication date of a page (fixed, so only dateModified moves with data refreshes)."""
    if canonical in ART_PUB: return ART_PUB[canonical]
    if PREV:                                   # a page that is already live keeps its first publication date; a new one starts today
        old = prev_doc(canonical)
        mm = re.search(r'"datePublished": "(\d{4}-\d{2}-\d{2})"', old or "")
        return mm.group(1) if mm else TODAY.isoformat()
    for pre, d in LAUNCH.items():
        if canonical.startswith(pre): return d
    slug = canonical.split("/")[0]
    m = BY_SLUG_ALL.get(slug)
    if m and m["segment"] in ("premium", "psuv"): return "2026-12-02"
    if canonical.endswith("/recalls.html"): return "2026-11-30"
    return "2026-11-14"

def page(title, desc, canonical, body, depth, jsonld=None, head_extra="", upd=True):
    title, desc, body = (re.sub(r"(?<![\u0590-\u05FF])([בלוכמהש])(?=BYD)", r"\1-", t) for t in (title, desc, body))
    root = "../" * depth
    pub = published(canonical)
    if depth and upd:  # visible date under the h1, like news/info sites; Google reads it together with the schema below
        body = body.replace("</h1>", f'</h1><p class="upd">עודכן: <time datetime="{TODAY.isoformat()}">{TODAY_HE}</time> · נתוני משרד התחבורה</p>', 1)
    kind = "Article" if canonical.startswith(("guides/", "info/", "articles/")) and not canonical.endswith("articles/index.html") else "WebPage"
    wp = {"@context": "https://schema.org", "@type": kind, "@id": f"{SITE}/{canonical}#page", "url": f"{SITE}/{canonical}",
          "inLanguage": "he-IL", "datePublished": pub, "dateModified": TODAY.isoformat(),
          "isPartOf": {"@type": "WebSite", "name": a.site_name, "url": f"{SITE}/"},
          "publisher": {"@type": "Organization", "name": a.site_name, "url": f"{SITE}/", "logo": f"{SITE}/favicon-192.png"}}
    if kind == "Article":
        wp.update(headline=title[:110], author={"@type": "Organization", "name": a.site_name, "url": f"{SITE}/info/about.html"})
    ld = "".join(f'<script type="application/ld+json">{json.dumps(j, ensure_ascii=False)}</script>' for j in [wp] + list(jsonld or []))
    return f"""<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>{"" if indexable(canonical) else '<meta name="robots" content="noindex,follow">'}<meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}/{canonical}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:locale" content="he_IL"><meta property="article:modified_time" content="{TODAY.isoformat()}">{(lambda mm: f'<meta property="og:image" content="{SITE}/img/{mm.group(1)}">' if mm else "")(re.search(r'<img src="(?:\.\./)*img/([^"]+)"', body))}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rubik:wght@700;800&family=Assistant:wght@400;600;700&display=swap">
{GTM_HEAD}{GA_TAG}<link rel="icon" href="{root}favicon.ico" sizes="48x48"><link rel="icon" href="{root}favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="{root}apple-touch-icon.png"><meta name="theme-color" content="#f5c518"><link rel="stylesheet" href="{root}style.css">{ld}{head_extra}</head><body>{GTM_BODY}
<header class="top"><div class="wrap"><a class="logo" href="{root}index.html">תיק<span>רכב</span></a>{search_box(root) if depth else ""}</div></header>
<main class="wrap">{add_icons(body)}</main>
<footer><div class="wrap">מקור הנתונים: משרד התחבורה, data.gov.il (מאגר הרישוי, היסטוריית רכב, בעלויות, ריקולים, מחירוני יבואנים). עודכן {TODAY_HE}. האתר לא מציג פרטים מזהים של בעלי רכב. המידע הוא סיכום סטטיסטי ואינו תחליף לבדיקת רכב במכון.<nav class="foot"><a href="{root}info/about.html">אודות</a><a href="{root}info/methodology.html">איך מחשבים</a><a href="{root}guides/buying-checklist.html">מה לבדוק לפני קנייה</a><a href="{root}guides/ex-lease.html">רכב מליסינג</a><a href="{root}guides/recalls.html">ריקולים</a><a href="{root}info/privacy.html">פרטיות</a></nav></div></footer>
{LEAD_JS}<script src="{root}search.js" defer></script>{f'<script src="{root}chat.js" defer></script>' if 'data-chat' in body else ''}</body></html>"""

def chat_box(m, y=None):
    if not a.chat_endpoint: return ""
    n = name(m); ny = f"{n} {y}" if y else n
    qs = ([f"איך {n} {y} שורדת לעומת רכבים אחרים מאותה שנה?", f"יש ל-{n} {y} ריקולים שכדאי לבדוק?", "כמה דלק הגימורים צורכים?"] if y else
          [f"איזו שנה של {n} הכי כדאי?", f"מה ההבדל בין הגימורים של {n}?", f"אילו ריקולים היו ל-{n}?"])
    btns = "".join(f'<button type="button">{e(q)}</button>' for q in qs)
    return f"""<section class="card chat" data-chat data-slug="{m['slug']}" data-year="{y or ''}" data-car="{e(ny)}"><h2>יש שאלה על {e(ny)}?</h2>
<p class="note">העוזר עונה לפי נתוני משרד התחבורה שבאתר על {e(n)}. אין לו מחירי יד 2 או חוות דעת של בעלים.</p>
<div class="qs">{btns}</div><div class="log" aria-live="polite"></div>
<form class="ask"><input name="q" maxlength="300" placeholder="למשל: כמה ידיים יש בממוצע?" aria-label="שאלה" autocomplete="off" required><button>לשאול</button></form>
<small>תשובות אוטומטיות שנוצרות בבינה מלאכותית ועלולות לטעות. השאלות נשמרות בלי פרטים מזהים כדי לשפר את האתר.</small></section>"""

def lead_box(kind, n, y):
    if kind == "insurance":
        return f"""<section class="lead"><h2>כמה עולה לבטח {e(n)} {y}?</h2><p>משאירים פרטים ומקבלים הצעות מסוכני ביטוח. בלי התחייבות.</p>
<form data-lead><input type="hidden" name="type" value="insurance"><input type="hidden" name="car" value="{e(n)} {y}">
<label>גיל הנהג הצעיר<select name="age"><option>24 ומטה</option><option selected>25 עד 39</option><option>40 ומעלה</option></select></label>
<label>סוג ביטוח<select name="coverage"><option>מקיף</option><option>צד ג'</option><option>חובה בלבד</option></select></label>
<label>שם<input name="name" autocomplete="name" required></label>
<label>טלפון<input type="tel" name="phone" placeholder="050-0000000" autocomplete="tel" required></label><input name="company_fax" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true"><button>לקבל הצעות</button></form>
<small>השארת פרטים מהווה הסכמה להעברת הפרטים לסוכן ביטוח ולפנייה טלפונית ממנו בנושא ביטוח רכב.</small></section>"""
    return f"""<section class="lead"><h2>שוקלים לקנות {e(n)} {y}? בדיקת מימון</h2><p>הלוואה לרכב משומש, בלי לפגוע במסגרת בבנק. טופס אחד, ההצעה מגיעה בטלפון.</p>
<form data-lead><input type="hidden" name="type" value="finance"><input type="hidden" name="car" value="{e(n)} {y}">
<label>סכום מימון<select name="amount"><option>עד 40 אלף</option><option selected>40 עד 80 אלף</option><option>מעל 80 אלף</option></select></label>
<label>שם<input name="name" autocomplete="name" required></label>
<label>טלפון<input type="tel" name="phone" placeholder="050-0000000" autocomplete="tel" required></label><input name="company_fax" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true"><button>לבדוק הצעה</button></form>
<small>השארת פרטים מהווה הסכמה להעברת הפרטים לגוף מימון ולפנייה טלפונית ממנו בנושא מימון רכב.</small></section>"""

def bars(rows):
    """rows: (label, value, css class, optional href)"""
    mx = max(r[1] for r in rows) or 1
    out = []
    for r in rows:
        lbl = f'<a href="{r[3]}">{e(r[0])}</a>' if len(r) > 3 and r[3] and r[2] != "me" else e(r[0])
        out.append(f'<div class="bar {r[2]}"><span>{lbl}</span><div class="track"><div class="fill" style="width:{r[1] / mx * 100:.0f}%"></div></div><span class="v">{fpct(r[1])}</span></div>')
    return '<div class="bars">' + "".join(out) + "</div>"

# ---------- link graph ----------
for m in MODELS: m["brand_slug"] = m["slug"].split("-")[0]
BRANDS = {}
for m in MODELS: BRANDS.setdefault(m["brand_slug"], {"he": m["brand"], "models": []})["models"].append(m)
ALL = [(m, q) for m in MODELS for q in m["years"]]
YEARS = sorted(y for y in BASE if sum(1 for _, q in ALL if q["year"] == y) >= 3)
SEGS = [sg for sg in SEG_HE if any(m["segment"] == sg for m in MODELS)]
def mlink(m, q, label=None): return f'<a href="../{m["slug"]}/{q["year"]}.html">{e(label or f"{name(m)} {q['year']}")}</a>'
def ratio(v, b): return v / b if isinstance(v, (int, float)) and b else None
def vs_avg(r, lower_better=True):
    if r is None: return "–"
    d = round(abs(1 - r) * 100)
    if d < 3: return "כמו הממוצע"
    return f"{d}% {'מתחת' if r < 1 else 'מעל'} לממוצע"
# slug, title, h1 + intro, value getter, baseline key, format, filter
RANKINGS = [
    ("survival", "רכבים משומשים ששורדים הכי טוב על הכביש", "אחוז הרכבים שירדו מהכביש, ביחס לממוצע של אותה שנת ייצור. נכללים רק רכבים בני 5 ומעלה.",
     "off_road_pct", fpct, lambda m, q: TODAY.year - q["year"] >= 5, None),
    ("fewest-owners", "רכבים יד שנייה עם הכי מעט ידיים", "ממוצע הבעלים לרכב (בלי סוחרים), ביחס לממוצע של אותה שנת ייצור. נכללים רכבים מ-2017 ואילך, כי רישום הבעלויות מתחיל ב-2017.",
     "owners_avg", lambda v: f"{v:.2f}", lambda m, q: q["year"] >= 2017, None),
    ("lowest-km", "רכבים משומשים עם הכי מעט קילומטראז'", "קילומטראז' חציוני בטסט האחרון, ביחס לממוצע של אותה שנת ייצור.",
     "km_median", fmt, lambda m, q: True, None),
    ("least-leasing", "רכבים משומשים שהכי פחות הגיעו מליסינג", "אחוז הרכבים שהגיעו מליסינג או מהשכרה, ביחס לממוצע של אותה שנת ייצור.",
     "ex_lease_pct", fpct, lambda m, q: True, None),
] + [(f"survival-{sg}", f"רכבים {SEG_HE[sg]} יד שנייה: מי שורד הכי טוב", f"רכבים {SEG_HE[sg]} בני 5 ומעלה, לפי אחוז הרכבים שירדו מהכביש ביחס לממוצע של אותה שנת ייצור.",
      "off_road_pct", fpct, lambda m, q: TODAY.year - q["year"] >= 5, sg) for sg in SEGS]

def ranked(key, flt, seg):
    rows = [(m, q, ratio(q[key], BASE[q["year"]][key])) for m, q in ALL if (seg is None or m["segment"] == seg) and flt(m, q)]
    return sorted((r for r in rows if r[2] is not None), key=lambda r: r[2])

_RANK_POS = {}
def rank_of(m, q, slug):
    if slug not in _RANK_POS:
        rk = next((r for r in RANKINGS if r[0] == slug), None)
        rows = ranked(rk[3], rk[5], rk[6]) if rk else []
        _RANK_POS[slug] = ({(m2["slug"], q2["year"]): i + 1 for i, (m2, q2, _) in enumerate(rows)}, len(rows))
    pos, n = _RANK_POS[slug]
    i = pos.get((m["slug"], q["year"]))
    return (i, n) if i else None

# segment x year: every segment with at least 3 models in that production year
SEG_YEARS = {(sg, y): sorted(((m, q) for m, q in ALL if m["segment"] == sg and q["year"] == y), key=lambda t: -t[1]["cars"])
             for sg in SEG_HE for y in BASE}
SEG_YEARS = {k: v for k, v in SEG_YEARS.items() if len(v) >= 3 and not a.no_segment_years}
def segyear_link(sg, y, root="../"): return f"{root}segments/{sg}-{y}.html" if (sg, y) in SEG_YEARS else None

def more_links(m, y):
    links = [(f"../brands/{m['brand_slug']}.html", f"כל דגמי {m['brand']}"), (f"../years/{y}.html", f"כל הרכבים משנת {y}") if y in YEARS else None,
             (f"../segments/{m['segment']}.html", f"רכבים {SEG_HE[m['segment']]}"),
             (segyear_link(m["segment"], y), f"רכבים {SEG_HE[m['segment']]} משנת {y}") if segyear_link(m["segment"], y) else None,
             (f"../rankings/survival-{m['segment']}.html", f"דירוג שרידות: רכבים {SEG_HE[m['segment']]}"),
             ("../rankings/fewest-owners.html", "הכי מעט ידיים"), ("../rankings/lowest-km.html", "הכי מעט קילומטראז'")]
    links = ([(f"../{m['slug']}/recalls.html", f"ריקולים {name(m)}")] if has_recall_page(m) else []) + [(f"../compare/{ks}.html", f"{name(p[0])} מול {name(p[1])}") for ks, p in model_pairs(m)] + links
    return '<div class="related">' + "".join(f'<a href="{h}">{e(t)}</a>' for h, t in filter(None, links)) + "</div>"

# ---------- bottom line (unique, data-driven summary at the top of model pages) ----------
import hashlib
def pick(key, options):
    return options[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(options)]

def pct_diff(v, base):
    return abs(v / base - 1) * 100 if isinstance(v, (int, float)) and base else 0

def signals(m, p):
    """Every comparable metric with its ratio to the same-year average; strongest first."""
    b = BASE[p["year"]]; age = TODAY.year - p["year"]; out = []
    def add(key, v, base, lower_better=True, min_age=0):
        if age >= min_age and isinstance(v, (int, float)) and base:
            r = v / base; out.append({"key": key, "v": v, "base": base, "r": r, "good": (r < 1) == lower_better, "mag": abs(r - 1) * (0.5 if key == "lease" else 1)})
    add("off", p["off_road_pct"], b["off_road_pct"], min_age=5)
    add("km", p["km_median"], b["km_median"])
    add("own", p["owners_avg"], b["owners_avg"])
    add("lease", p["ex_lease_pct"], b["ex_lease_pct"])
    return sorted(out, key=lambda s: -s["mag"])

def sig_text(s, n, y, k):
    d = f"{pct_diff(s['v'], s['base']):.0f}%"
    if s["key"] == "off":
        return pick(k + "off", [
            f"{fpct(s['v'])} מרכבי {n} {y} כבר ירדו מהכביש, {'פחות' if s['good'] else 'יותר'} מהממוצע לרכבים מאותה שנה ({fpct(s['base'])})",
            f"שיעור הירידה מהכביש ב{n} {y} הוא {fpct(s['v'])}, כ-{d} {'מתחת' if s['good'] else 'מעל'} לממוצע של בני אותו גיל",
            f"מתוך כל רכבי {n} שיוצרו ב-{y}, {fpct(s['v'])} כבר לא על הכביש, לעומת {fpct(s['base'])} בממוצע לשנתון"])
    if s["key"] == "km":
        return pick(k + "km", [
            f"הקילומטראז' החציוני בטסט האחרון הוא {fmt(s['v'])} ק\"מ, {'נמוך' if s['good'] else 'גבוה'} בכ-{d} מהממוצע לשנתון",
            f"רכב טיפוסי מהשנתון הזה הגיע לטסט עם {fmt(s['v'])} ק\"מ, לעומת {fmt(s['base'])} בממוצע לרכבים מ-{y}",
            f"במד המרחק: {fmt(s['v'])} ק\"מ בחציון, {'פחות' if s['good'] else 'יותר'} מרוב הרכבים בני אותו גיל"])
    if s["key"] == "own":
        return pick(k + "own", [
            f"לכל רכב היו בממוצע {s['v']:.1f} ידיים, {'פחות' if s['good'] else 'יותר'} מהממוצע לשנתון ({s['base']:.1f})",
            f"מספר הבעלים הממוצע הוא {s['v']:.1f}, כ-{d} {'מתחת' if s['good'] else 'מעל'} לממוצע של רכבים מ-{y}"])
    return pick(k + "lease", [
        f"{fpct(s['v'])} מהרכבים הגיעו מליסינג או מהשכרה, לעומת {fpct(s['base'])} בממוצע לשנתון",
        f"{'רק ' if s['good'] else ''}{fpct(s['v'])} מהשנתון התחילו את חייהם בליסינג או בהשכרה ({'פחות' if s['good'] else 'יותר'} מהממוצע, {fpct(s['base'])})"])

TIP = {
    "off": "כדאי לבקש היסטוריית טיפולים מלאה ולבדוק במכון את המנוע ותיבת ההילוכים",
    "km": "כדאי להשוות את מד המרחק לרשום בטסט האחרון ולבדוק בלאי של מתלים ובלמים",
    "own": "כדאי לבקש מהמוכר את רשימת הבעלים הקודמים ולבדוק למה הרכב עבר ידיים",
    "lease": "רכבי ליסינג מטופלים בדרך כלל אצל היבואן, אבל נוסעים הרבה, אז כדאי לבקש את היסטוריית הטיפולים",
}

def bottom_line_year(m, p):
    n, y = name(m), p["year"]; k = f"{m['slug']}{y}"; sig = signals(m, p)
    good = [s for s in sig if s["good"] and s["mag"] > 0.05]; bad = [s for s in sig if not s["good"] and s["mag"] > 0.05]
    parts = []
    if not sig:
        parts.append(pick(k + "h0", [f"{n} {y} עדיין חדשה יחסית, ולכן אין מספיק היסטוריה כדי לשפוט את האמינות שלה",
                                     f"לשנתון {y} של {n} עוד אין מספיק נתוני שימוש כדי להשוות אותו לרכבים אחרים"]) + ".")
    elif good and not bad:
        parts.append(pick(k + "h1", [f"{n} {y} נראית בחירה טובה ביד 2: היא עומדת טוב יותר מהממוצע של בני גילה",
                                     f"ב{n} {y} הנתונים עובדים לטובת הקונה"]) + ".")
    elif bad and not good:
        parts.append(pick(k + "h2", [f"{n} {y} דורשת בדיקה זהירה לפני קנייה: היא חלשה מהממוצע של בני גילה",
                                     f"ב{n} {y} יש יותר נקודות חולשה מנקודות חוזק בהשוואה לרכבים מאותה שנה"]) + ".")
    elif good and bad:
        parts.append(pick(k + "h3", [f"התמונה ב{n} {y} מעורבת: יש לה נקודה חזקה ונקודה חלשה",
                                     f"{n} {y} טובה מהממוצע במדד אחד וחלשה ממנו במדד אחר", f"ב{n} {y} יש גם יתרון ברור וגם משהו שכדאי לבדוק"]) + ".")
    else:
        parts.append(pick(k + "h4", [f"{n} {y} קרובה מאוד לממוצע של רכבים מאותה שנה, בלי חריגה בולטת לטובה או לרעה",
                                     f"{n} {y} היא רכב ממוצע לשנתון שלו, כך שמצב הרכב הספציפי חשוב יותר מהשנה"]) + ".")
    for s in ((good[:1] + bad[:1]) if good and bad else (good[:2] or bad[:2] or sig[:1])):
        parts.append(sig_text(s, n, y, k) + ".")
    # compare with neighbouring model years on the strongest available metric
    ys = m["years"]; i = [q["year"] for q in ys].index(y)
    key = "off_road_pct" if TODAY.year - y >= 5 else "km_median"
    def rr(q): v = q.get(key); bb = BASE[q["year"]].get(key); return v / bb if isinstance(v, (int, float)) and bb else None
    me = rr(p); nb = [q for q in (ys[i - 1] if i else None, ys[i + 1] if i + 1 < len(ys) else None) if q and rr(q) is not None]
    if me is not None and nb:
        best = min(nb, key=rr)
        if rr(best) < me - 0.08:
            parts.append(pick(k + "nb", [f"אם אפשר להתגמש בשנה, {mlink(m, best)} עומדת טוב יותר במדד הזה",
                                         f"שווה להציץ גם ב{mlink(m, best)}, שיצאה טובה יותר יחסית לבני גילה"]) + ".")
        elif me < min(rr(q) for q in nb) - 0.08:
            parts.append(pick(k + "nb2", [f"מבין השנתונים הסמוכים של {n}, {y} הוא מהטובים",
                                          f"בהשוואה לשנים הסמוכות של אותו דגם, {y} בולטת לטובה"]) + ".")
    if (p.get("open_recall_pct") or 0) >= 0.5:
        parts.append(f"ל-{fpct(p['open_recall_pct'])} מהרכבים יש ריקול פתוח, לכן חשוב לבדוק את הרכב הספציפי לפי מספר רישוי.")
    elif bad:
        parts.append(TIP[bad[0]["key"]] + ".")
    return " ".join(parts)

def bottom_line_hub(m):
    n = name(m); k = m["slug"]; ys = m["years"]
    total = sum(q["cars"] for q in ys)
    def rr(q, key): v = q.get(key); bb = BASE[q["year"]].get(key); return v / bb if isinstance(v, (int, float)) and bb else None
    old = [q for q in ys if TODAY.year - q["year"] >= 5 and rr(q, "off_road_pct") is not None]
    km = [q for q in ys if rr(q, "km_median") is not None]
    parts = [pick(k + "t", [f"על הכביש בישראל יש {fmt(total)} רכבי {n} מהשנים {ys[0]['year']} עד {ys[-1]['year']}",
                            f"{n} הוא דגם נפוץ ביד 2: {fmt(total)} רכבים מ-{ys[0]['year']} עד {ys[-1]['year']} עדיין רשומים כפעילים"]) + "."]
    if len(old) >= 2:
        b1 = min(old, key=lambda q: rr(q, "off_road_pct")); w1 = max(old, key=lambda q: rr(q, "off_road_pct"))
        parts.append(pick(k + "s", [f"מבין השנתונים הוותיקים, {mlink(m, b1)} שרדה הכי טוב ביחס לבני גילה, ו{mlink(m, w1)} הכי פחות",
                                    f"בשרידות על הכביש, הבחירה הבולטת היא {mlink(m, b1)}, והחלשה היא {mlink(m, w1)}"]) + ".")
    elif old:
        q = old[0]; parts.append(f"ב{mlink(m, q)} כבר ירדו מהכביש {fpct(q['off_road_pct'])}, לעומת {fpct(BASE[q['year']]['off_road_pct'])} בממוצע לשנתון.")
    if len(km) >= 2:
        lo = min(km, key=lambda q: rr(q, "km_median"))
        parts.append(pick(k + "k", [f"ביחס לגיל, הקילומטראז' הנמוך ביותר נמצא ב{mlink(m, lo)} ({fmt(lo['km_median'])} ק\"מ בחציון)",
                                    f"מי שמחפש רכב שנסע מעט יחסית לגילו, כדאי שיתחיל מ{mlink(m, lo)}"]) + ".")
    lease = [q for q in ys if q.get("ex_lease_pct") is not None]
    if lease:
        avg = sum(q["ex_lease_pct"] for q in lease) / len(lease); bavg = sum(BASE[q["year"]]["ex_lease_pct"] for q in lease) / len(lease)
        if pct_diff(avg, bavg) > 15:
            parts.append(f"{n} {'נפוץ במיוחד' if avg > bavg else 'פחות נפוץ'} בציי ליסינג: בממוצע {fpct(avg)} מהרכבים הגיעו מליסינג או השכרה, לעומת {fpct(bavg)} בשוק.")
    rec = [q for q in ys if (q.get("open_recall_pct") or 0) >= 0.5]
    if rec:
        parts.append(f"בשנתונים {', '.join(str(q['year']) for q in rec)} יש ריקולים פתוחים ביותר מחצי אחוז מהרכבים, ושם חשוב במיוחד לבדוק לפי מספר רישוי.")
    return " ".join(parts)

def bottom_line_box(txt):
    return f'<div class="bottomline"><b>בשורה התחתונה:</b> {txt}</div>'


# ---------- fuel consumption + safety per trim (catalog) ----------
ALL_FEATS = 10
def lrange(ts):
    v = sorted(t["l100"] for t in ts if t.get("l100"))
    return (v[0], v[-1]) if v else None
def fuel_line(n, y, ts):
    r = lrange(ts)
    if not r: return ""
    if r[0] == r[1]: return f"צריכת הדלק של {n} {y} היא כ-{r[0]} ליטר ל-100 ק\"מ"
    return f"צריכת הדלק של {n} {y} נעה בין {r[0]} ל-{r[1]} ליטר ל-100 ק\"מ, לפי המנוע והגימור"
def fuel_safety_html(n, y, ts):
    if not ts: return ""
    def eng(t):
        tech = t.get("tech") or ""; tech = "היברידי" if "היברידי" in tech else ("פלאג-אין" if "PLUG" in tech.upper() else "")
        fuel = "חשמלי" if (t.get("fuel") or "") == "חשמל" else ("דיזל" if "דיזל" in (t.get("fuel") or "") else "")
        cc = f"{t['cc'] / 1000:.1f}" if t.get("cc") else ""
        return " ".join(x for x in (cc, tech or fuel, f"{t['hp']} כ\"ס" if t.get("hp") else "") if x) or "–"
    rows = "".join(f'<tr><td>{e(t["trim"] or "–")}</td><td>{e(eng(t))}</td><td>{t["l100"] if t.get("l100") else "–"}</td><td>{len(t["feats"])}/{ALL_FEATS}</td></tr>' for t in ts)
    bags = sorted({t["airbags"] for t in ts if t.get("airbags")}); zh = sorted({t["zihum"] for t in ts if t.get("zihum")})
    extra = (f"מספר כריות האוויר: {bags[0] if len(bags) == 1 else f'{bags[0]} עד {bags[-1]}'}. " if bags else "") + (f"קבוצת זיהום: {zh[0] if len(zh) == 1 else f'{zh[0]} עד {zh[-1]}'} (1 הכי נקי, 15 הכי מזהם)." if zh else "")
    common = set.intersection(*(set(t["feats"]) for t in ts)) if ts else set()
    some = sorted(set().union(*(set(t["feats"]) for t in ts)) - common)
    order = lambda xs: [h for h in FEAT_ORDER if h in xs]
    fl = fuel_line(n, y, ts)
    feats = ""
    if common: feats += f"<p><b>בכל הגימורים:</b> {', '.join(order(common))}.</p>"
    if some: feats += f"<p><b>רק בחלק מהגימורים:</b> {', '.join(order(some))}. כדאי לבדוק מה יש ברכב הספציפי.</p>"
    if not common and not some: feats = "<p>לפי הקטלוג, לרכבים מהשנתון הזה אין מערכות סיוע לנהג מהרשימה של משרד התחבורה.</p>"
    return f"""<section class="card"><h2>צריכת דלק ובטיחות לפי גימור</h2>{f"<p>{e(fl)}.</p>" if fl else ""}
<div class="tablewrap"><table><thead><tr><th>גימור</th><th>מנוע</th><th>ליטר ל-100</th><th>מערכות סיוע</th></tr></thead><tbody>{rows}</tbody></table></div>{f"<p>{e(extra)}</p>" if extra else ""}
<h3>מערכות בטיחות וסיוע לנהג</h3>{feats}
<p class="note">מקטלוג הדגמים של משרד התחבורה. צריכת הדלק מחושבת מפליטת ה-CO2 הרשמית ולכן היא הערכה; בנסיעה רגילה היא בדרך כלל גבוהה יותר. "מערכות סיוע" סופר כמה מתוך 10 המערכות שבקטלוג קיימות בגימור.</p></section>"""
FEAT_ORDER = ["בלימה אוטונומית", "בקרת סטייה מנתיב", "ניטור מרחק מלפנים", "זיהוי הולכי רגל", "זיהוי רכב בשטח מת", "בקרת שיוט אדפטיבית",
              "זיהוי תמרורים", "אורות גבוהים אוטומטיים", "מצלמת רוורס", "בקרת יציבות"]

def car_ld(m, p, url):
    s = p.get("spec") or {}; ts = p.get("trim_specs") or []
    d = {"@context": "https://schema.org", "@type": "Car", "name": f"{name(m)} {p['year']}", "url": f"{SITE}/{url}",
         "brand": {"@type": "Brand", "name": m["brand"]}, "model": m["model"], "vehicleModelDate": str(p["year"]),
         "productionDate": str(p["year"])}
    if image_ld(m): d["image"] = image_ld(m)
    if s.get("delek_nm"): d["fuelType"] = s["delek_nm"]
    if s.get("merkav"): d["bodyType"] = s["merkav"]
    if s.get("mispar_moshavim"): d["seatingCapacity"] = s["mispar_moshavim"]
    if s.get("mispar_dlatot"): d["numberOfDoors"] = s["mispar_dlatot"]
    if s.get("mispar_kariot_avir"): d["numberOfAirbags"] = s["mispar_kariot_avir"]
    if s.get("nefah_manoa") or s.get("koah_sus"):
        d["vehicleEngine"] = {"@type": "EngineSpecification", **({"engineDisplacement": {"@type": "QuantitativeValue", "value": s["nefah_manoa"], "unitCode": "CMQ"}} if s.get("nefah_manoa") else {}),
                              **({"enginePower": {"@type": "QuantitativeValue", "value": s["koah_sus"], "unitCode": "BHP"}} if s.get("koah_sus") else {})}
    r = lrange(ts)
    if r: d["fuelConsumption"] = {"@type": "QuantitativeValue", "minValue": r[0], "maxValue": r[1], "unitText": "ליטר ל-100 ק\"מ"}
    if p.get("km_median"): d["mileageFromOdometer"] = {"@type": "QuantitativeValue", "value": p["km_median"], "unitCode": "KMT", "description": "חציון בטסט האחרון"}
    return d

def shek_range(lo, hi): return f"{fmt(lo)} ₪" if not hi or hi == lo else f"{fmt(lo)} עד {fmt(hi)} ₪"
def new_today(m, root="../"):
    """price block of the same model bought new today, when it has a new/ page"""
    nm = NEW_BY_SLUG.get(m["slug"])
    if not nm: return ""
    pf = nm["main_from"] or nm["price_from"]
    return (f'<div class="p"><span>{e(name(m))} חדשה היום</span><b>מ-{fmt(pf)} ₪</b>'
            f'<a href="{root}new/{nm["slug"]}.html">כל הגרסאות והמחירים</a></div>') if pf else ""
USED_PRICE_NOTE = "מחיר יד 2 אין במאגרים הציבוריים. הוא תלוי בקילומטראז', במספר הידיים ובמצב, ובדרך כלל נמוך בהרבה ממחיר החדש."
def price_bar_year(m, p):
    y = p["year"]; nt = new_today(m)
    old = (f'<div class="p"><span>מחיר כשהיה חדש ({y})</span><b>{shek_range(*p["price_new"])}</b></div>') if p["price_new"] else ""
    if not (old or nt): return ""
    return f'<div class="pricebar"><div class="row">{old}{nt}</div><p class="note">{USED_PRICE_NOTE}</p></div>'
def price_bar_hub(m):
    Y = [q for q in m["years"] if q.get("price_new")]; nt = new_today(m)
    if not (Y or nt): return ""
    chips = "".join(f'<a href="{q["year"]}.html"><span>{q["year"]}</span><b>{fmt(q["price_new"][0])} ₪</b></a>' for q in reversed(Y))
    return (f'<div class="pricebar">{f"<div class=row>{nt}</div>" if nt else ""}'
            + (f'<div class="p"><span>מחיר כשהיה חדש, לפי שנתון (הגרסה הזולה)</span></div><div class="yp">{chips}</div>' if chips else "")
            + f'<p class="note">{USED_PRICE_NOTE}</p></div>')

def model_year_page(m, p, all_pages):
    n, y, b = name(m), p["year"], BASE[p["year"]]
    url = f"{m['slug']}/{y}.html"
    head, pros, cons, notes = verdict(m, p)
    s = p["spec"]; fuel = p["fuel"][0][0] if p["fuel"] else s.get("delek_nm")
    hp = p["hp_range"]; cc = p["cc_range"]
    def rng(r, unit=""): return "–" if not r else (f"{fmt(r[0])}{unit}" if r[0] == r[1] else f"{fmt(r[0])} עד {fmt(r[1])}{unit}")
    title = f"{n} {y}: כדאי לקנות? אמינות, ק\"מ, ידיים וריקולים"
    desc = (f"{fmt(p['cars'])} רכבי {n} {y} על הכביש. {fpct(p['off_road_pct'])} ירדו מהכביש, ק\"מ חציוני {fmt(p['km_median'])}, "
            f"{p['owners_avg'] or '–'} ידיים בממוצע. נתוני משרד התחבורה, מתעדכן.")
    years_nav = "".join(f'<a href="{q["year"]}.html"{" aria-current=\"page\"" if q["year"] == y else ""}>{q["year"]}</a>' for q in m["years"])
    chips = (f'<span class="chip"><b>{fmt(p["cars"])}</b> על הכביש</span>'
             f'<span class="chip">ירדו מהכביש <b>{fpct(p["off_road_pct"])}</b></span>'
             f'<span class="chip">ק"מ חציוני <b>{fmt(p["km_median"])}</b></span>'
             f'<span class="chip">{OWN(y)} <b>{p["owners_avg"] or "–"}</b></span>'
             + (f'<span class="chip warn"><b>{len(p["recalls"])}</b> ריקולים</span>' if p["recalls"] else ""))
    li = lambda xs, cls: "".join(f'<li class="{cls}">{e(x)}</li>' for x in xs)
    # rivals: same segment, same year
    rivals = [(name(o), q["off_road_pct"], "me" if o is m else "", f"../{o['slug']}/{y}.html") for o in MODELS if o["segment"] == m["segment"]
              for q in o["years"] if q["year"] == y and q["off_road_pct"] is not None]
    rivals.sort(key=lambda r: r[1])
    if len(rivals) > 11:  # keep the chart short: this model plus its 10 closest rivals
        i = next(k for k, r in enumerate(rivals) if r[2] == "me"); lo = max(0, min(i - 5, len(rivals) - 11)); rivals = rivals[lo:lo + 11]
    rivals.append((f"ממוצע שנתון {y}", b["off_road_pct"] or 0, "avg"))
    rival_links = [(o, q) for o in MODELS if o is not m and o["segment"] == m["segment"] for q in o["years"] if q["year"] == y]
    idx = [q["year"] for q in m["years"]].index(y)
    prev_q = m["years"][idx - 1] if idx > 0 else None; next_q = m["years"][idx + 1] if idx + 1 < len(m["years"]) else None
    seq = " · ".join(filter(None, [f"השנתון הקודם באתר: {mlink(m, prev_q)}" if prev_q else "", f"השנתון הבא: {mlink(m, next_q)}" if next_q else ""]))
    # in-text comparison to the closest rivals, by survival for older cars, by km otherwise
    key = "off_road_pct" if TODAY.year - y >= 5 else "km_median"
    lab = "ירדו מהכביש" if key == "off_road_pct" else 'ק"מ חציוני'
    fv = fpct if key == "off_road_pct" else fmt
    rv = sorted(((o, q) for o, q in rival_links if q[key] is not None and p[key] is not None), key=lambda t: abs(t[1][key] - p[key]))[:3]
    cmp_html = ""
    if rv:
        cmp_html = (f'<p>בהשוואה למתחרים מאותה שנה ({lab}): {e(n)} {y} עם {fv(p[key])}, '
                    + ", ".join(f"{mlink(o, q)} עם {fv(q[key])}" for o, q in rv) + ".</p>")
    alts = []
    if p["price_new"]:
        base_price = p["price_new"][0]
        alts = sorted(((o, q) for o, q in ALL if o is not m and abs(q["year"] - y) <= 1 and q["price_new"]
                       and abs(q["price_new"][0] - base_price) / base_price <= 0.12), key=lambda t: (abs(t[1]["year"] - y), abs(t[1]["price_new"][0] - base_price)))
        seen = set(); alts = [t for t in alts if not (t[0]["slug"] in seen or seen.add(t[0]["slug"]))][:6]
    alt_items = "".join(mlink(o, q, f"{name(o)} {q['year']} · ₪{fmt(q['price_new'][0])}") for o, q in alts)
    alt_html = (f'<section class="card"><h2>חלופות באותו טווח מחיר</h2><p class="note">דגמים שעלו חדשים בערך כמו {e(n)} {y} '
                f'(₪{fmt(p["price_new"][0])}), משנה קרובה.</p><div class="related">{alt_items}</div></section>') if alts else ""
    km_html = (f"""<section class="card"><h2>קילומטראז' ובעלויות</h2><dl class="specs">
<div><dt>ק"מ חציוני בטסט האחרון</dt><dd>{fmt(p['km_median'])}</dd></div><div><dt>ממוצע לשנתון {y}</dt><dd>{fmt(b['km_median'])}</dd></div>
<div><dt>{OWN(y)}</dt><dd>{p['owners_avg'] or '–'}</dd></div><div><dt>ממוצע לשנתון</dt><dd>{b['owners_avg'] or '–'}</dd></div>
<div><dt>הגיעו מליסינג או השכרה</dt><dd>{fpct(p['ex_lease_pct'])}</dd></div><div><dt>ממוצע לשנתון</dt><dd>{fpct(b['ex_lease_pct'])}</dd></div>
</dl><p class="note">הקילומטראז' לפי הטסט האחרון שדווח, על בסיס {fmt(p['km_n'])} רכבים. ידיים לפי רישום הבעלויות, בלי תקופות אצל סוחר. רישום הבעלויות הציבורי מתחיל ב-2017, לכן ברכבים ישנים יותר נספרים רק הבעלים מאז.</p></section>""" if p["km_median"] is not None else
               f'<section class="card"><h2>קילומטראז\' ובעלויות</h2><p>למאגר הציבורי אין נתוני קילומטראז\', ידיים וליסינג לרכבים משנת {y}. הנתונים האלה קיימים רק מ-2017. לפני קנייה כדאי לבקש היסטוריית בעלויות ולבדוק במכון.</p></section>')
    rk = rank_of(m, p, f"survival-{m['segment']}")
    rank_html = (f'<p>במקום <b>{rk[0]}</b> מתוך {rk[1]} ב<a href="../rankings/survival-{m["segment"]}.html">דירוג השרידות של רכבים {SEG_HE[m["segment"]]}</a>.</p>') if rk else ""
    specs = [("נפח מנוע", rng(cc, ' סמ"ק')), ("כוח סוס", rng(hp)), ("דלק / הנעה", fuel or "–"),
             ("תיבת הילוכים", {1: "אוטומטית", 0: "ידנית"}.get(s.get("automatic_ind"), "–")),
             ("כריות אוויר", fmt(s.get("mispar_kariot_avir")) if s.get("mispar_kariot_avir") else "–"),
             ("מרכב", s.get("merkav") or "–"), ("דלתות / מושבים", f"{s.get('mispar_dlatot') or '–'} / {s.get('mispar_moshavim') or '–'}"),
             ("משקל כולל", f"{fmt(s.get('mishkal_kolel'))} ק\"ג" if s.get("mishkal_kolel") else "–"),
             ("פליטת CO₂", f"{fmt(s.get('kamut_CO2'))} גרם/ק\"מ" if s.get("kamut_CO2") else "–")]
    spec_html = "".join(f"<div><dt>{e(k)}</dt><dd>{e(str(v))}</dd></div>" for k, v in specs)
    rec_html = "".join(
        f'<div class="recall"><h3>{e(r["desc"][:160] or r["type"] or "ריקול")}</h3><p>{e(r["type"] or "")}'
        f'{" · הודעה מ-" + str(r["year"]) if r["year"] else ""}{" · " + FIX_HE.get(r["fix"], r["fix"]) if r["fix"] else ""}'
        f'{" · " + fmt(r["open_cars"]) + " רכבים עוד לא תוקנו" if r["open_cars"] else ""}</p></div>' for r in p["recalls"][:6])
    if not rec_html: rec_html = f"<p>לא נמצאו קריאות ריקול לדגם משנת {y} במאגר משרד התחבורה.</p>"
    more = len(p["recalls"]) - 6
    mix = (f'<div><h3>סוג דלק</h3><ul>{"".join(f"<li>{e(k)}: {fpct(100 * v / p["cars"])}</li>" for k, v in p["fuel"] if 100 * v / p["cars"] >= 0.5)}</ul></div>'
           f'<div><h3>רמות גימור נפוצות</h3><ul>{"".join(f"<li>{e(k)}</li>" for k, _ in p["trims"][:5])}</ul></div>'
           f'<div><h3>צבעים נפוצים</h3><ul>{"".join(f"<li>{e(k)}</li>" for k, _ in p["colors"][:5])}</ul></div>'
           f'<div><h3>בעלות היום</h3><ul>{"".join(f"<li>{e(k)}: {fpct(100 * v / p["cars"])}</li>" for k, v in p["owner_now"] if 100 * v / p["cars"] >= 0.5)}</ul></div>')
    faq = [
        (f"האם {n} {y} רכב טוב לקנות?", head + " " + " ".join(pros[:2] + cons[:2])),
        (f"כמה {n} {y} יש בישראל?", f"לפי מאגר הרישוי של משרד התחבורה, {fmt(p['cars'])} רכבים פרטיים פעילים נכון ל-{TODAY_HE}."),
        *([] if not p["km_median"] else [(f"מה הקילומטראז' הממוצע של {n} {y}?", f"הקילומטראז' החציוני שנמדד בטסט האחרון הוא {fmt(p['km_median'])} ק\"מ (על בסיס {fmt(p['km_n'])} רכבים). הממוצע לכל הרכבים הפרטיים משנת {y} הוא {fmt(b['km_median'])} ק\"מ.")]),
        (f"כמה ידיים יש בממוצע ל{n} {y}?", f"בממוצע {p['owners_avg'] or '–'} בעלים לרכב לפי רישום הבעלויות (בלי סוחרים{'' if y >= 2017 else ', מאז 2017'}). {fpct(p['ex_lease_pct'])} מהרכבים הגיעו מליסינג או מהשכרה."),
        (f"האם יש ריקולים ל{n} {y}?", (f"כן, נמצאו {len(p['recalls'])} קריאות ריקול רלוונטיות. ל-{fmt(p['open_recall_cars'])} רכבים יש ריקול פתוח שלא תוקן." if p["recalls"] else "לא נמצאו קריאות ריקול במאגר.")),
        *([(f"כמה דלק צורכת {n} {y}?", fuel_line(n, y, p.get("trim_specs") or []) + ". זו הערכה לפי פליטת ה-CO2 הרשמית בקטלוג משרד התחבורה.")] if lrange(p.get("trim_specs") or []) else []),
        *([(f"אילו מערכות בטיחות יש ב{n} {y}?", "לפי קטלוג משרד התחבורה: " + ", ".join(h for h in FEAT_ORDER if any(h in t["feats"] for t in p["trim_specs"])) + ". חלק מהמערכות קיימות רק בגימורים מסוימים.")] if any(t["feats"] for t in (p.get("trim_specs") or [])) else []),
        (f"כמה עלתה {n} {y} חדשה?", (f"במחירון היבואן, בין ₪{fmt(p['price_new'][0])} ל-₪{fmt(p['price_new'][1])} לפי רמת הגימור." if p["price_new"] else "אין מחיר מחירון לשנה הזו במאגר.")),
    ]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(ans)}</p></details>" for q, ans in faq)
    jsonld = [
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in faq]},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "דף הבית", "item": f"{SITE}/index.html"},
            {"@type": "ListItem", "position": 2, "name": m["brand"], "item": f"{SITE}/brands/{m['brand_slug']}.html"},
            {"@type": "ListItem", "position": 3, "name": n, "item": f"{SITE}/{m['slug']}/index.html"},
            {"@type": "ListItem", "position": 4, "name": str(y), "item": f"{SITE}/{url}"}]},
        car_ld(m, p, url),
    ]
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="../brands/{m['brand_slug']}.html">{e(m['brand'])}</a> › <a href="index.html">{e(n)}</a> › {y}</div>
<h1>{e(n)} {y}: כדאי לקנות?</h1>
{price_bar_year(m, p)}
{bottom_line_box(bottom_line_year(m, p))}
<p class="lede">סיכום מנתוני משרד התחבורה על {fmt(p['cars'])} רכבי {e(n)} משנת {y} שעדיין על הכביש: אמינות, קילומטראז', ידיים, ריקולים ומחיר כשהיה חדש.</p>
<div class="chips">{chips}</div></div>
<nav class="years" aria-label="שנות ייצור">{years_nav}</nav>
{f'<p class="note">{seq} · <a href="index.html">{e(n)} יד 2: איזו שנה הכי כדאי</a></p>' if seq else f'<p class="note"><a href="index.html">{e(n)} יד 2: איזו שנה הכי כדאי</a></p>'}
{figure(m, "thumb", y)}
<section class="card verdict"><h2>יתרונות וחסרונות</h2><p class="head">{e(head)}</p>
<ul>{li(pros, "pro")}{li(cons, "con")}{li(notes, "")}</ul>
{cmp_html}{rank_html}
<p class="note">ההשוואה היא מול כל הרכבים הפרטיים משנת ייצור {y}. "ירדו מהכביש" כולל רכבים שנגרטו אחרי תאונה או בלאי, לכן זה מדד גס לאמינות ולשרידות.</p></section>
{chat_box(m, y)}
{lead_box("insurance", n, y)}
<section class="card"><h2>אמינות: כמה ירדו מהכביש</h2><p class="note">אחוז מהרכבים משנת {y} שבוטלו סופית, מול רכבים {SEG_HE[m['segment']]} פופולריים מאותה שנה. נמוך יותר עדיף.</p>
{bars(rivals)}<p class="note">{f'<a href="../years/{y}.html">כל הרכבים משנת {y}</a> · ' if y in YEARS else ''}<a href="../rankings/survival.html">דירוג השרידות הכללי</a></p></section>
{km_html}
<section class="card"><h2>מפרט טכני</h2><dl class="specs">{spec_html}</dl><p class="note">לפי קטלוג הדגמים של משרד התחבורה, לגרסה הנפוצה ביותר. טווח מוצג כשיש כמה גרסאות.</p></section>
{fuel_safety_html(n, y, p.get("trim_specs") or [])}
<section class="card"><h2>ריקולים</h2>{rec_html}{f'<p class="note">ועוד {more} קריאות.</p>' if more > 0 else ''}
<p class="note">לפני קנייה כדאי לבדוק לפי מספר הרכב אם נשאר ריקול פתוח.</p></section>
<section class="card"><h2>איך נראות {e(n)} {y} על הכביש</h2><div class="mix">{mix}</div></section>
{lead_box("finance", n, y)}
<section class="card"><h2>שאלות נפוצות</h2>{faq_html}</section>
{alt_html}
<section class="card"><h2>להשוות לדגמים אחרים משנת {y}</h2><div class="related">{''.join(mlink(o, q) for o, q in rival_links)}</div></section>
<section class="card"><h2>עוד באתר</h2>{more_links(m, y)}</section>"""
    return url, page(title, desc, url, body, 1, jsonld)


# ---------- interactive: slide through model years ----------
def play_widget(m):
    n = name(m); Y = [q for q in m["years"] if q.get("off_road_pct") is not None]
    if len(Y) < 3: return ""
    data = [{"y": q["year"], "s": round(100 - q["off_road_pct"], 1), "a": round(100 - BASE[q["year"]]["off_road_pct"], 1),
             "c": q["cars"], "k": q.get("km_median"), "o": q.get("owners_avg"), "p": (q["price_new"] or [None])[0]} for q in Y]
    start = min(range(len(Y)), key=lambda i: abs(TODAY.year - Y[i]["year"] - 8))
    lo = min(min(d["s"], d["a"]) for d in data); lo = max(0, int(lo // 10 * 10) - 10)
    bars = "".join(f'<div class="pb" data-i="{i}"><i style="height:{(d["s"] - lo) / (100 - lo) * 100:.1f}%"></i><em style="bottom:{(d["a"] - lo) / (100 - lo) * 100:.1f}%"></em><span>{str(d["y"])[2:]}</span></div>' for i, d in enumerate(data))
    return f"""<section class="card play" id="play"><h2>כמה {e(n)} שורדות עם השנים</h2>
<p class="note">מזיזים את הסרגל ובוחרים שנת ייצור.</p>
<div class="pv"><b data-v="s"></b><span>מרכבי {e(n)} <span data-v="y"></span> עדיין על הכביש</span></div>
<div class="pbars" style="--lo:{lo}">{bars}</div>
<input type="range" min="0" max="{len(data) - 1}" value="{start}" step="1" aria-label="שנת ייצור" dir="ltr">
<p class="pt" data-v="t"></p>
<dl class="pstats"><div><dt>על הכביש היום</dt><dd data-v="c"></dd></div><div><dt>ק"מ חציוני בטסט</dt><dd data-v="k"></dd></div><div><dt>ידיים בממוצע</dt><dd data-v="o"></dd></div><div><dt>מחיר כשהיה חדש</dt><dd data-v="p"></dd></div></dl>
<p class="note"><span class="lg s"></span> {e(n)} <span class="lg a"></span> ממוצע לכל הרכבים מאותה שנה. "על הכביש" = לא בוטלו סופית, לפי משרד התחבורה.</p>
<script>(()=>{{const D={json.dumps(data)},w=document.getElementById('play'),r=w.querySelector('input'),B=[...w.querySelectorAll('.pb')],v=k=>w.querySelector('[data-v="'+k+'"]'),f=x=>x==null?'–':Math.round(x).toLocaleString('he-IL');let sent=0;
function show(i){{const d=D[i];B.forEach((b,j)=>b.classList.toggle('on',j==i));v('s').textContent=d.s+'%';v('y').textContent=d.y;
const diff=Math.round((d.s-d.a)*10)/10;v('t').textContent=diff>0.5?'יותר מהממוצע לשנתון ('+d.a+'%). שרדו טוב יחסית.':diff<-0.5?'פחות מהממוצע לשנתון ('+d.a+'%). כדאי בדיקה יסודית לפני קנייה.':'בערך כמו הממוצע לשנתון ('+d.a+'%).';
v('c').textContent=f(d.c);v('k').textContent=f(d.k);v('o').textContent=d.o?d.o.toFixed(1):'–';v('p').textContent=d.p?f(d.p)+' ₪':'–'}}
r.addEventListener('input',()=>{{show(+r.value);if(!sent){{sent=1;(window.dataLayer=window.dataLayer||[]).push({{event:'chart_interact',chart:'survival_slider'}})}}}});
B.forEach((b,j)=>b.addEventListener('click',()=>{{r.value=j;r.dispatchEvent(new Event('input'))}}));show(+r.value)}})()</script></section>"""

def hub_page(m):
    n = name(m); url = f"{m['slug']}/index.html"; Y = m["years"]
    def best(key, flt, label, fv, why):
        rows = [(q, ratio(q[key], BASE[q["year"]][key])) for q in Y if flt(q) and q[key] is not None]
        rows = [r for r in rows if r[1] is not None]
        if len(rows) < 3: return ""
        q, r = min(rows, key=lambda t: t[1])
        if r > 0.97: return ""                        # no year clearly better than its cohort
        return (f'<div class="pick"><span>{e(label)}</span><b><a href="{q["year"]}.html">{e(n)} {q["year"]}</a></b>'
                f'<span>{e(why)}: {fv(q[key])}, {vs_avg(r)} של השנתון</span></div>')
    picks = "".join([
        best("off_road_pct", lambda q: TODAY.year - q["year"] >= 5, "השנתון ששרד הכי טוב", fpct, "ירדו מהכביש"),
        best("km_median", lambda q: True, "הכי מעט קילומטראז' יחסית לגיל", fmt, 'ק"מ חציוני'),
        best("owners_avg", lambda q: q["year"] >= 2017, "הכי מעט ידיים", lambda v: f"{v:.1f}", "ידיים בממוצע"),
        best("ex_lease_pct", lambda q: True, "הכי פחות מליסינג", fpct, "הגיעו מליסינג"),
    ])
    rec_years = [q for q in Y if q["open_recall_cars"] and (q["open_recall_pct"] or 0) >= 0.5]
    if rec_years:
        picks += ('<div class="pick warn"><span>לבדוק ריקול פתוח לפני קנייה</span><b>'
                  + ", ".join(f'<a href="{q["year"]}.html">{q["year"]}</a>' for q in rec_years)
                  + '</b><span>שנים שבהן ליותר מ-0.5% מהרכבים יש ריקול שלא תוקן</span></div>')
    def rng(r, unit=""): return "–" if not r else (f"{fmt(r[0])}{unit}" if r[0] == r[1] else f"{fmt(r[0])}–{fmt(r[1])}{unit}")
    rows = "".join(f'<tr><td><a href="{q["year"]}.html">{e(n)} {q["year"]}</a></td><td>{fmt(q["cars"])}</td><td>{fpct(q["off_road_pct"])}</td>'
                   f'<td>{fmt(q["km_median"])}</td><td>{q["owners_avg"] or "–"}</td><td>{fpct(q["ex_lease_pct"])}</td><td>{len(q["recalls"])}</td>'
                   f'<td>{"₪" + fmt(q["price_new"][0]) if q["price_new"] else "–"}</td></tr>' for q in Y)
    eng = "".join(f'<tr><td><a href="{q["year"]}.html">{q["year"]}</a></td><td>{rng(q["cc_range"])}</td><td>{rng(q["hp_range"])}</td>'
                  f'<td>{e(", ".join(k for k, v in q["fuel"] if v / q["cars"] >= 0.05))}</td><td>{e(", ".join(k for k, _ in q["trims"][:3]))}</td></tr>' for q in Y)
    total = sum(q["cars"] for q in Y)
    faq = [
        (f"איזו שנה של {n} הכי כדאי לקנות יד 2?", "לפי הנתונים: " + "; ".join(
            f"{lbl} {q['year']}" for lbl, q in [
                ("השנתון ששרד הכי טוב הוא", min((q for q in Y if TODAY.year - q["year"] >= 5 and ratio(q["off_road_pct"], BASE[q["year"]]["off_road_pct"])),
                                              key=lambda q: ratio(q["off_road_pct"], BASE[q["year"]]["off_road_pct"]), default=None)),
                ("הכי מעט קילומטראז' יחסית לגיל:", min((q for q in Y if ratio(q["km_median"], BASE[q["year"]]["km_median"])),
                                                     key=lambda q: ratio(q["km_median"], BASE[q["year"]]["km_median"]), default=None)),
            ] if q) + ". כדאי תמיד לבדוק את הרכב הספציפי במכון."),
        *([(f"כמה דלק צורכת {n}?", f"לפי קטלוג משרד התחבורה, בין {lrange([t for q in Y for t in (q.get('trim_specs') or [])])[0]} ל-{lrange([t for q in Y for t in (q.get('trim_specs') or [])])[1]} ליטר ל-100 ק\"מ, לפי שנה, מנוע וגימור. זו הערכה לפי פליטת ה-CO2 הרשמית.")] if lrange([t for q in Y for t in (q.get('trim_specs') or [])]) else []),
        (f"כמה {n} יד 2 יש בישראל?", f"בשנים שמופיעות כאן יש {fmt(total)} רכבי {n} פרטיים פעילים לפי מאגר הרישוי, נכון ל-{TODAY_HE}."),
        (f"איזה מנוע יש ל{n}?", "לפי קטלוג הדגמים: " + "; ".join(f"{q['year']}: {rng(q['cc_range'], ' סמ\"ק')}" for q in Y[-3:]) + "."),
        (f"באילו שנים של {n} יש ריקולים?", ("בשנים " + ", ".join(str(q["year"]) for q in Y if q["recalls"]) + ". בעמוד של כל שנה מפורטות התקלות.") if any(q["recalls"] for q in Y) else "לא נמצאו ריקולים בשנים שמופיעות כאן."),
    ]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(ans)}</p></details>" for q, ans in faq)
    jsonld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in faq]},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "דף הבית", "item": f"{SITE}/index.html"},
            {"@type": "ListItem", "position": 2, "name": m["brand"], "item": f"{SITE}/brands/{m['brand_slug']}.html"},
            {"@type": "ListItem", "position": 3, "name": f"{n} יד 2", "item": f"{SITE}/{url}"}]}]
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="../brands/{m['brand_slug']}.html">{e(m['brand'])}</a> › {e(n)} יד 2</div>
<h1>{e(n)} יד 2: איזו שנה הכי כדאי לקנות?</h1>
{price_bar_hub(m)}
{bottom_line_box(bottom_line_hub(m))}
<p class="lede">השוואה בין השנתונים של {e(n)} לפי נתוני משרד התחבורה: כמה שרדו על הכביש, קילומטראז', ידיים, ליסינג וריקולים. כל שנתון מושווה לממוצע של כל הרכבים מאותה שנה, כדי שרכב חדש לא ייראה טוב רק בגלל הגיל.</p></div>
{play_widget(m)}
{chat_box(m)}
{lead_box("insurance", n, "יד 2")}
{figure(m)}
{f'<section class="card"><h2>השנתונים הבולטים</h2><div class="picks">{picks}</div></section>' if picks else f'<section class="card"><h2>השנתונים הבולטים</h2><p>אין שנתון של {e(n)} שבולט לטובה מול הממוצע של שנתו. ההבדלים בין השנים קטנים, ולכן מצב הרכב הספציפי חשוב יותר מהשנה.</p></section>'}
<section class="card"><h2>כל השנתונים במבט אחד</h2><div class="tablewrap"><table><thead><tr><th>שנתון</th><th>על הכביש</th><th>ירדו מהכביש</th><th>ק"מ חציוני</th><th>ידיים</th><th>מליסינג</th><th>ריקולים</th><th>מחיר חדש מ-</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>
<section class="card"><h2>מנועים וגימורים לפי שנה</h2><div class="tablewrap"><table><thead><tr><th>שנה</th><th>נפח מנוע (סמ"ק)</th><th>כוח סוס</th><th>דלק</th><th>גימורים נפוצים</th></tr></thead><tbody>{eng}</tbody></table></div>
<p class="note">ק"מ, ידיים וליסינג קיימים במאגר הציבורי רק לרכבים מ-2017 ואילך, לכן בשנים קודמות מופיע "–".</p>
<p class="note">לפי קטלוג הדגמים ומאגר הרישוי. כשמחפשים מודעה, כדאי לבדוק שהמנוע והגימור תואמים לשנה.</p></section>
{lead_box("finance", n, "יד 2")}
<section class="card"><h2>שאלות נפוצות</h2>{faq_html}</section>
<section class="card"><h2>דגמים {SEG_HE[m['segment']]} נוספים</h2><div class="related">{''.join(f'<a href="../{o["slug"]}/index.html">{e(name(o))} יד 2</a>' for o in MODELS if o["segment"] == m["segment"] and o is not m)}</div></section>
<section class="card"><h2>עוד באתר</h2>{more_links(m, Y[-1]["year"])}</section>"""
    return url, page(f"{n} יד 2: איזו שנה הכי כדאי לקנות? נתונים לכל שנתון",
                     f"איזו שנה של {n} יד 2 הכי כדאי? השוואת שנתונים: כמה ירדו מהכביש, ק\"מ, ידיים, ליסינג וריקולים. נתוני משרד התחבורה.", url, body, 1, jsonld)

def table_rows(rows, key, fv):
    return "".join(f'<tr><td>{i}</td><td>{mlink(m, q)}</td><td>{fv(q[key])}</td><td>{fv(BASE[q["year"]][key])}</td><td>{vs_avg(r)}</td></tr>'
                   for i, (m, q, r) in enumerate(rows, 1))

def ranking_page(rk):
    slug, title, intro, key, fv, flt, seg = rk
    rows = ranked(key, flt, seg); url = f"rankings/{slug}.html"; total = len(rows); rows = rows[:200]
    others = "".join(f'<a href="{r[0]}.html">{e(r[1])}</a>' for r in RANKINGS if r[0] != slug)
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › דירוגים</div><h1>{e(title)}</h1><p class="lede">{e(intro)} {total} שילובים של דגם ושנה, מנתוני משרד התחבורה{f". מוצגים {len(rows)} המובילים" if total > len(rows) else ""}.</p></div>
<section class="card"><div class="tablewrap"><table><thead><tr><th>#</th><th>דגם ושנה</th><th>ערך</th><th>ממוצע לשנתון</th><th>ביחס לממוצע</th></tr></thead><tbody>{table_rows(rows, key, fv)}</tbody></table></div>
<p class="note">ההשוואה לממוצע של כל הרכבים הפרטיים מאותה שנת ייצור, כדי שרכב ישן לא ייפגע רק בגלל הגיל.</p></section>
<section class="card"><h2>דירוגים נוספים</h2><div class="related">{others}</div></section>"""
    return url, page(f"{title} | {a.site_name}", f"{title}: דירוג לפי נתוני משרד התחבורה, ביחס לממוצע של כל שנת ייצור.", url, body, 1)

def year_page(y):
    url = f"years/{y}.html"; b = BASE[y]
    rows = sorted(((m, q) for m, q in ALL if q["year"] == y), key=lambda t: (t[1]["off_road_pct"] is None, t[1]["off_road_pct"] or 0))
    tr = "".join(f'<tr><td>{mlink(m, q, name(m))}</td><td>{fmt(q["cars"])}</td><td>{fpct(q["off_road_pct"])}</td><td>{fmt(q["km_median"])}</td><td>{q["owners_avg"] or "–"}</td><td>{"₪" + fmt(q["price_new"][0]) if q["price_new"] else "–"}</td></tr>' for m, q in rows)
    nav = "".join(f'<a href="{yy}.html"{" aria-current=\"page\"" if yy == y else ""}>{yy}</a>' for yy in YEARS)
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › שנת ייצור {y}</div><h1>רכבים משומשים משנת {y}: מה כדאי לקנות?</h1>
<p class="lede">{fmt(b['cars'])} רכבים פרטיים משנת {y} עדיין על הכביש. בממוצע {fpct(b['off_road_pct'])} מהשנתון כבר ירדו מהכביש, הקילומטראז' החציוני {fmt(b['km_median'])} ק"מ. כך נראים הדגמים הפופולריים מול הממוצע.</p></div>
<nav class="years" aria-label="שנות ייצור">{nav}</nav>
<section class="card"><h2>הדגמים הפופולריים משנת {y}</h2><p class="note">ממוין לפי אחוז שירדו מהכביש, מהנמוך לגבוה.</p><div class="tablewrap"><table><thead><tr><th>דגם</th><th>על הכביש</th><th>ירדו מהכביש</th><th>ק"מ חציוני</th><th>ידיים</th><th>מחיר חדש מ-</th></tr></thead><tbody>{tr}</tbody></table></div></section>
<section class="card"><h2>לפי סוג רכב משנת {y}</h2><div class="related">{"".join(f'<a href="../segments/{sg}-{y}.html">רכבים {SEG_HE[sg]} משנת {y}</a>' for sg in SEG_HE if (sg, y) in SEG_YEARS)}</div></section>
<section class="card"><h2>דירוגים</h2><div class="related">{"".join(f'<a href="../rankings/{r[0]}.html">{e(r[1])}</a>' for r in RANKINGS[:4])}</div></section>"""
    return url, page(f"רכבים משנת {y}: אמינות, ק\"מ וידיים לכל דגם | {a.site_name}", f"השוואה בין הרכבים הפופולריים משנת {y}: כמה ירדו מהכביש, קילומטראז' וידיים, מול ממוצע השנתון.", url, body, 1)

def brand_page(bs):
    br = BRANDS[bs]; url = f"brands/{bs}.html"
    secs = "".join(f'<section class="card"><h2><a href="../{m["slug"]}/index.html">{e(name(m))} יד 2</a></h2><div class="related">{"".join(mlink(m, q, str(q["year"])) for q in m["years"])}</div></section>' for m in br["models"])
    other = "".join(f'<a href="{s2}.html">{e(b2["he"])}</a>' for s2, b2 in BRANDS.items() if s2 != bs)
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › {e(br['he'])}</div><h1>{e(br['he'])} יד שנייה: נתונים לכל דגם ושנה</h1>
<p class="lede">אמינות, קילומטראז', ידיים וריקולים לדגמי {e(br['he'])} הנפוצים בישראל.</p></div>{secs}
<section class="card"><h2>יצרנים נוספים</h2><div class="related">{other}</div></section>"""
    return url, page(f"{br['he']} יד שנייה: אמינות וקילומטראז' לפי דגם | {a.site_name}", f"נתוני {br['he']} יד שנייה לפי דגם ושנה, מנתוני משרד התחבורה.", url, body, 1)

def segment_year_page(sg, y):
    url = f"segments/{sg}-{y}.html"; rows = SEG_YEARS[(sg, y)]; b = BASE[y]; sh = SEG_HE[sg]; age = TODAY.year - y
    tr = "".join(f'<tr><td>{mlink(m, q, name(m))}</td><td>{fmt(q["cars"])}</td><td>{fpct(q["off_road_pct"])}</td><td>{fmt(q["km_median"])}</td><td>{q["owners_avg"] or "–"}</td><td>{fpct(q["ex_lease_pct"])}</td><td>{"₪" + fmt(q["price_new"][0]) if q.get("price_new") else "–"}</td></tr>' for m, q in rows)
    def best(key, ok=lambda q: True):
        c = [(m, q) for m, q in rows if isinstance(q.get(key), (int, float)) and ok(q)]
        return min(c, key=lambda t: t[1][key]) if c else None
    facts = []
    top = rows[0]
    facts.append(f"הנפוץ ביותר: {mlink(*top, name(top[0]))} עם {fmt(top[1]['cars'])} רכבים על הכביש.")
    if age >= 5 and (s := best("off_road_pct")):
        facts.append(f"שרד הכי טוב: {mlink(*s, name(s[0]))}, רק {fpct(s[1]['off_road_pct'])} ירדו מהכביש (ממוצע השנתון {fpct(b['off_road_pct'])}).")
    if (k := best("km_median")):
        facts.append(f"הכי מעט קילומטראז': {mlink(*k, name(k[0]))}, חציון {fmt(k[1]['km_median'])} ק\"מ בטסט האחרון (ממוצע השנתון {fmt(b['km_median'])}).")
    if (l := best("ex_lease_pct")):
        facts.append(f"הכי מעט מליסינג והשכרה: {mlink(*l, name(l[0]))}, {fpct(l[1]['ex_lease_pct'])}.")
    pr = [(m, q) for m, q in rows if q.get("price_new")]
    if pr:
        c = min(pr, key=lambda t: t[1]["price_new"][0])
        facts.append(f"הזול ביותר כשהיה חדש: {mlink(*c, name(c[0]))}, ממחיר מחירון ₪{fmt(c[1]['price_new'][0])}.")
    opn = sum(q["open_recall_cars"] or 0 for _, q in rows)
    if opn: facts.append(f"{fmt(opn)} רכבים {sh} משנת {y} עדיין לא ביצעו ריקול פתוח. כדאי לבדוק לפי מספר רישוי לפני קנייה.")
    ynav = "".join(f'<a href="{sg}-{yy}.html"{" aria-current=\"page\"" if yy == y else ""}>{yy}</a>' for yy in sorted(yy for s2, yy in SEG_YEARS if s2 == sg))
    others = "".join(f'<a href="{s2}-{y}.html">רכבים {SEG_HE[s2]} משנת {y}</a>' for s2 in SEG_HE if s2 != sg and (s2, y) in SEG_YEARS)
    faq = [(f"איזה רכב {sh} משנת {y} הכי כדאי לקנות יד 2?",
            re.sub(r"<[^>]+>", "", " ".join(facts[:3])) + " ההחלטה תלויה גם במצב הרכב הספציפי, לכן כדאי לבדוק אותו במכון."),
           (f"כמה רכבים {sh} משנת {y} יש על הכביש?", f"בדגמים שבטבלה יש {fmt(sum(q['cars'] for _, q in rows))} רכבים פרטיים פעילים לפי מאגר הרישוי של משרד התחבורה, נכון ל-{TODAY_HE}.")]
    jsonld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q_, "acceptedAnswer": {"@type": "Answer", "text": a_}} for q_, a_ in faq]},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "דף הבית", "item": f"{SITE}/"},
                  {"@type": "ListItem", "position": 2, "name": f"רכבים {sh}", "item": f"{SITE}/segments/{sg}.html"},
                  {"@type": "ListItem", "position": 3, "name": str(y), "item": f"{SITE}/{url}"}]}]
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="{sg}.html">רכבים {sh}</a> › {y}</div><h1>רכבים {sh} משנת {y} יד 2: איזה הכי כדאי?</h1>
<p class="lede">השוואה בין {len(rows)} הדגמים ה{sh} הנפוצים משנת ייצור {y}, לפי נתוני משרד התחבורה: כמה עוד על הכביש, כמה ירדו ממנו, קילומטראז' בטסט, ידיים וליסינג.</p></div>
<nav class="years" aria-label="שנות ייצור">{ynav}</nav>
{bottom_line_box(" ".join(facts))}
<section class="card"><h2>כל הדגמים ה{sh} משנת {y}</h2><p class="note">ממוין לפי מספר הרכבים על הכביש. ממוצע כל הרכבים הפרטיים משנת {y}: {fpct(b['off_road_pct'])} ירדו מהכביש, {fmt(b['km_median'])} ק"מ חציוני.</p><div class="tablewrap"><table><thead><tr><th>דגם</th><th>על הכביש</th><th>ירדו מהכביש</th><th>ק"מ חציוני</th><th>ידיים</th><th>מליסינג/השכרה</th><th>מחיר חדש מ-</th></tr></thead><tbody>{tr}</tbody></table></div></section>
<section class="card"><h2>שאלות נפוצות</h2>{"".join(f"<h3>{e(q_)}</h3><p>{e(a_)}</p>" for q_, a_ in faq)}</section>
<section class="card"><h2>עוד משנת {y}</h2><div class="related"><a href="../years/{y}.html">כל הרכבים משנת {y}</a>{others}<a href="../rankings/survival-{sg}.html">דירוג שרידות: רכבים {sh}</a></div></section>"""
    return url, page(f"רכבים {sh} משנת {y} יד 2: השוואת אמינות, ק\"מ וידיים | {a.site_name}",
                     f"איזה רכב {sh} משנת {y} הכי כדאי? {len(rows)} דגמים מושווים לפי נתוני משרד התחבורה: ירידה מהכביש, קילומטראז', ידיים וליסינג.", url, body, 1, jsonld)

def segment_page(sg):
    url = f"segments/{sg}.html"; ms = [m for m in MODELS if m["segment"] == sg]
    secs = "".join(f'<section class="card"><h2><a href="../{m["slug"]}/index.html">{e(name(m))} יד 2</a></h2><div class="related">{"".join(mlink(m, q, str(q["year"])) for q in m["years"])}</div></section>' for m in ms)
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › רכבים {SEG_HE[sg]}</div><h1>רכבים {SEG_HE[sg]} יד שנייה: השוואה לפי נתונים</h1>
<p class="lede">הדגמים ה{SEG_HE[sg]} הנפוצים בישראל. <a href="../rankings/survival-{sg}.html">לדירוג השרידות של רכבים {SEG_HE[sg]}</a>.</p></div>
<section class="card"><h2>לפי שנת ייצור</h2><div class="related">{"".join(f'<a href="{sg}-{yy}.html">רכבים {SEG_HE[sg]} משנת {yy}</a>' for yy in sorted(yy for s2, yy in SEG_YEARS if s2 == sg))}</div></section>{secs}
<section class="card"><h2>קטגוריות נוספות</h2><div class="related">{"".join(f'<a href="{s2}.html">רכבים {SEG_HE[s2]}</a>' for s2 in SEGS if s2 != sg)}</div></section>"""
    return url, page(f"רכבים {SEG_HE[sg]} יד שנייה: השוואת אמינות וקילומטראז' | {a.site_name}", f"השוואה בין רכבים {SEG_HE[sg]} משומשים לפי נתוני משרד התחבורה.", url, body, 1)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
def thumb(im):
    """Small 480x270 home-page photo (make_thumbs.py), or the full photo if no thumbnail was made yet."""
    return f"img/thumb/{im['file']}" if os.path.exists(os.path.join(ROOT, "img", "thumb", im["file"])) else f"img/{im['file']}"
def car_card(href, im, alt, title, meta, eager=False):
    pic = (f'<img src="{e(thumb(im))}" alt="{e(alt)}" title="צילום: {e(im["credit"])}, {e(im["license"])}" width="480" height="270" loading="{"eager" if eager else "lazy"}" decoding="async">'
           if im else f'<i class="ph" aria-hidden="true">{e(title.split()[0])}</i>')
    return f'<a class="car" href="{href}">{pic}<b>{e(title)}</b><span>{meta}</span></a>'
def home_cars():
    """Photo grid under the search box: used models, new models, receivership (placeholder until a source is approved)."""
    used = sorted((m for m in MODELS if m["slug"] in IMAGES), key=lambda m: -sum(p["cars"] for p in m["years"]))
    uc = "".join(car_card(f'{m["slug"]}/index.html', IMAGES[m["slug"]], f"{name(m)} יד 2", name(m),
                          f'{m["years"][0]["year"]} עד {m["years"][-1]["year"]} · {fmt(sum(p["cars"] for p in m["years"]))} על הכביש', i < 4)
                 for i, m in enumerate(used))
    rest = len(MODELS) - len(used)
    html_ = f"""<nav class="cats" aria-label="קטגוריות"><a href="#used">יד 2</a>{'<a href="#new">רכב חדש</a>' if NEW else ""}<a href="#kones">כונס נכסים</a></nav>
<section class="cars-sec" id="used"><div class="sec-h"><h2>רכבים יד 2: נתונים לכל דגם</h2><a href="#all">כל {len(MODELS)} הדגמים</a></div>
<div class="cars">{uc}</div>{f'<p class="note"><a href="#all">ועוד {rest} דגמים ברשימה המלאה</a></p>' if rest > 0 else ""}</section>"""
    if NEW:
        top = sorted(NEW["models"], key=lambda o: -o["sales_12m"])[:24]
        nc = "".join(car_card(f'new/{o["slug"]}.html', NEW_IMAGES.get(o["slug"]), f'{name(o)} {o["year"]} חדשה', name(o),
                              f'חדש {o["year"]}' + (f' · מחירון מ-₪{fmt(o["main_from"] or o["price_from"])}' if (o["main_from"] or o["price_from"]) else ""))
                     for o in top)
        html_ += f"""<section class="cars-sec" id="new"><div class="sec-h"><h2>רכב חדש: מחירון ומכירות</h2><a href="new/index.html">כל {len(NEW["models"])} הדגמים</a></div>
<div class="cars">{nc}</div><p class="note"><a href="new/best-sellers.html">הרכבים החדשים הנמכרים ביותר</a></p></section>"""
    html_ += """<section class="cars-sec" id="kones"><div class="sec-h"><h2>רכבים מכונס נכסים</h2></div>
<div class="soon"><b>בקרוב</b><span>רכבים שנמכרים בהליכי כינוס ומכרזים, עם נתוני הדגם והשנה מכל רכב.</span></div></section>
<p class="note">צילומי הדגמים מ-Wikimedia Commons ברישיונות Creative Commons, להמחשה בלבד. קרדיט מלא בעמוד של כל דגם.</p>"""
    return html_

def home_page():
    cards = "".join(f'<a href="{m["slug"]}/index.html"><b>{e(name(m))}</b><span>{m["years"][0]["year"]} עד {m["years"][-1]["year"]} · {fmt(sum(p["cars"] for p in m["years"]))} על הכביש</span></a>' for m in MODELS)
    body = f"""<div class="hero"><h1>כדאי לקנות? נתונים אמיתיים על רכבים משומשים</h1><p class="lede">לכל דגם ושנה: כמה ירדו מהכביש, קילומטראז' בטסט, כמה ידיים, ריקולים ומחיר כשהיה חדש. הכל מנתוני משרד התחבורה.</p>{search_box("", "search big", "איזה רכב מעניין אותך? למשל קורולה 2018")}<p class="hint">דוגמאות: <a href="mazda-3/index.html">מאזדה 3 יד 2</a> · <a href="toyota-corolla/2018.html">טויוטה קורולה 2018</a> · <a href="kia-picanto/index.html">קיה פיקנטו יד 2</a></p></div>
{home_cars()}
<section class="card"><h2>מדריכים</h2><div class="related"><a href="compare/index.html">השוואות בין דגמים</a><a href="guides/buying-checklist.html">מה לבדוק לפני קניית רכב יד 2</a><a href="guides/ex-lease.html">רכב שהגיע מליסינג: כדאי לקנות?</a><a href="guides/recalls.html">ריקול לרכב: איך בודקים</a>{"".join(f'<a href="articles/{x["slug"]}.html">{e(x["h1"])}</a>' for x in ARTICLES)}{'<a href="articles/index.html">כל המאמרים</a>' if ARTICLES else ""}</div></section>
{'<section class="card"><h2>רכב חדש</h2><div class="related"><a href="new/index.html">מחירון רכב חדש</a><a href="new/best-sellers.html">הרכבים הנמכרים ביותר</a></div></section>' if NEW else ""}
<section class="card"><h2>דירוגים</h2><div class="related">{"".join(f'<a href="rankings/{r[0]}.html">{e(r[1])}</a>' for r in RANKINGS)}</div></section>
<section class="card"><h2>לפי יצרן</h2><div class="related">{"".join(f'<a href="brands/{bs}.html">{e(b["he"])}</a>' for bs, b in BRANDS.items())}</div></section>
<section class="card"><h2>לפי שנת ייצור</h2><div class="related">{"".join(f'<a href="years/{y}.html">{y}</a>' for y in YEARS)}</div></section>
<section class="card"><h2>לפי סוג רכב</h2><div class="related">{"".join(f'<a href="segments/{sg}.html">רכבים {SEG_HE[sg]}</a>' for sg in SEGS)}</div></section>
<h2 id="all">כל הדגמים</h2><div class="grid">{cards}</div>"""
    return "index.html", page(f"{a.site_name}: כדאי לקנות? נתונים על רכבים משומשים", "נתוני אמינות, קילומטראז', ידיים וריקולים לכל דגם ושנה, ממאגרי משרד התחבורה.", "index.html", body, 0)

# ---------- trust pages + guides ----------
def info_page(url, title, desc, h1, lede, sections, crumb):
    secs = "".join(f'<section class="card"><h2>{h}</h2>{b}</section>' for h, b in sections)
    body = f'<div><div class="crumbs"><a href="../index.html">דף הבית</a> › {crumb}</div><h1>{e(h1)}</h1><p class="lede">{lede}</p></div>{secs}'
    return url, page(f"{title} | {a.site_name}", desc, url, body, 1)

HUB = lambda m: f'<a href="../{m["slug"]}/index.html">{e(name(m))} יד 2</a>'
BY_SLUG = {m["slug"]: m for m in MODELS}
TOP_HUBS = " · ".join(HUB(BY_SLUG[s]) for s in ["mazda-3", "toyota-corolla", "toyota-yaris", "kia-picanto", "hyundai-tucson", "toyota-rav4"] if s in BY_SLUG)
DATASETS = """<ul><li><b>מאגר כלי הרכב הפרטיים והמסחריים</b>: דגם, שנת ייצור, רמת גימור, סוג דלק ומועד עלייה לכביש.</li>
<li><b>כמויות רכב פעילים ולא פעילים</b>: ממנו מחושב כמה רכבים מכל דגם ושנה כבר ירדו מהכביש.</li>
<li><b>היסטוריית רכב</b>: קילומטראז' בטסט האחרון ומקוריות הרכב (פרטי, ליסינג, השכרה).</li>
<li><b>בעלויות רכב</b>: מספר הבעלים לאורך חיי הרכב. העברות דרך סוחר לא נספרות כיד.</li>
<li><b>ריקולים וריקולים פתוחים</b>: קריאות שירות של היבואנים, וכמה רכבים עוד לא תוקנו.</li>
<li><b>קטלוג דגמים ומחירוני יבואנים</b>: מפרט טכני ומחיר הרכב כשהיה חדש.</li></ul>"""

def about_pages():
    n_models, n_years = len(MODELS), len(ALL)
    about = info_page("info/about.html", "אודות", f"{a.site_name}: נתונים פתוחים של משרד התחבורה על רכבים משומשים, לכל דגם ושנה.", f"אודות {a.site_name}",
        f"{a.site_name} עוזר להחליט אם רכב יד 2 שווה קנייה, על בסיס נתונים ולא על בסיס דעות. האתר מכסה {n_models} דגמים פופולריים ו-{n_years} שנתונים.", [
        ("מה יש כאן", f"<p>לכל דגם ושנה: כמה רכבים עוד על הכביש וכמה כבר ירדו ממנו, קילומטראז' חציוני בטסט, מספר ידיים ממוצע, כמה הגיעו מליסינג או מהשכרה, ריקולים ומחיר הרכב כשהיה חדש. כל נתון מושווה לממוצע של כל הרכבים מאותה שנת ייצור.</p><p>דגמים מבוקשים: {TOP_HUBS}</p>"),
        ("מאיפה הנתונים", f"<p>כל המספרים מגיעים מהמאגרים הפתוחים של משרד התחבורה באתר <a href=\"https://data.gov.il\" rel=\"nofollow\">data.gov.il</a>. האתר לא מציג מספרי רישוי או פרטים מזהים של בעלי רכב, רק סיכומים סטטיסטיים. <a href=\"methodology.html\">כך אנחנו מחשבים את הנתונים</a>.</p>"),
        ("מה האתר לא מחליף", "<p>הנתונים מתארים את כל הרכבים מדגם ושנה מסוימים, לא רכב ספציפי. לפני קנייה תמיד כדאי לבדוק את הרכב עצמו במכון בדיקה מורשה ולבדוק את ההיסטוריה שלו לפי מספר הרישוי.</p>"),
        ("איך האתר מתממן", "<p>בעמודים יש טפסים למי שרוצה הצעות לביטוח רכב או למימון. מי שמשאיר פרטים מקבל פנייה מגורם מקצועי בתחום. הטפסים לא משפיעים על הנתונים או על הדירוגים. <a href=\"privacy.html\">מדיניות הפרטיות</a>.</p>"),
    ], "אודות")
    method = info_page("info/methodology.html", "איך מחשבים את הנתונים", "השיטה מאחורי הנתונים: שרידות, קילומטראז', ידיים, ליסינג וריקולים לכל דגם ושנה.", "איך אנחנו מחשבים את הנתונים",
        "כל מספר באתר מחושב מהמאגרים הפתוחים של משרד התחבורה. כאן מוסבר מה כל מדד אומר, ואיפה המגבלות שלו.", [
        ("המאגרים", DATASETS),
        ("השוואה לאותה שנת ייצור", "<p>רכב בן 10 תמיד ייראה גרוע יותר מרכב בן 3. לכן כל מדד מושווה לממוצע של כל הרכבים הפרטיים שיוצרו באותה שנה. כך אפשר לראות אם דגם מסוים שורד טוב יותר מבני גילו, ולא רק אם הוא חדש יותר.</p>"),
        ("ירדו מהכביש", "<p>אחוז הרכבים מאותו דגם ושנה שכבר לא פעילים, כלומר בוטלו סופית. זה מדד גס לאמינות ולשרידות: הוא כולל גם רכבים שנגרטו אחרי תאונה. בדירוג השרידות נכללים רק רכבים בני 5 ומעלה, כי לפני כן ההבדלים קטנים מדי.</p>"),
        ("קילומטראז', ידיים וליסינג", "<p>הקילומטראז' הוא החציון של קריאת מד המרחק בטסט האחרון. מספר הידיים לא כולל העברות דרך סוחר. מקוריות ליסינג או השכרה נלקחת מהיסטוריית הרכב.</p><p><b>מגבלה:</b> במאגרים האלה יש נתונים רק לרכבים משנת 2017 ואילך. לשנים מוקדמות יותר הנתונים האלה לא מוצגים.</p>"),
        ("ריקולים", "<p>ריקולים מותאמים לדגם לפי היצרן, שם הדגם וטווח תאריכי הייצור. \"ריקול פתוח\" הוא רכב שהיבואן קרא לו לתיקון והתיקון עוד לא בוצע. אחוז קטן מחצי אחוז לא מוצג כחיסרון.</p>"),
        ("עדכון", f"<p>הנתונים עודכנו לאחרונה ב-{TODAY_HE}.</p>"),
    ], '<a href="about.html">אודות</a> › מתודולוגיה')
    privacy = info_page("info/privacy.html", "מדיניות פרטיות", f"מדיניות הפרטיות של {a.site_name}: אילו פרטים נאספים, למה, ועם מי הם משותפים.", "מדיניות פרטיות",
        f"העמוד מסביר אילו פרטים {a.site_name} אוסף, למה, ועם מי הם משותפים.", [
        ("נתוני הרכבים", "<p>הנתונים באתר הם סיכומים סטטיסטיים של מאגרים ציבוריים. האתר לא מציג מספרי רישוי ולא פרטים מזהים של בעלי רכב.</p>"),
        ("פרטים שמשאירים בטפסים", "<p>בטופס ביטוח או מימון נאספים מספר טלפון, הרכב שבעמוד ופרטים שבחרת בטופס (למשל גיל הנהג הצעיר, סוג הביטוח או סכום המימון). הפרטים משמשים רק כדי שסוכן ביטוח או גורם מימון יחזרו אליך עם הצעה, ועשויים להיות מועברים אליהם לשם כך בלבד. השארת פרטים היא הסכמה לפנייה כזו.</p><p>מי שמשאיר פרטים בטופס קניית רכב באתר (למשל אחרי שהגיע ממודעה בפייסבוק או באינסטגרם) כדי לקבל הצעות לקניית רכב, מוסר שם, טלפון, אזור מגורים ופרטי הרכב שהוא מחפש (דגם, תקציב, מועד קנייה, רכב לטרייד-אין). הפרטים מועברים לסוכנות רכב או לסוחר רכב אחד או יותר, כדי שיחזרו עם הצעות מתאימות, ולשם כך בלבד. ההעברה נעשית רק אחרי אישור מפורש בטופס.</p>"),
        ("עוגיות ומדידה", "<p>האתר משתמש ב-Google Tag Manager וב-Google Analytics כדי להבין כמה אנשים מבקרים ובאילו עמודים. בעמוד קניית הרכב פועל גם הפיקסל של Meta, כדי למדוד אילו מודעות מביאות פניות. הכלים האלה משתמשים בעוגיות ואוספים מידע טכני (סוג מכשיר, עמודים שנצפו). אפשר לחסום עוגיות בהגדרות הדפדפן.</p>"),
        ("מחיקת פרטים", ("<p>אפשר לבקש לעיין בפרטים שמסרת או למחוק אותם" + (f' בפנייה ל-<a href="mailto:{a.contact_email}">{a.contact_email}</a>.' if a.contact_email else '.') + "</p>")),
        ("עדכון", f"<p>עודכן לאחרונה ב-{TODAY_HE}.</p>"),
    ], "מדיניות פרטיות")
    return [about, method, privacy]

def guide_pages():
    out = []
    lease_rows = "".join(f'<tr><td><a href="../years/{y}.html">{y}</a></td><td>{fpct(BASE[y]["ex_lease_pct"])}</td></tr>' if y in YEARS else f'<tr><td>{y}</td><td>{fpct(BASE[y]["ex_lease_pct"])}</td></tr>'
                         for y in sorted(BASE) if BASE[y].get("ex_lease_pct") is not None and y >= 2017)
    ls = sorted(((m, q) for m, q in ALL if q.get("ex_lease_pct") is not None and q["year"] in (2019, 2020, 2021) and q["cars"] >= 1000), key=lambda t: t[1]["ex_lease_pct"])
    def uniq(rows):
        seen = set(); return [t for t in rows if not (t[0]["slug"] in seen or seen.add(t[0]["slug"]))]
    li = lambda rows: "".join(f'<li>{mlink(m, q)}: {fpct(q["ex_lease_pct"])} הגיעו מליסינג או השכרה</li>' for m, q in rows)
    out.append(info_page("guides/ex-lease.html", "רכב שהגיע מליסינג: כדאי לקנות?", "כמה מהרכבים המשומשים בישראל הגיעו מליסינג או השכרה, אילו דגמים הכי והכי פחות, ומה לבדוק.", "רכב שהגיע מליסינג או השכרה: כדאי לקנות?",
        "חלק גדול מהרכבים המשומשים בישראל התחילו את חייהם בליסינג או בחברת השכרה. הנה מה שהנתונים אומרים, ומה כדאי לבדוק.", [
        ("כמה רכבים הגיעו מליסינג, לפי שנת ייצור", f'<div class="tablewrap"><table><thead><tr><th>שנת ייצור</th><th>הגיעו מליסינג או השכרה</th></tr></thead><tbody>{lease_rows}</tbody></table></div><p class="note">אחוז מכל הרכבים הפרטיים מאותה שנה, לפי מקוריות הרכב בהיסטוריית הרכב של משרד התחבורה.</p>'),
        ("היתרונות והחסרונות", "<ul><li><b>יתרון:</b> רכבי ליסינג עוברים בדרך כלל טיפולים במועד אצל היבואן, ויש להם היסטוריית טיפולים מסודרת.</li><li><b>חיסרון:</b> הרבה נהגים שונים, ובדרך כלל קילומטראז' גבוה יותר בגיל צעיר. ברכבי השכרה הבלאי לפעמים גבוה עוד יותר.</li><li><b>מחיר:</b> רכב שמקורו בליסינג נמכר לרוב במחיר נמוך יותר מרכב פרטי דומה, וזה יכול להיות יתרון אם הרכב במצב טוב.</li></ul>"),
        ("דגמים שהכי פחות הגיעו מליסינג (2019-2021)", f'<ul>{li(uniq(ls)[:8])}</ul><p><a href="../rankings/least-leasing.html">הדירוג המלא</a></p>'),
        ("דגמים שהכי הרבה הגיעו מליסינג (2019-2021)", f'<ul>{li(uniq(ls[::-1])[:8])}</ul>'),
        ("מה לבדוק", '<ol><li>לבדוק את מקוריות הרכב לפי מספר הרישוי, במאגר של משרד התחבורה או באתר gov.il.</li><li>לבקש את היסטוריית הטיפולים מהיבואן.</li><li>להשוות את הקילומטראז\' לחציון של הדגם והשנה בעמוד הדגם שלנו.</li><li>בדיקה במכון בדיקה מורשה לפני תשלום.</li></ol><p><a href="buying-checklist.html">הרשימה המלאה: מה לבדוק לפני קניית רכב יד 2</a></p>'),
    ], '<a href="buying-checklist.html">מדריכים</a> › ליסינג'))
    rc = sorted(((m, q) for m, q in ALL if (q.get("open_recall_pct") or 0) >= 0.5 and q["cars"] >= 500), key=lambda t: -t[1]["open_recall_pct"])
    rli = "".join(f'<li>{mlink(m, q)}: ל-{fpct(q["open_recall_pct"])} מהרכבים יש ריקול שלא תוקן</li>' for m, q in rc[:12])
    out.append(info_page("guides/recalls.html", "ריקול לרכב: איך בודקים ומה עושים", "מה זה ריקול, איך בודקים אם לרכב יש ריקול פתוח, ואילו דגמים עם הכי הרבה ריקולים פתוחים.", "ריקול לרכב: איך בודקים ומה עושים",
        "ריקול (קריאת שירות) הוא תיקון שהיבואן מחויב לבצע בחינם, בגלל תקלה שנמצאה בסדרת ייצור. ברכב יד 2 חשוב לבדוק שהתיקון בוצע.", [
        ("איך בודקים ריקול לפי מספר רכב", "<ol><li>נכנסים לשירות בדיקת הריקולים של משרד התחבורה באתר gov.il ומקלידים את מספר הרישוי.</li><li>אם יש ריקול פתוח, פונים ליבואן הרכב לתיאום תיקון. התיקון בחינם.</li><li>כשקונים רכב יד 2, אפשר לבקש מהמוכר לבצע את התיקון לפני ההעברה.</li></ol>"),
        ("דגמים ושנים עם הכי הרבה ריקולים פתוחים", f'<ul>{rli}</ul><p class="note">אחוז הרכבים מאותו דגם ושנה שיש להם ריקול שעוד לא תוקן, לפי מאגר הריקולים הפתוחים של משרד התחבורה.</p>'),
        ("האם ריקול הוא סיבה לא לקנות?", "<p>בדרך כלל לא. ריקול שתוקן אומר שהבעיה טופלה. מה שכדאי לבדוק הוא שהתיקון באמת בוצע, ושאין ריקול פתוח שנוגע לבטיחות (בלמים, כריות אוויר, מערכת דלק).</p>"),
    ], '<a href="buying-checklist.html">מדריכים</a> › ריקולים'))
    surv = [r for r in RANKINGS if r[0] == "survival"]
    out.append(info_page("guides/buying-checklist.html", "מה לבדוק לפני קניית רכב יד 2", "רשימת בדיקות לפני קניית רכב משומש: היסטוריה, ליסינג, ריקולים, קילומטראז', מכון בדיקה ונתונים על הדגם.", "מה לבדוק לפני קניית רכב יד 2: הרשימה המלאה",
        "שמונה בדיקות שכדאי לעשות לפני שמשלמים על רכב משומש, ואיך הנתונים באתר עוזרים בכל אחת.", [
        ("הרשימה", '<ol>'
         '<li><b>לבדוק את הדגם והשנה.</b> בעמוד הדגם רואים כמה רכבים כאלה כבר ירדו מהכביש ביחס לבני גילם. למשל: ' + TOP_HUBS + '.</li>'
         '<li><b>לבדוק את מקוריות הרכב.</b> פרטי, ליסינג או השכרה. <a href="ex-lease.html">מה המשמעות של רכב שהגיע מליסינג</a>.</li>'
         '<li><b>לספור ידיים.</b> להשוות למספר הידיים הממוצע לדגם ולשנה.</li>'
         '<li><b>להשוות קילומטראז\'.</b> מול הקילומטראז\' החציוני בטסט לאותו דגם ושנה. קילומטראז\' נמוך מדי יכול להעיד על מד שהוחזר לאחור.</li>'
         '<li><b>לבדוק ריקולים פתוחים</b> לפי מספר הרישוי. <a href="recalls.html">איך בודקים ריקול</a>.</li>'
         '<li><b>לבדוק שעבודים</b> ברשם המשכונות, כדי לוודא שאין חוב רשום על הרכב.</li>'
         '<li><b>נסיעת מבחן ובדיקה במכון מורשה</b> לפני תשלום, גם אם הרכב נראה מצוין.</li>'
         '<li><b>לבדוק עלות ביטוח מראש.</b> הפרש של כמה אלפי שקלים בשנה יכול לשנות את ההחלטה.</li></ol>'),
        ("דירוגים שעוזרים לבחור", '<div class="related">' + "".join(f'<a href="../rankings/{r[0]}.html">{e(r[1])}</a>' for r in RANKINGS[:4]) + '</div>'),
        ("מדריכים נוספים", '<div class="related"><a href="ex-lease.html">רכב שהגיע מליסינג: כדאי לקנות?</a><a href="recalls.html">ריקול לרכב: איך בודקים ומה עושים</a><a href="../info/methodology.html">איך אנחנו מחשבים את הנתונים</a></div>'),
    ], "מדריכים"))
    return out

# ---------- long-tail: recall pages per model, model-vs-model comparisons ----------
def model_total(m): return sum(q["cars"] for q in m["years"])
def model_recalls(m):
    """Distinct recalls of a model, with the model years each one touches and open cars."""
    rs = {}
    for q in m["years"]:
        for r in q["recalls"]:
            x = rs.setdefault(r["id"], dict(r, years=[], open_cars=0))
            x["years"].append(q["year"]); x["open_cars"] += r.get("open_cars") or 0
    return sorted(rs.values(), key=lambda r: (-(r["year"] or 0), r["id"]))
def has_recall_page(m): return len(model_recalls(m)) > 0
def base_price(m):
    ps = [q["price_new"][0] for q in m["years"] if q.get("price_new")]
    return sorted(ps)[len(ps) // 2] if ps else None
def rivals(m, k=3):
    same = [o for o in MODELS if o is not m and o["segment"] == m["segment"]]
    bp = base_price(m)
    if bp:      # compare cars in the same segment and price band
        import math
        return sorted(same, key=lambda o: abs(math.log((base_price(o) or bp * 3) / bp)))[:k]
    return sorted(same, key=lambda o: -model_total(o))[:k]
def cmp_slug(x, y): s = sorted([x["slug"], y["slug"]]); return f"{s[0]}-vs-{s[1]}"
PAIRS = {}
if PREV and os.path.isdir(os.path.join(PREV, "compare")):     # comparison pages already live stay live
    for fn in sorted(os.listdir(os.path.join(PREV, "compare"))):
        mm = re.match(r"(.+)-vs-(.+)\.html$", fn)
        if mm and mm.group(1) in BY_SLUG_ALL and mm.group(2) in BY_SLUG_ALL:
            _x, _y = BY_SLUG_ALL[mm.group(1)], BY_SLUG_ALL[mm.group(2)]
            PAIRS.setdefault(cmp_slug(_x, _y), tuple(sorted([_x, _y], key=lambda t: t["slug"])))
for _m in MODELS:
    for _o in rivals(_m):
        PAIRS.setdefault(cmp_slug(_m, _o), tuple(sorted([_m, _o], key=lambda t: t["slug"])))
PAIRS = dict(sorted(PAIRS.items()))          # stable order, whether a pair came from the live site or from rivals()
def model_pairs(m): return [(k, p) for k, p in PAIRS.items() if m in p]
def yrs(ys):
    ys = sorted(set(ys)); out = []; i = 0
    while i < len(ys):
        j = i
        while j + 1 < len(ys) and ys[j + 1] == ys[j] + 1: j += 1
        out.append(str(ys[i]) if i == j else f"{ys[i]} עד {ys[j]}"); i = j + 1
    return ", ".join(out)

def recall_page(m):
    n = name(m); url = f"{m['slug']}/recalls.html"; R = model_recalls(m); Y = m["years"]; k = m["slug"] + "rc"
    open_total = sum(q["open_recall_cars"] or 0 for q in Y)
    types = Counter(r["type"] or "אחר" for r in R); top_type = next((t for t, _ in types.most_common() if t != "אחר"), None)
    worst = max(Y, key=lambda q: q.get("open_recall_pct") or 0)
    hit = Counter(y for r in R for y in r["years"]); most = max(hit, key=hit.get)
    if len(R) == 1:
        r = R[0]; parts = [f"ל{n} פורסם ריקול אחד, בתחום {r['type'] or 'אחר'}, והוא נוגע לשנתונים {yrs(r['years'])}."]
    else:
        parts = [pick(k + "a", [f"נמצאו {len(R)} קריאות שירות (ריקולים) שנוגעות ל{n}, בשנתונים {yrs(hit)}",
                                f"ל{n} פורסמו {len(R)} ריקולים שונים, והם נוגעים לשנתונים {yrs(hit)}"]) + "."]
        if top_type and types[top_type] > 1: parts.append(f"התחום שחוזר הכי הרבה הוא {top_type} ({types[top_type]} ריקולים).")
        if hit[most] > 1: parts.append(f"השנתון עם הכי הרבה ריקולים הוא {mlink(m, {'year': most})} ({hit[most]}).")
    if open_total:
        parts.append(f"נכון לעדכון האחרון, {fmt(open_total)} רכבי {n} עדיין לא עברו תיקון שנדרש, הכי הרבה בשנתון {worst['year']} ({fpct(worst['open_recall_pct'])} מהרכבים)."
                     if (worst.get("open_recall_pct") or 0) > 0 else f"נכון לעדכון האחרון, {fmt(open_total)} רכבי {n} עדיין לא עברו תיקון שנדרש.")
    else:
        parts.append(f"לפי מאגר הריקולים הפתוחים, כמעט כל רכבי {n} כבר עברו את התיקונים.")
    rows = "".join(f'<li><b>{e(r["type"] or "אחר")}</b> <span class="meta">ריקול משנת {r["year"] or "–"} · שנתונים {yrs(r["years"])}{f" · {fmt(r['open_cars'])} רכבים עוד לא תוקנו" if r["open_cars"] else ""}</span><p>{e(r["desc"] or "אין תיאור במאגר")}</p>{f"<p class='fix'>התיקון: {e(r['fix'])}</p>" if r["fix"] else ""}</li>' for r in R)
    yrows = "".join(f'<tr><td><a href="{q["year"]}.html">{q["year"]}</a></td><td>{len(q["recalls"])}</td><td>{fmt(q["open_recall_cars"] or 0)}</td><td>{fpct(q["open_recall_pct"]) if q.get("open_recall_pct") is not None else "–"}</td></tr>' for q in Y)
    # buying checklist from this model's own data
    old = [q for q in Y if TODAY.year - q["year"] >= 5 and ratio(q["off_road_pct"], BASE[q["year"]]["off_road_pct"])]
    tips = []
    if old:
        w = max(old, key=lambda q: ratio(q["off_road_pct"], BASE[q["year"]]["off_road_pct"]))
        if ratio(w["off_road_pct"], BASE[w["year"]]["off_road_pct"]) > 1.1:
            tips.append(f"<li>ב{mlink(m, w)} ירדו מהכביש {fpct(w['off_road_pct'])}, יותר מהממוצע לשנתון ({fpct(BASE[w['year']]['off_road_pct'])}). ברכב מהשנה הזו כדאי בדיקת מכון יסודית במיוחד.</li>")
    rec_years = [q["year"] for q in Y if (q.get("open_recall_pct") or 0) >= 0.5]
    if rec_years: tips.append(f"<li>בשנתונים {yrs(rec_years)} יש יותר ריקולים פתוחים מהרגיל. לבדוק לפי מספר הרישוי שהתיקון בוצע.</li>")
    if top_type: tips.append(f"<li>רוב הריקולים של {e(n)} נוגעים ל{e(top_type)}. כדאי לבקש מהמוסך המבצע בדיקה ממוקדת בתחום הזה.</li>")
    kmq = [q for q in Y if q.get("km_median")]
    if kmq:
        q = kmq[len(kmq) // 2]; tips.append(f"<li>{mlink(m, q)} מגיעה לטסט עם {fmt(q['km_median'])} ק\"מ בחציון. קילומטראז' נמוך בהרבה מזה שווה בירור.</li>")
    lease = [q for q in Y if q.get("ex_lease_pct") is not None]
    if lease:
        av = sum(q["ex_lease_pct"] for q in lease) / len(lease)
        tips.append(f"<li>בממוצע {fpct(av)} מרכבי {e(n)} הגיעו מליסינג או השכרה. כדאי לבדוק את מקוריות הרכב הספציפי.</li>")
    tips.append('<li>לבדוק שעבודים ולעשות בדיקת מכון לפני תשלום. <a href="../guides/buying-checklist.html">הרשימה המלאה</a>.</li>')
    faq = [(f"כמה ריקולים יש ל{n}?", f"במאגר משרד התחבורה יש {len(R)} ריקולים שנוגעים ל{n}, בשנתונים {yrs(hit)}."),
           (f"איך בודקים אם ל{n} יש ריקול פתוח?", "מקלידים את מספר הרישוי בשירות בדיקת הריקולים של משרד התחבורה באתר gov.il. אם יש ריקול פתוח, פונים ליבואן לתיאום תיקון, שהוא בחינם."),
           (f"האם ריקול הוא סיבה לא לקנות {n}?", "בדרך כלל לא. ריקול שתוקן אומר שהבעיה טופלה. חשוב לוודא שהתיקון בוצע ברכב הספציפי.")]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(x)}</p></details>" for q, x in faq)
    jsonld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in faq]}]
    cmp = "".join(f'<a href="../compare/{ks}.html">{e(name(p[0]))} מול {e(name(p[1]))}</a>' for ks, p in model_pairs(m))
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="index.html">{e(n)}</a> › ריקולים</div>
<h1>ריקולים {e(n)}: כל קריאות השירות לפי שנתון</h1>
{bottom_line_box(" ".join(parts))}
<p class="lede">כל הריקולים (קריאות לתיקון) שהיבואן פרסם ל{e(n)}, מתוך מאגרי משרד התחבורה, וכמה רכבים עוד לא תוקנו.</p></div>
<section class="card"><h2>ריקולים לפי שנתון</h2><div class="tablewrap"><table><thead><tr><th>שנתון</th><th>ריקולים</th><th>רכבים שלא תוקנו</th><th>אחוז מהשנתון</th></tr></thead><tbody>{yrows}</tbody></table></div></section>
<section class="card"><h2>רשימת הריקולים</h2><ul class="recalls">{rows}</ul>
<p class="note">ריקולים מותאמים לדגם לפי היצרן, שם הדגם וטווח תאריכי הייצור, ולכן ייתכן שריקול מסוים לא נוגע לכל הרכבים בשנתון. הבדיקה הקובעת היא לפי מספר רישוי.</p></section>
{lead_box("insurance", n, "יד 2")}
<section class="card"><h2>מה לבדוק כשקונים {e(n)} יד 2</h2><ul>{"".join(tips)}</ul></section>
<section class="card"><h2>איך בודקים ריקול לפי מספר רכב</h2><p>מקלידים את מספר הרישוי בשירות בדיקת הריקולים של משרד התחבורה באתר gov.il. אם מופיעה קריאה לתיקון שלא בוצעה, פונים למוסך מורשה של היבואן. התיקון בחינם, גם ברכב יד 2. <a href="../guides/recalls.html">המדריך המלא לריקולים</a>.</p></section>
<section class="card"><h2>שאלות נפוצות</h2>{faq_html}</section>
{f'<section class="card"><h2>השוואות</h2><div class="related">{cmp}</div></section>' if cmp else ""}
<section class="card"><h2>עוד על {e(n)}</h2><div class="related"><a href="index.html">{e(n)} יד 2: איזו שנה הכי כדאי</a>{"".join(f'<a href="{q["year"]}.html">{e(n)} {q["year"]}</a>' for q in Y)}</div></section>"""
    return url, page(f"ריקולים {n}: כל קריאות השירות ({len(R)}) לפי שנתון",
                     f"כל הריקולים של {n} מנתוני משרד התחבורה: {len(R)} קריאות לתיקון, באילו שנתונים, מה התקלה וכמה רכבים עוד לא תוקנו.", url, body, 1, jsonld)

def compare_page(ks, pair):
    A, B = pair; na, nb = name(A), name(B); url = f"compare/{ks}.html"; k = ks
    ya = {q["year"]: q for q in A["years"]}; yb = {q["year"]: q for q in B["years"]}; common = sorted(set(ya) & set(yb))
    metrics = [("off_road_pct", "ירדו מהכביש", fpct, lambda y: TODAY.year - y >= 5), ("km_median", 'ק"מ חציוני', fmt, lambda y: True),
               ("owners_avg", "ידיים", lambda v: f"{v:.1f}" if v else "–", lambda y: True), ("ex_lease_pct", "מליסינג", fpct, lambda y: True)]
    wins = {A["slug"]: Counter(), B["slug"]: Counter()}
    NICE = {"off_road_pct": "שרידות על הכביש", "km_median": "קילומטראז' נמוך יותר", "owners_avg": "פחות ידיים", "ex_lease_pct": "פחות רכבים מליסינג"}
    for y in common:
        for key, _, _, ok in metrics:
            va, vb = ya[y].get(key), yb[y].get(key)
            if ok(y) and isinstance(va, (int, float)) and isinstance(vb, (int, float)) and va and vb and abs(va / vb - 1) > 0.05:
                wins[(A if va < vb else B)["slug"]][key] += 1
    wa, wb = sum(wins[A["slug"]].values()), sum(wins[B["slug"]].values())
    lbl = {k_: l for k_, l, _, _ in metrics}
    def strong(s):
        o = B["slug"] if s == A["slug"] else A["slug"]
        L = [NICE[x] for x in NICE if wins[s][x] > wins[o][x]]
        return " ו".join([", ".join(L[:-1]), L[-1]]) if len(L) > 1 else (L[0] if L else "")
    ta, tb = model_total(A), model_total(B)
    parts = [pick(k + "a", [f"{na} ו{nb} מתחרים באותה קטגוריה של רכבים {SEG_HE[A['segment']]}, ויש להם {len(common)} שנתונים משותפים לבדיקה ({yrs(common)})",
                            f"השוואה בין {na} ל{nb} על פני {len(common)} שנתונים משותפים ({yrs(common)}), מנתוני משרד התחבורה"]) + "."]
    parts.append(f"על הכביש יש {fmt(ta)} רכבי {na} ו-{fmt(tb)} רכבי {nb}.")
    if wa + wb == 0:
        parts.append("ההבדלים בין שני הדגמים קטנים, ולכן מצב הרכב הספציפי חשוב יותר מהבחירה בדגם.")
    elif abs(wa - wb) <= max(1, (wa + wb) // 6):
        parts.append(pick(k + "t", [(f"התוצאה כמעט שוויונית: ל{na} יתרון ב{strong(A['slug'])}, ול{nb} ב{strong(B['slug'])}" if strong(A['slug']) and strong(B['slug']) else "התוצאה כמעט שוויונית, בלי מנצח ברור"),
                                     f"אין מנצח ברור: לכל דגם יש יתרון במדדים אחרים"]) + ".")
    else:
        W, L, ww, wl = (A, B, wa, wb) if wa > wb else (B, A, wb, wa)
        parts.append(pick(k + "w", [f"{name(W)} יוצא טוב יותר ב-{ww} מתוך {ww + wl} השוואות שנה מול שנה, בעיקר ב{strong(W['slug']) or 'כמה מדדים'}",
                                     f"ברוב ההשוואות לפי שנה ({ww} מול {wl}) {name(W)} מוביל, בעיקר ב{strong(W['slug']) or 'כמה מדדים'}"]) + ".")
    ra, rb = len(model_recalls(A)), len(model_recalls(B))
    if ra != rb: parts.append(f"בריקולים: {ra} ל{na} לעומת {rb} ל{nb}.")
    def cell(q, key, fv):
        return fv(q[key]) if q and isinstance(q.get(key), (int, float)) else "–"
    sh = lambda M: M["model"] if not M["model"].isdigit() else name(M)
    rows = ""
    for y in common:
        a_, b_ = ya[y], yb[y]
        rows += f'<tr><td>{y}</td>' + "".join(
            f'<td>{cell(a_, key, fv) if ok(y) else "–"}</td><td>{cell(b_, key, fv) if ok(y) else "–"}</td>' for key, _, fv, ok in metrics) + "</tr>"
    head = "".join(f'<th>{l}<br><small>{e(sh(A))}</small></th><th>{l}<br><small>{e(sh(B))}</small></th>' for _, l, _, _ in metrics)
    pr = []
    for y in common[-3:]:
        if ya[y]["price_new"] and yb[y]["price_new"]:
            pr.append(f'<li>{y}: {e(na)} מ-{fmt(ya[y]["price_new"][0])} ₪, {e(nb)} מ-{fmt(yb[y]["price_new"][0])} ₪</li>')
    links = lambda M: f'<a href="../{M["slug"]}/index.html">{e(name(M))} יד 2</a>' + (f'<a href="../{M["slug"]}/recalls.html">ריקולים {e(name(M))}</a>' if has_recall_page(M) else "") + "".join(f'<a href="../compare/{s}.html">{e(name(p[0]))} מול {e(name(p[1]))}</a>' for s, p in model_pairs(M) if s != ks)
    body = f"""<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="index.html">השוואות</a> › {e(na)} מול {e(nb)}</div>
<h1>{e(na)} או {e(nb)} יד 2: מה עדיף?</h1>
{bottom_line_box(" ".join(parts))}
<p class="lede">השוואה שנה מול שנה לפי נתוני משרד התחבורה. בכל מדד, ערך נמוך יותר הוא טוב יותר.</p></div>
<section class="card"><h2>השוואה לפי שנתון</h2><div class="tablewrap"><table><thead><tr><th>שנתון</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">"ירדו מהכביש" מוצג רק לשנתונים בני 5 ומעלה. ק"מ, ידיים וליסינג קיימים רק לרכבים מ-2017 ואילך.</p></section>
{f'<section class="card"><h2>מחיר כשהיו חדשים</h2><ul>{"".join(pr)}</ul><p class="note">מחיר הגרסה הזולה ביותר במחירון היבואן.</p></section>' if pr else ""}
{lead_box("insurance", f"{na} או {nb}", "יד 2")}
<section class="card"><h2>עוד על {e(na)}</h2><div class="related">{links(A)}</div></section>
<section class="card"><h2>עוד על {e(nb)}</h2><div class="related">{links(B)}</div></section>"""
    return url, page(f"{na} או {nb} יד 2: מה עדיף? השוואה לפי שנתון",
                     f"{na} מול {nb} יד 2: שרידות, קילומטראז', ידיים, ליסינג וריקולים בכל שנתון משותף, מנתוני משרד התחבורה.", url, body, 1)

def compare_index():
    by = {}
    for ks, (A, B) in PAIRS.items(): by.setdefault(A["segment"], []).append((ks, A, B))
    secs = "".join(f'<section class="card"><h2>רכבים {SEG_HE[sg]}</h2><div class="related">' + "".join(f'<a href="{ks}.html">{e(name(A))} מול {e(name(B))}</a>' for ks, A, B in by[sg]) + "</div></section>" for sg in SEGS if sg in by)
    body = f'<div><div class="crumbs"><a href="../index.html">דף הבית</a> › השוואות</div><h1>השוואות בין דגמים יד 2</h1><p class="lede">{len(PAIRS)} השוואות בין דגמים מתחרים, שנה מול שנה, מנתוני משרד התחבורה.</p></div>{secs}'
    return "compare/index.html", page("השוואות בין דגמים יד 2: מה עדיף?", "השוואות בין דגמי רכב מתחרים יד 2, שנה מול שנה: שרידות, קילומטראז', ידיים, ליסינג וריקולים.", "compare/index.html", body, 1)

EXTRA = [recall_page(m) for m in MODELS if has_recall_page(m)] + [compare_page(ks, p) for ks, p in PAIRS.items()] + [compare_index()]

META_PIXEL = "824516214280119"   # moran's Meta pixel; only on the ad landing page
def buyer_landing():
    """Landing page for the Meta car-buyer lead campaign (noindex: not in indexable.txt, not linked from the site).
    Leads are collected on our own site, not in a Meta instant form, because Meta's Lead Ad Terms forbid selling leads."""
    px = ("<script>!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};"
          "if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];"
          f"s.parentNode.insertBefore(t,s)}}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');fbq('init','{META_PIXEL}');fbq('track','PageView');</script>")
    opt = lambda xs: "".join(f"<option>{x}</option>" for x in xs)
    body = f"""<div class="hero"><h1>קונים רכב בחודשים הקרובים?</h1><p class="lede">ספרו לנו איזה רכב אתם מחפשים ובאיזה תקציב, וסוכנות רכב באזור המרכז תחזור אליכם עם הצעות מתאימות. בלי התחייבות.</p></div>
<section class="lead" id="form"><h2>לקבל הצעות לרכב</h2><p>לוקח פחות מדקה. סוכנות רכב אחת או יותר יחזרו אליכם בטלפון.</p>
<form data-lead><input type="hidden" name="type" value="buyer">
<label>איזה רכב מחפשים?<input name="car" placeholder="למשל קיה ספורטז' 2020 ומעלה" required></label>
<label>תקציב<select name="budget" required><option value="">בחירה</option>{opt(["עד 50 אלף ₪", "50 עד 90 אלף ₪", "90 עד 140 אלף ₪", "מעל 140 אלף ₪"])}</select></label>
<label>מתי קונים?<select name="timing" required><option value="">בחירה</option>{opt(["תוך חודש", "תוך 1 עד 3 חודשים", "רק בודקים"])}</select></label>
<label>יש רכב לטרייד-אין?<select name="tradein"><option>לא</option><option>כן</option></select></label>
<label>עיר מגורים<input name="city" autocomplete="address-level2" required></label>
<label>שם<input name="name" autocomplete="name" required></label>
<label>טלפון<input type="tel" name="phone" placeholder="050-0000000" autocomplete="tel" pattern="[0-9 +-]{{9,}}" required></label>
<label class="consent" style="grid-column:1/-1;display:flex;gap:8px;align-items:flex-start;font-weight:400"><input type="checkbox" name="consent" value="yes" required style="width:auto;margin-top:4px">אני מאשר/ת שהפרטים יועברו לסוכנות רכב או לסוחר רכב אחד או יותר, שיחזרו אליי עם הצעות לקניית רכב.</label>
<input name="company_fax" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true"><button>לקבל הצעות</button></form>
<small>הפרטים משמשים רק לפנייה בנושא קניית רכב. <a href="../info/privacy.html">מדיניות הפרטיות</a>.</small></section>
<section class="card"><h2>מה זה תיק רכב</h2><p>אתר נתונים על רכבים משומשים לפי דגם ושנה, ממאגרי משרד התחבורה: כמה ירדו מהכביש, קילומטראז' בטסט, ידיים וריקולים. <a href="../index.html">לבדוק דגם לפני שקונים</a>.</p></section>"""
    return "buy/index.html", page("קונים רכב? מקבלים הצעות מסוכנויות רכב | " + a.site_name,
        "משאירים דגם, תקציב ומתי קונים, וסוכנות רכב באזור המרכז חוזרת עם הצעות.", "buy/index.html", body, 1, head_extra=px, upd=False)

INFO = about_pages() + guide_pages() + [buyer_landing()]


# ---------- long-tail articles (prose drafted locally, fact-checked; tables computed here) ----------
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import longtail as LT
ARTICLES = LT.load_articles(a.articles)
for _x in ARTICLES: ART_PUB[f'articles/{_x["slug"]}.html'] = _x.get("published", TODAY.isoformat())
ART_PUB["articles/index.html"] = min(ART_PUB.values()) if ARTICLES else TODAY.isoformat()

def article_page(x):
    url = f'articles/{x["slug"]}.html'
    tables = {p["id"]: LT.table_html(LT.pick_rows(MODELS, BASE, p), p.get("cols", ["off", "owners", "lease", "l100", "price"]), e) for p in x.get("picks", [])}
    def fill(h): return re.sub(r"\{\{table:([\w-]+)\}\}", lambda mt: tables.get(mt.group(1), ""), h)
    secs = "".join(f'<section class="card"><h2>{s["h"]}</h2>{fill(s["html"])}</section>' for s in x["sections"])
    ld = []
    if x.get("faq"):
        secs += '<section class="card"><h2>שאלות נפוצות</h2>' + "".join(f'<details><summary>{e(f["q"])}</summary><p>{f["a"]}</p></details>' for f in x["faq"]) + "</section>"
        ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", f["a"])}} for f in x["faq"]]})
    others = [y for y in ARTICLES if y["slug"] != x["slug"]]
    secs += '<section class="card"><h2>עוד מאמרים</h2><div class="related">' + "".join(f'<a href="{y["slug"]}.html">{e(y["h1"])}</a>' for y in others) + '<a href="../guides/buying-checklist.html">מה לבדוק לפני קניית רכב יד 2</a><a href="../rankings/survival.html">דירוג השרידות המלא</a></div></section>'
    ld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "דף הבית", "item": f"{SITE}/index.html"},
        {"@type": "ListItem", "position": 2, "name": "מאמרים", "item": f"{SITE}/articles/index.html"},
        {"@type": "ListItem", "position": 3, "name": x["crumb"], "item": f"{SITE}/{url}"}]})
    body = f'<div><div class="crumbs"><a href="../index.html">דף הבית</a> › <a href="index.html">מאמרים</a> › {e(x["crumb"])}</div><h1>{e(x["h1"])}</h1><p class="lede">{x["lede"]}</p></div>{secs}'
    return url, page(f'{x["title"]} | {a.site_name}', x["desc"], url, body, 1, ld)

def articles_index():
    url = "articles/index.html"
    items = "".join(f'<li><a href="{x["slug"]}.html">{e(x["h1"])}</a>: {e(x["desc"])}</li>' for x in ARTICLES)
    body = f'<div><div class="crumbs"><a href="../index.html">דף הבית</a> › מאמרים</div><h1>מאמרים: איזה רכב יד 2 לקנות, לפי הנתונים</h1><p class="lede">מאמרים שעונים על שאלות נפוצות של קוני רכב משומש. כל טבלה מחושבת מנתוני משרד התחבורה ומתעדכנת עם הנתונים.</p></div><section class="card"><ul>{items}</ul></section>'
    return url, page(f"מאמרים על רכבים משומשים | {a.site_name}", "מאמרים מבוססי נתונים: ג'יפונים מומלצים, רכב משפחתי, היברידי, חסכוני בדלק ובטיחותי יד 2.", url, body, 1)

os.makedirs(a.out, exist_ok=True)
out = [home_page()]
out += INFO
for m in MODELS:
    out.append(hub_page(m))
    out += [model_year_page(m, p, m["years"]) for p in m["years"]]
out += EXTRA
if ARTICLES: out += [article_page(x) for x in ARTICLES] + [articles_index()]
out += [brand_page(bs) for bs in BRANDS] + [year_page(y) for y in YEARS] + [segment_page(sg) for sg in SEGS] + [segment_year_page(sg, y) for sg, y in SEG_YEARS] + [ranking_page(rk) for rk in RANKINGS]
# ---------- new cars (importer price lists + monthly deliveries), built only with --new-cars ----------
TECH_HE = {"ev": "חשמלי", "phev": "פלאג-אין", "hybrid": "היברידי", "petrol": "בנזין", "diesel": "דיזל", "other": "אחר"}
MONTH_HE = ["ינו", "פבר", "מרץ", "אפר", "מאי", "יוני", "יולי", "אוג", "ספט", "אוק", "נוב", "דצמ"]
def mlabel(ym, full=False):
    y, mo = divmod(ym, 100)
    return (["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"][mo - 1] + f" {y}") if full else f"{MONTH_HE[mo - 1]} {str(y)[2:]}"
def pchg(a_, b_): return (a_ - b_) / b_ * 100 if a_ and b_ else None
def signed(v): return "–" if v is None else (f"+{round(v)}%" if round(v) > 0 else ("ללא שינוי" if round(v) == 0 else f"{round(v)}%"))
def nshek(v): return f"{fmt(v)} ₪" if v else "–"

def month_bars(series, hi_year=None):
    """Vertical bars for monthly deliveries. series: [[yyyymm, cars], ...]"""
    mx = max(v for _, v in series) or 1
    cols = "".join(f'<div class="mb{" cur" if hi_year and ym // 100 == hi_year else ""}" title="{mlabel(ym, True)}: {fmt(v)}"><i style="height:{v / mx * 100:.0f}%"></i><span>{MONTH_HE[ym % 100 - 1] if ym % 100 in (1, 4, 7, 10) else ""}</span></div>' for ym, v in series)
    return f'<div class="mbars" role="img" aria-label="מסירות לפי חודש">{cols}</div>'

def new_figure(nm):
    """Photo of the CURRENT generation only (new_images.json). Used-car photos may show an older generation, so they are never reused here."""
    im = NEW_IMAGES.get(nm["slug"])
    if not im: return ""
    return (f'<figure class="hero"><img src="../img/{e(im["file"])}" alt="{e(name(nm))} {nm["year"]}" width="1200" height="675" loading="eager" decoding="async">'
            f'<figcaption>{e(name(nm))}, הדור הנוכחי. צילום: {e(im["credit"])}, <a href="{e(im["source"])}" rel="nofollow noopener">{e(im["license"])}</a> (Wikimedia Commons)</figcaption></figure>')

def new_lead_box(n, y):
    return f"""<section class="lead"><h2>רוצים הצעת מחיר ל{e(n)} חדשה?</h2><p>קנייה, מימון או ליסינג פרטי. משאירים פרטים ומקבלים הצעה. בלי התחייבות.</p>
<form data-lead><input type="hidden" name="type" value="newcar"><input type="hidden" name="car" value="{e(n)} {y}">
<label>מה מעניין אותך<select name="deal"><option>קנייה במזומן</option><option selected>קנייה במימון</option><option>ליסינג פרטי</option><option>עוד מתלבט/ת</option></select></label>
<label>יש רכב לטרייד-אין?<select name="tradein"><option>לא</option><option>כן</option></select></label>
<label>מתי<select name="when"><option>החודש</option><option selected>תוך 3 חודשים</option><option>רק בודק/ת</option></select></label>
<label>שם<input name="name" autocomplete="name" required></label>
<label>טלפון<input type="tel" name="phone" placeholder="050-0000000" autocomplete="tel" required></label><input name="company_fax" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true"><button>לקבל הצעה</button></form>
<small>השארת פרטים מהווה הסכמה להעברתם לסוכנות רכב, לחברת ליסינג או לגוף מימון, ולפנייה טלפונית מהם בנושא רכישת רכב.</small></section>"""

def new_model_page(nm):
    M = NEW["market"]; n = name(nm); y = nm["year"]; url = f"new/{nm['slug']}.html"
    used = BY_SLUG_ALL.get(nm["slug"])
    main = [t for t in nm["trims"] if t["main_importer"]]; other = [t for t in nm["trims"] if not t["main_importer"]]
    p_from, p_to = nm["main_from"] or nm["price_from"], nm["main_to"] or nm["price_to"]
    py = {int(k): v for k, v in nm["price_from_by_year"].items()}; oldest = min(py) if py else None
    ch_price = pchg(p_from, py.get(oldest)) if oldest and oldest < y else None
    ch_sales = pchg(nm["sales_ytd"], nm["sales_ytd_prev"])
    seg_he = SEG_HE.get(nm["segment"], "")
    last = mlabel(M["last_month"], True)
    title = f"{n} חדשה {y}: מחיר, כל הגרסאות ומכירות בישראל"
    desc = (f"מחירון {n} {y}: מ-{fmt(p_from)} עד {fmt(p_to)} ₪ אצל היבואן, {len(nm['trims'])} גרסאות. "
            f"{fmt(nm['sales_12m'])} נמסרו ב-12 החודשים האחרונים. נתוני משרד התחבורה, מתעדכן.")
    chips = (f'<span class="chip"><b>{len(nm["trims"])}</b> גרסאות</span>'
             f'<span class="chip"><b>{fmt(nm["sales_12m"])}</b> נמסרו ב-12 חודשים</span><span class="chip">מקום <b>{nm["rank"]}</b> במכירות</span>'
             + "".join(f'<span class="chip">{TECH_HE[t]}</span>' for t in nm["techs"]))
    bl = [f"הגרסה הזולה של היבואן ({e(nm['main_importer'] or '')}) עולה <b>{nshek(p_from)}</b>, והיקרה <b>{nshek(p_to)}</b>."]
    if ch_price is not None and abs(ch_price) >= 2:
        bl.append(f"מחיר הכניסה {'עלה' if ch_price > 0 else 'ירד'} ב-<b>{abs(ch_price):.0f}%</b> מאז מחירון {oldest} ({nshek(py[oldest])}).")
    if ch_sales is not None and nm["sales_ytd_prev"] >= 100:
        bl.append(f"השנה נמסרו {fmt(nm['sales_ytd'])} רכבים, <b>{signed(ch_sales)}</b> לעומת אותה תקופה אשתקד.")
    bl.append(f"מקום <b>{nm['seg_rank']}</b> בין רכבי ה{seg_he} החדשים, ומקום {nm['rank']} מכל הדגמים ב-12 החודשים האחרונים.")
    cheap_other = min(other, key=lambda t: t["price"]) if other else None
    def trow(t):
        nm_ = f"{t['name']} {t['trim'] or ''}".strip()
        return (f"<tr><td>{e(nm_)}</td><td>{t['year']}</td><td><b>{nshek(t['price'])}</b></td><td>{TECH_HE.get(t['tech'], '–')}</td>"
                f"<td>{fmt(t['hp'])}</td><td>{t['safety'] if t['safety'] is not None else '–'}/8</td><td>{t['pollution'] or '–'}</td></tr>")
    thead = "<thead><tr><th>גרסה</th><th>שנתון</th><th>מחיר מחירון</th><th>הנעה</th><th>כ\"ס</th><th>אבזור בטיחותי</th><th>קבוצת זיהום</th></tr></thead>"
    other_html = ""
    if other:
        gap = f" הזולה שבהן ב-{nshek(cheap_other['price'])}" + (f", {fmt(p_from - cheap_other['price'])} ₪ פחות מהגרסה הזולה של היבואן" if p_from and cheap_other["price"] < p_from else "") + "."
        other_html = (f'<section class="card"><h2>{n} מיבואנים נוספים</h2><p>{len(other)} גרסאות מופיעות במחירון של יבואנים אחרים (יבוא מקביל וחברות ליסינג).{e(gap)} '
                      f'לפני קנייה ביבוא מקביל כדאי לבדוק מי נותן אחריות ושירות, ואם הגרסה זהה למה שהיבואן מוכר.</p>'
                      f'<div class="tablewrap"><table><thead><tr><th>גרסה</th><th>שנתון</th><th>מחיר מחירון</th><th>יבואן</th></tr></thead><tbody>'
                      + "".join(f"<tr><td>{e((t['name'] + ' ' + (t['trim'] or '')).strip())}</td><td>{t['year']}</td><td>{nshek(t['price'])}</td><td>{e(t['importer'])}</td></tr>" for t in other)
                      + "</tbody></table></div></section>")
    # rivals: same segment, starting price within 30%
    riv = [o for o in NEW["models"] if o["segment"] == nm["segment"] and o is not nm and (o["main_from"] or o["price_from"])
           and abs((o["main_from"] or o["price_from"]) - p_from) <= 0.3 * p_from][:8]
    riv_rows = "".join(f'<tr><td><a href="{o["slug"]}.html">{e(name(o))}</a></td><td>{nshek(o["main_from"] or o["price_from"])}</td><td>{fmt(o["sales_12m"])}</td><td>{signed(pchg(o["sales_ytd"], o["sales_ytd_prev"])) if o["sales_ytd_prev"] >= 100 else "חדש"}</td><td>{", ".join(TECH_HE[t] for t in o["techs"][:2])}</td></tr>' for o in [nm] + riv)
    used_html = ""
    if used:
        ys = [q for q in used["years"] if q.get("price_new")][-4:]
        rows_u = "".join(f'<tr><td><a href="../{used["slug"]}/{q["year"]}.html">{n} {q["year"]}</a></td><td>{nshek(q["price_new"][0])}</td><td>{fmt(q["cars"])}</td><td>{fmt(q["km_median"])}</td><td>{fpct(q["ex_lease_pct"])}</td></tr>' for q in reversed(ys))
        used_html = (f'<section class="card"><h2>חדשה או יד 2?</h2><p>לפני שסוגרים על {n} חדשה, כדאי לראות מה קורה לשנתונים קודמים. '
                     f'מחיר המחירון שלהם כשהיו חדשים, כמה מהם על הכביש היום ומה הקילומטראז\' בטסט:</p>'
                     f'<div class="tablewrap"><table><thead><tr><th>שנתון</th><th>מחיר כשהייתה חדשה</th><th>על הכביש</th><th>ק"מ חציוני</th><th>הגיעו מליסינג/השכרה</th></tr></thead><tbody>{rows_u}</tbody></table></div>'
                     f'<p><a href="../{used["slug"]}/index.html">{n} יד 2: איזו שנה הכי כדאי</a></p></section>')
    cheap_par = cheap_other if cheap_other and p_from and cheap_other["price"] < p_from else None
    new_price_bar = (f'<div class="pricebar"><div class="row"><div class="p"><span>מחיר מחירון אצל היבואן ({e(nm["main_importer"] or "")})</span><b>{shek_range(p_from, p_to)}</b></div>'
                     + (f'<div class="p"><span>ביבוא מקביל</span><b>מ-{fmt(cheap_par["price"])} ₪</b></div>' if cheap_par else "")
                     + '</div><p class="note">כולל מע"מ. בסוכנות אפשר לפעמים לקבל הנחה או מבצע.</p></div>')
    body = f"""<nav class="crumbs"><a href="../index.html">תיק רכב</a> › <a href="index.html">רכב חדש</a> › {e(n)}</nav>
<h1>{e(n)} חדשה {y}: מחיר, גרסאות ומכירות</h1>
{new_price_bar}
{new_figure(nm)}<div class="chips">{chips}</div>
<p class="lede">כל הגרסאות של {e(n)} במחירון היבואנים, כמה נמסרו בכל חודש ואיך היא עומדת מול המתחרות. נתוני משרד התחבורה, מסירות עד {last}.</p>
<p class="bottomline"><b>בשורה התחתונה:</b> {" ".join(bl)}</p>
<section class="card"><h2>מחירון {e(n)} {y}</h2><p class="note">מחיר מחירון של היבואן הרשמי ({e(nm['main_importer'] or '')}), כולל מע"מ. המחיר בפועל בסוכנות יכול להיות נמוך יותר בהנחה או במבצע. אבזור בטיחותי: ציון משרד התחבורה מ-0 עד 8. קבוצת זיהום: 1 (נקי) עד 15.</p>
<div class="tablewrap"><table>{thead}<tbody>{"".join(trow(t) for t in main) or "".join(trow(t) for t in nm["trims"])}</tbody></table></div></section>
{new_lead_box(n, y)}
<section class="card"><h2>כמה {e(n)} נמסרו בכל חודש</h2>{month_bars(nm["monthly"], M["last_month"] // 100)}
<p>ב-12 החודשים האחרונים נמסרו {fmt(nm['sales_12m'])} רכבים{f" ({signed(pchg(nm['sales_12m'], nm['sales_prev_12m']))} לעומת 12 החודשים שלפני)" if nm['sales_prev_12m'] >= 100 else ""}. הנתון כולל מסירות לפרטיים, לליסינג ולהשכרה.</p></section>
{other_html}
<section class="card"><h2>{e(n)} מול המתחרות</h2><p>רכבי {seg_he} חדשים במחיר קרוב:</p><div class="tablewrap"><table><thead><tr><th>דגם</th><th>מחיר מ-</th><th>נמסרו ב-12 חודשים</th><th>השנה מול אשתקד</th><th>הנעה</th></tr></thead><tbody>{riv_rows}</tbody></table></div>
<p><a href="index.html">מחירון כל הרכבים החדשים</a> · <a href="best-sellers.html">הרכבים הנמכרים ביותר</a></p></section>
{used_html}"""
    offers = {"@context": "https://schema.org", "@type": "Car", "name": f"{n} {y}", "url": f"{SITE}/{url}", "brand": {"@type": "Brand", "name": nm["brand"]},
              "model": nm["model"], "vehicleModelDate": str(y), "itemCondition": "https://schema.org/NewCondition",
              "offers": {"@type": "AggregateOffer", "priceCurrency": "ILS", "lowPrice": p_from, "highPrice": p_to, "offerCount": len(main) or len(nm["trims"])}}
    return url, page(title, desc, url, body, 1, [offers])

def new_index_page():
    M = NEW["market"]; y = TODAY.year if M["last_month"] // 100 == TODAY.year else M["last_month"] // 100
    tech = M["tech_12m"]; tt = sum(tech.values()) or 1
    rows = "".join(f'<tr><td><a href="{o["slug"]}.html">{e(name(o))}</a></td><td>{SEG_HE.get(o["segment"], "")}</td><td><b>{nshek(o["main_from"] or o["price_from"])}</b></td><td>{nshek(o["main_to"] or o["price_to"])}</td><td>{len(o["trims"])}</td><td>{fmt(o["sales_12m"])}</td></tr>'
                   for o in sorted(NEW["models"], key=lambda o: (o["brand"], o["model"])))
    body = f"""<nav class="crumbs"><a href="../index.html">תיק רכב</a> › רכב חדש</nav>
<h1>מחירון רכב חדש {y}: כל הדגמים</h1>
<p class="lede">מחיר מחירון היבואן לכל דגם, מהגרסה הזולה עד היקרה, וכמה נמסרו ב-12 החודשים האחרונים. מחירוני היבואנים של משרד התחבורה, מתעדכן כמה פעמים בשבוע.</p>
<div class="chips"><span class="chip"><b>{len(NEW["models"])}</b> דגמים</span><span class="chip"><b>{fmt(M["total_12m"])}</b> רכבים חדשים ב-12 חודשים</span>
<span class="chip">חשמליים <b>{fpct(100 * tech.get("ev", 0) / tt)}</b></span><span class="chip">פלאג-אין <b>{fpct(100 * tech.get("phev", 0) / tt)}</b></span><span class="chip">היברידיים <b>{fpct(100 * tech.get("hybrid", 0) / tt)}</b></span></div>
<section class="card"><h2>כל הדגמים לפי יצרן</h2><div class="tablewrap"><table><thead><tr><th>דגם</th><th>סוג</th><th>מחיר מ-</th><th>עד</th><th>גרסאות</th><th>נמסרו ב-12 חודשים</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="note">מחיר של היבואן הרשמי, כולל מע"מ. דגם נכלל אם נמסרו ממנו לפחות 300 רכבים בשנה האחרונה.</p></section>
<p><a href="best-sellers.html">הרכבים הנמכרים ביותר בישראל {y}</a></p>"""
    return "new/index.html", page(f"מחירון רכב חדש {y}: מחירי כל הדגמים בישראל", f"מחירון רכב חדש {y} לפי יבואן: {len(NEW['models'])} דגמים, מהגרסה הזולה עד היקרה, ונתוני מסירות. משרד התחבורה, מתעדכן.", "new/index.html", body, 1)

def best_sellers_page():
    M = NEW["market"]; y = M["last_month"] // 100; last = mlabel(M["last_month"], True)
    top = sorted(NEW["models"], key=lambda o: -o["sales_ytd"])[:30]
    rows = "".join(f'<tr><td>{i}</td><td><a href="{o["slug"]}.html">{e(name(o))}</a></td><td><b>{fmt(o["sales_ytd"])}</b></td><td>{signed(pchg(o["sales_ytd"], o["sales_ytd_prev"])) if o["sales_ytd_prev"] >= 100 else "חדש"}</td><td>{nshek(o["main_from"] or o["price_from"])}</td><td>{", ".join(TECH_HE[t] for t in o["techs"][:2])}</td></tr>' for i, o in enumerate(top, 1))
    segs = ""
    for sg in SEG_HE:
        lst = sorted((o for o in NEW["models"] if o["segment"] == sg), key=lambda o: -o["sales_ytd"])[:5]
        if len(lst) >= 3:
            segs += f'<div><h3>{SEG_HE[sg]}</h3><ol>' + "".join(f'<li><a href="{o["slug"]}.html">{e(name(o))}</a> · {fmt(o["sales_ytd"])}</li>' for o in lst) + "</ol></div>"
    tm = M["tech_monthly"][-12:]
    trows = "".join(f'<tr><td>{mlabel(ym, True)}</td>' + "".join(f'<td>{fpct(100 * d.get(k, 0) / (sum(d.values()) or 1))}</td>' for k in ("ev", "phev", "hybrid", "petrol")) + "</tr>" for ym, d in reversed(tm))
    body = f"""<nav class="crumbs"><a href="../index.html">תיק רכב</a> › <a href="index.html">רכב חדש</a> › הנמכרים ביותר</nav>
<h1>הרכבים הנמכרים ביותר בישראל {y}</h1>
<p class="lede">כמה רכבים חדשים מכל דגם עלו לכביש מתחילת השנה, לפי נתוני המסירות של משרד התחבורה. מעודכן עד {last}.</p>
<div class="chips"><span class="chip"><b>{fmt(M["total_ytd"])}</b> רכבים פרטיים חדשים מתחילת {y}</span><span class="chip"><b>{signed(pchg(M["total_ytd"], M["total_ytd_prev"]))}</b> לעומת אשתקד</span></div>
<section class="card"><h2>מסירות רכב חדש לפי חודש</h2>{month_bars(M["monthly"], y)}</section>
<section class="card"><h2>30 הדגמים המובילים מתחילת השנה</h2><div class="tablewrap"><table><thead><tr><th>#</th><th>דגם</th><th>נמסרו השנה</th><th>מול אשתקד</th><th>מחיר מ-</th><th>הנעה</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section class="card"><h2>המובילים בכל סוג רכב</h2><div class="segtops">{segs}</div></section>
<section class="card"><h2>חשמלי, פלאג-אין או היברידי: איך השוק זז</h2><div class="tablewrap"><table><thead><tr><th>חודש</th><th>חשמלי</th><th>פלאג-אין</th><th>היברידי</th><th>בנזין</th></tr></thead><tbody>{trows}</tbody></table></div></section>
<p><a href="index.html">מחירון רכב חדש {y}</a></p>"""
    return "new/best-sellers.html", page(f"הרכבים הנמכרים ביותר בישראל {y}: דירוג לפי דגם", f"דירוג מכירות רכב חדש בישראל {y} לפי דגם, מגמה מול אשתקד, והמובילים בכל סוג רכב. נתוני מסירות של משרד התחבורה עד {last}.", "new/best-sellers.html", body, 1)

if NEW:
    out += [new_model_page(nm) for nm in NEW["models"]] + [new_index_page(), best_sellers_page()]
LASTMOD = {}
def _norm(doc, iso, he):                       # blank out only the "updated" date, never datePublished
    for pat in ('"dateModified": "%s"', 'article:modified_time" content="%s"', '<time datetime="%s">'):
        doc = doc.replace(pat % iso, pat % "@D@")
    return doc.replace(he, "@H@")
kept = 0
for url, doc in out:
    path = os.path.join(a.out, url); os.makedirs(os.path.dirname(path) or a.out, exist_ok=True)
    LASTMOD[url] = TODAY.isoformat()
    old = prev_doc(url) if PREV else None
    mm = re.search(r'"dateModified": "(\d{4})-(\d{2})-(\d{2})"', old or "")
    if mm:                                     # unchanged data: keep the page as it was, with its real "updated" date
        oiso = "-".join(mm.groups()); ohe = f"{mm.group(3)}.{mm.group(2)}.{mm.group(1)}"
        if oiso != TODAY.isoformat() and _norm(old, oiso, ohe) == _norm(doc, TODAY.isoformat(), TODAY_HE):
            doc = old; LASTMOD[url] = oiso; kept += 1
    open(path, "w", encoding="utf-8").write(doc)
print(f"pages: {len(out)}, unchanged since last build: {kept}")

BRAND_ALIAS = {"bmw": "במוו ב מ וו בי אם וו bmw", "mercedes": "מרצדס בנץ benz", "volvo": "וולוו וולבו", "audi": "אודי אאודי", "lexus": "לקסוס", "mini": "מיני קופר"}
HE_ALIAS = {"toyota-rav4": "ראב 4 ראב4 רב 4", "toyota-chr": "סי אייץ אר", "byd-atto3": "ביוואידי בי ווי די אטו", "tesla-model3": "טסלה מודל", "kia-sportage": "ספורטאז", "mazda-cx5": "סי איקס 5"}
CHAT_JS = r"""(()=>{const EP=%s,LEAD=%s,box=document.querySelector('[data-chat]');if(!box)return;
const log=box.querySelector('.log'),form=box.querySelector('form.ask'),inp=form.querySelector('input'),btn=form.querySelector('button'),H=[];let answers=0,busy=0,offered=0;
const dl=o=>(window.dataLayer=window.dataLayer||[]).push(o);
function add(cls,text){const d=document.createElement('div');d.className='m '+cls;
 text.split(/(https:\/\/tikrehev\.co\.il\/[\w\-\/.]*[\w\/])/).forEach((t,i)=>{if(i%%2){const a=document.createElement('a');a.href=t.replace('https://tikrehev.co.il',location.origin);a.textContent='לעמוד באתר';d.appendChild(a)}else d.appendChild(document.createTextNode(t))});
 log.appendChild(d);log.scrollTop=log.scrollHeight;return d}
function offer(){if(offered||!LEAD)return;offered=1;const o=document.createElement('div');o.className='offer';
 o.innerHTML='<b>רוצים לדעת כמה יעלה לבטח את הרכב?</b><span>משאירים שם וטלפון וסוכן ביטוח חוזר עם הצעה. בלי התחייבות.</span><form><input name="name" placeholder="שם" autocomplete="name" required><input name="phone" type="tel" placeholder="טלפון" autocomplete="tel" required><input name="company_fax" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true"><button>לקבל הצעה</button></form><small>השארת פרטים מהווה הסכמה להעברתם לסוכן ביטוח ולפנייה טלפונית ממנו.</small>';
 log.appendChild(o);log.scrollTop=log.scrollHeight;dl({event:'chat_offer',car:box.dataset.car});
 o.querySelector('form').addEventListener('submit',async ev=>{ev.preventDefault();const f=ev.target,b=f.querySelector('button'),d=Object.fromEntries(new FormData(f));
  Object.assign(d,{type:'insurance',car:box.dataset.car,coverage:'הגיע מהצ׳אט',page:location.pathname});b.disabled=true;let ok=false,msg='משהו השתבש. אפשר לנסות שוב.';
  try{const r=await fetch(LEAD,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});const j=await r.json();ok=!!j.ok;if(j.error)msg=j.error}catch(e){}
  if(!ok){b.disabled=false;let er=f.querySelector('.err');if(!er){er=document.createElement('p');er.className='err';f.appendChild(er)}er.textContent=msg;return}
  dl({event:'generate_lead',lead_type:'insurance',car:box.dataset.car,page_path:location.pathname,source:'chat'});o.innerHTML='<b>תודה! הפרטים התקבלו ונחזור בהקדם.</b>'})}
async function ask(q){q=q.trim();if(!q||busy)return;busy=1;btn.disabled=true;add('u',q);H.push({role:'user',content:q});const w=add('a w','רגע, מחפשים בנתונים…');
 dl({event:'chat_question',car:box.dataset.car,turn:H.filter(h=>h.role=='user').length});let txt='משהו השתבש. אפשר לנסות שוב בעוד רגע.',ok=false;
 try{const r=await fetch(EP,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slug:box.dataset.slug,year:box.dataset.year,page:location.pathname,messages:H.slice(-8)})});
  const j=await r.json();if(j.ok){txt=j.answer;ok=true}else if(j.error)txt=j.error}catch(e){}
 w.remove();add('a',txt);if(ok){H.push({role:'assistant',content:txt});answers++}else H.pop();busy=0;btn.disabled=false;if(answers>=2)offer()}
box.querySelectorAll('.qs button').forEach(b=>b.addEventListener('click',()=>{ask(b.textContent);b.remove()}));
form.addEventListener('submit',ev=>{ev.preventDefault();const q=inp.value;inp.value='';ask(q)})})();
"""
SEARCH_JS = r"""document.querySelectorAll('.search').forEach(box=>{const R=box.dataset.root,inp=box.querySelector('input'),ul=box.querySelector('ul');
const norm=t=>t.toLowerCase().replace(/[׳'"\-]/g,' ').replace(/\s+/g,' ').trim();
const IDX=__IDX__.map(([t,u,k])=>({t,u,k:norm(t+' '+k)}));let sel=-1;
function show(){const q=norm(inp.value);if(!q){ul.hidden=true;return}const w=q.split(' ');
 const r=IDX.filter(x=>w.every(p=>x.k.includes(p))).slice(0,8);sel=-1;
 ul.innerHTML=r.length?r.map(x=>'<li><a href="'+R+x.u+'">'+x.t+'</a></li>').join(''):'<li class="none">לא נמצא דגם כזה. כרגע יש באתר __N__ דגמים פופולריים.</li>';ul.hidden=false}
inp.addEventListener('input',show);inp.addEventListener('focus',show);
inp.addEventListener('keydown',e=>{const a=[...ul.querySelectorAll('a')];if(!a.length)return;
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();sel=(sel+(e.key==='ArrowDown'?1:-1)+a.length)%a.length;a.forEach((x,i)=>x.classList.toggle('on',i===sel))}
 else if(e.key==='Enter'){e.preventDefault();location.href=(a[sel]||a[0]).href}else if(e.key==='Escape'){ul.hidden=true}});
document.addEventListener('click',e=>{if(!box.contains(e.target))ul.hidden=true});});"""
idx = []
for m in MODELS:
    alias = m["slug"].replace("-", " ") + " " + m["slug"].replace("-", "")
    alias += " " + re.sub(r"([a-z])(\d)", r"\1 \2", m["slug"].replace("-", " ")) + " " + HE_ALIAS.get(m["slug"], "") + " " + BRAND_ALIAS.get(m["brand_slug"], "")
    idx.append([f"{name(m)} יד 2 (כל השנים)", f'{m["slug"]}/index.html', alias + " יד שניה משומש"])
    for q in m["years"]:
        idx.append([f'{name(m)} {q["year"]}', f'{m["slug"]}/{q["year"]}.html', alias])
    if has_recall_page(m): idx.append([f"ריקולים {name(m)}", f'{m["slug"]}/recalls.html', alias + " ריקול קריאה לתיקון"])
import shutil
for fn in ("favicon.ico", "favicon.svg", "favicon-48.png", "favicon-192.png", "apple-touch-icon.png"):
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "brand", fn), os.path.join(a.out, fn))
open(os.path.join(a.out, "chat.js"), "w").write(CHAT_JS % (json.dumps(a.chat_endpoint), json.dumps(a.lead_endpoint)))
open(os.path.join(a.out, "search.js"), "w").write(SEARCH_JS.replace("__IDX__", json.dumps(idx, ensure_ascii=False)).replace("__N__", str(len(MODELS))))
open(os.path.join(a.out, "style.css"), "w").write(CSS)
if IMAGES:
    import shutil
    os.makedirs(os.path.join(a.out, "img"), exist_ok=True)
    for im in IMAGES.values():                 # photos already live under img/ (daily rebuild) need no copy
        src = os.path.join(os.path.dirname(os.path.abspath(a.images)), im["file"])
        if os.path.exists(src): shutil.copy(src, os.path.join(a.out, "img", im["file"]))
open(os.path.join(a.out, "sitemap.xml"), "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    + "".join(f"<url><loc>{SITE}/{u}</loc><lastmod>{LASTMOD[u]}</lastmod></url>" for u, _ in out if indexable(u)) + "</urlset>\n")
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User", "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "CCBot"]
open(os.path.join(a.out, "robots.txt"), "w").write("".join(f"User-agent: {b}\nAllow: /\n\n" for b in AI_BOTS) + f"User-agent: *\nAllow: /\nDisallow: /generator/\n\nSitemap: {SITE}/sitemap.xml\n")
def llms_txt(full=False):
    L = [f"# {a.site_name} ({SITE})", "",
         f"> אתר נתונים בעברית על רכבים משומשים בישראל. לכל דגם ושנת ייצור: כמה רכבים עוד על הכביש וכמה ירדו ממנו (מושווה לממוצע של אותה שנת ייצור), קילומטראז' חציוני בטסט האחרון, מספר ידיים, אחוז רכבים שהגיעו מליסינג או השכרה, ריקולים ורכבים שלא תוקנו, צריכת דלק ומערכות בטיחות לפי גימור, ומחיר מחירון כשהרכב היה חדש. כל הנתונים מחושבים מהמאגרים הפתוחים של משרד התחבורה ב-data.gov.il ומתעדכנים מעת לעת (עדכון אחרון {TODAY_HE}).",
         "", f"English summary: Israeli used-car data site in Hebrew. {len(MODELS)} popular models and {len(ALL)} model-years, each with survival rate vs the same production year, median odometer at last inspection, number of owners, ex-lease share, recalls and unfixed cars, fuel consumption and safety systems per trim, and original list price. Source: Israel Ministry of Transport open data (data.gov.il). Statistics describe all cars of a model-year, not a specific vehicle.",
         "", "## מבנה האתר", "",
         f"- [דגם יד 2: איזו שנה הכי כדאי]({SITE}/<model>/index.html): השוואת כל השנתונים של דגם",
         f"- [דגם ושנה]({SITE}/<model>/<year>.html): עמוד מלא לשנתון, כולל שורה תחתונה",
         f"- [ריקולים לדגם]({SITE}/<model>/recalls.html): כל קריאות השירות ומה לבדוק בקנייה",
         f"- [השוואות]({SITE}/compare/index.html): דגם מול דגם מתחרה, שנה מול שנה",
         f"- [דירוגים]({SITE}/rankings/survival.html), [לפי שנת ייצור]({SITE}/years/{YEARS[-1]}.html), [לפי סוג רכב]({SITE}/segments/compact.html)",
         f"- [איך מחשבים את הנתונים]({SITE}/info/methodology.html)", "",
         "## מדריכים", "",
         f"- [מה לבדוק לפני קניית רכב יד 2]({SITE}/guides/buying-checklist.html)",
         f"- [ריקול לרכב: איך בודקים לפי מספר רכב]({SITE}/guides/recalls.html)",
         f"- [רכב שהגיע מליסינג: כדאי לקנות?]({SITE}/guides/ex-lease.html)"] + [f"- [{x['h1']}]({SITE}/articles/{x['slug']}.html)" for x in ARTICLES] + ["",
         "## דגמים", ""]
    for m in sorted(MODELS, key=lambda m: -sum(q["cars"] for q in m["years"])):
        Y = m["years"]; line = f"- [{name(m)} יד 2]({SITE}/{m['slug']}/index.html): {Y[0]['year']} עד {Y[-1]['year']}, {fmt(sum(q['cars'] for q in Y))} רכבים על הכביש"
        if has_recall_page(m): line += f"; [ריקולים]({SITE}/{m['slug']}/recalls.html)"
        L.append(line)
        if full:
            for q in Y:
                L.append(f"  - [{name(m)} {q['year']}]({SITE}/{m['slug']}/{q['year']}.html): " + re.sub(r"<[^>]+>", "", bottom_line_year(m, q)))
    L += ["", "## שימוש בנתונים", "", "מותר לצטט את הנתונים עם קישור לעמוד המקור. הנתונים הם סטטיסטיקה על כל הרכבים מדגם ושנה, ולא מחליפים בדיקה של רכב ספציפי במכון."]
    return "\n".join(L) + "\n"
open(os.path.join(a.out, "llms.txt"), "w", encoding="utf-8").write(llms_txt())
open(os.path.join(a.out, "llms-full.txt"), "w", encoding="utf-8").write(llms_txt(True))
print("pages:", len(out))
