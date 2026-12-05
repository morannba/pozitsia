"""Find one freely licensed photo per model on Wikimedia Commons. Usage: fetch_images.py model_years.json OUT_DIR
Writes OUT_DIR/images.json {slug: {file, credit, license, source, title}} and OUT_DIR/<slug>.webp (1200x675)."""
import io, json, re, sys, time, urllib.parse, urllib.request, html
from PIL import Image
D, OUT = sys.argv[1], sys.argv[2]
UA = {"User-Agent": "TikRechevImageBot/1.0 (https://tikrehev.co.il/info/about.html) python-urllib"}
API = "https://commons.wikimedia.org/w/api.php?"
EN = {"toyota-chr": "Toyota C-HR", "mazda-cx5": "Mazda CX-5", "byd-atto3": "BYD Atto 3", "tesla-model3": "Tesla Model 3",
      "hyundai-i25": "Hyundai Accent", "hyundai-i35": "Hyundai Elantra 2017", "kia-forte": "Kia Cerato", "toyota-yaris-cross": "Toyota Yaris Cross",
      "toyota-corolla-cross": "Toyota Corolla Cross", "toyota-land-cruiser": "Toyota Land Cruiser Prado", "mitsubishi-space-star": "Mitsubishi Space Star",
      "subaru-xv": "Subaru XV", "suzuki-sx4": "Suzuki SX4 S-Cross", "skoda-kodiaq": "Skoda Kodiaq", "seat-arona": "SEAT Arona", "seat-ibiza": "SEAT Ibiza",
      "volkswagen-golf": "Volkswagen Golf", "peugeot-3008": "Peugeot 3008", "renault-megane": "Renault Megane", "chevrolet-spark": "Chevrolet Spark",
      "hyundai-ioniq": "Hyundai Ioniq", "kia-ceed": "Kia Ceed", "toyota-rav4": "Toyota RAV4",
      "mazda-2": "Mazda2", "toyota-yaris": "Toyota Yaris", "toyota-corolla": "Toyota Corolla", "nissan-micra": "Nissan Micra 2017",
      "ford-focus": "Ford Focus", "tesla-model3": "Tesla Model 3", "volvo-xc60": "Volvo XC60", "volvo-xc40": "Volvo XC40",
      "volvo-s60": "Volvo S60", "volvo-v40": "Volvo V40", "bmw-1-series": "BMW 1 Series F20", "bmw-3-series": "BMW 3 Series F30",
      "bmw-5-series": "BMW 5 Series", "bmw-x1": "BMW X1", "bmw-x3": "BMW X3", "bmw-x5": "BMW X5", "bmw-x6": "BMW X6",
      "mini-cooper": "Mini Cooper", "mercedes-a-class": "Mercedes-Benz A-Class", "mercedes-c-class": "Mercedes-Benz C-Class",
      "mercedes-e-class": "Mercedes-Benz E-Class", "mercedes-cla": "Mercedes-Benz CLA", "mercedes-gla": "Mercedes-Benz GLA",
      "mercedes-glc": "Mercedes-Benz GLC", "mercedes-gle": "Mercedes-Benz GLE", "audi-a1": "Audi A1", "audi-a3": "Audi A3",
      "audi-a4": "Audi A4", "audi-q2": "Audi Q2", "audi-q3": "Audi Q3", "audi-q5": "Audi Q5", "audi-q7": "Audi Q7",
      "lexus-nx": "Lexus NX", "lexus-rx": "Lexus RX", "lexus-ux": "Lexus UX", "lexus-ct": "Lexus CT", "lexus-is": "Lexus IS"}
REDO = {"ford-focus", "bmw-1-series", "bmw-3-series", "mini-cooper"}
_OLD_REDO = {"ford-focus", "nissan-micra", "tesla-model3", "hyundai-i35", "mazda-2", "bmw-1-series", "bmw-3-series", "bmw-x5", "mini-cooper",
        "mercedes-c-class", "mercedes-e-class", "audi-a3", "audi-a4", "audi-q5", "audi-q7", "lexus-rx"}
REJECTED = set()  # source pages rejected on review; filled from images.json before popping REDO
MIN_YEAR = {}  # rejected on review 2026-12-05: race car, 2000 model, chrome wrap, duplicate
BAD = re.compile(r"interior|innen|cockpit|dashboard|engine|motor|badge|logo|emblem|wheel|rim|seats|trunk|boot|rear|heck|back|detail|light|lamp|steering|crash|wreck|accident|police|taxi|rally|race|tuning|concept|prototype|\btoy\b|btcc|wrap|chrome|hearse|estate|all.?terrain|shooting|touring|cabrio|convertible|roadster|interior|innenraum|e87|e46|e90|\bmk ?[12]\b|focus ii\b|focus i\b|1964|19[5-9][0-9]|200[0-9]|classic|vintage|model car|miniature|museum", re.I)
NEG = {"cross", "crossover", "sport", "sportback", "coupe", "cabrio", "cabriolet", "convertible", "avant", "allroad", "touring", "gran", "amg", "m", "van", "wagon", "estate", "kombi", "variant", "gti", "gte", "r", "type", "n", "st", "rs", "plug", "phev", "hev"}
OK_LIC = re.compile(r"^(cc[- ]by(-sa)?[- ]?\d|cc0|public domain|pd)", re.I)
def get(params):
    for a in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(params), headers=UA), timeout=60) as r: return json.load(r)
        except Exception as ex: print("retry", ex, flush=True); time.sleep(30 * (a + 1))
    return {}
def strip(t): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", t or ""))).strip()
def candidates(q):
    r = get({"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{q} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 50,
             "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1200})
    return list((r.get("query") or {}).get("pages", {}).values())
def score(p, words, yr):
    t = p["title"]; ii = (p.get("imageinfo") or [{}])[0]; md = ii.get("extmetadata", {})
    lic = strip(md.get("LicenseShortName", {}).get("value"))
    if not OK_LIC.match(lic) or ii.get("mime") != "image/jpeg": return None
    if ii.get("width", 0) < 1200 or ii.get("width", 0) < ii.get("height", 1) * 1.2: return None
    tl = t.lower()
    norm = " " + re.sub(r"[^a-z0-9]+", " ", tl) + " "
    mm = re.search(r" " + r" ?".join(map(re.escape, words)) + r" ", norm)
    if BAD.search(t) or not mm: return None
    nxt = norm[mm.end():].split()[:1]
    if nxt and nxt[0] in NEG: return None
    s = 0
    if re.search(r"front|vorne|frontal|\bfl\b|av\.|avant", t, re.I): s += 3
    ys = [int(y) for y in re.findall(r"(?<!\d)(20[0-2]\d)(?!\d)", t)]
    if ys and ys[0] < MIN_YEAR.get("cur", 0) - 1: return None
    if ys: s += 3 - min(3, abs(ys[0] - yr) / 2)
    else: s -= 1
    if "IMG" in t or "DSC" in t: s -= 0.5
    return s, lic
import os
res = json.load(open(f"{OUT}/images.json")) if os.path.exists(f"{OUT}/images.json") else {}
for k in REDO:
    if k in res: REJECTED.add(res.pop(k)["source"])
REJECTED |= {"https://commons.wikimedia.org/wiki/File:2023_Tesla_Model_3_Performance_AWD.jpg"}
USED = {v["source"] for v in res.values()}
for m in json.load(open(D))["models"]:
    slug = m["slug"]
    if slug in res: continue
    time.sleep(6); q = EN.get(slug) or " ".join(w.capitalize() for w in slug.split("-"))
    words = [w.lower() for w in re.sub(r"[^A-Za-z0-9 ]", " ", q).split()]
    yr = m["years"][len(m["years"]) // 2]["year"]; MIN_YEAR["cur"] = m["years"][0]["year"]
    best = None
    for qq in (q,):
        for p in candidates(qq):
            if p.get("imageinfo") and p["imageinfo"][0].get("descriptionurl") in (REJECTED | USED): continue
            sc = score(p, words, yr)
            if sc and (not best or sc[0] > best[0]): best = (sc[0], sc[1], p)
        if best and best[0] >= 3: break
    if not best: print("NONE", slug); continue
    _, lic, p = best; ii = p["imageinfo"][0]; md = ii["extmetadata"]
    artist = strip(md.get("Artist", {}).get("value")) or "Wikimedia Commons"
    try:
        u = (ii.get("thumburl") or ii["url"]).split("?")[0].replace("://thumb.wikimedia.org/", "://upload.wikimedia.org/")
        raw = None
        for t in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r: raw = r.read(); break
            except urllib.error.HTTPError as he:
                if he.code != 429: raise
                time.sleep(60 * (t + 1))
        if raw is None: raise RuntimeError("429 on download")
    except Exception as ex: print("DLFAIL", slug, ii.get("thumburl") or ii["url"], ex, flush=True); continue
    im = Image.open(io.BytesIO(raw)).convert("RGB"); w, h = im.size; th = int(w * 9 / 16)
    if h > th: top = (h - th) // 2; im = im.crop((0, top, w, top + th))
    im = im.resize((1200, 675), Image.LANCZOS); im.save(f"{OUT}/{slug}.webp", "WEBP", quality=78)
    res[slug] = {"file": f"{slug}.webp", "credit": artist[:120], "license": lic, "source": ii["descriptionurl"], "title": p["title"]}
    print("OK", slug, p["title"], lic, artist[:40], flush=True)
    json.dump(res, open(f"{OUT}/images.json", "w"), ensure_ascii=False, indent=1)
json.dump(res, open(f"{OUT}/images.json", "w"), ensure_ascii=False, indent=1)
print(len(res), "images")
