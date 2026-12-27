"""New-car data: importer price lists + catalog specs + monthly deliveries -> one JSON for the new-car pages.

Input dir (made by fetch_dataset.py):
  prices.jsonl.gz      importer new-car price lists (39f455bf...)   updated every few days
  catalog.jsonl.gz     model catalog + specs, WLTP (142afde2...)    updated daily
  deliveries.jsonl.gz  new cars put on the road per month (602ac32d...) updated monthly

Usage: newcars.py DATA_DIR OUT_JSON
"""
import collections, gzip, json, re, statistics, sys
from families import ALL_FAMILIES, new_family_of

DATA, OUT = sys.argv[1], sys.argv[2]
MIN_SALES_12M = 300          # a model gets a new-car page only if it sold this many in the last 12 months


def zjson(name):
    with gzip.open(f"{DATA}/{name}", "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def med(xs): return int(statistics.median(xs)) if xs else None


# ---------- catalog: specs per (manufacturer code, model code, year) ----------
cat, cat_any = {}, {}
for r in zjson("catalog.jsonl.gz"):
    if r.get("sug_degem") != "P": continue
    k = (r["tozeret_cd"], r["degem_cd"])
    cat[k + (r["shnat_yitzur"],)] = r
    if k not in cat_any or (r["shnat_yitzur"] or 0) > (cat_any[k]["shnat_yitzur"] or 0): cat_any[k] = r


def tech(c):
    """EV / PHEV / hybrid / petrol / diesel from catalog fields."""
    if not c: return None
    t = (c.get("technologiat_hanaa_nm") or "").upper(); d = c.get("delek_nm") or ""
    if d == "חשמל": return "ev"
    if "PLUG" in t: return "phev"
    if "חשמל/" in d or "היבר" in t or "HYBRID" in t: return "hybrid"
    if "דיזל" in d: return "diesel"
    return "petrol"


# ---------- deliveries: new cars on the road per month ----------
deliv = collections.defaultdict(collections.Counter)      # fam -> month -> cars
month_tot = collections.Counter(); month_tech = collections.defaultdict(collections.Counter)
for r in zjson("deliveries.jsonl.gz"):
    if r.get("sug_degem") != "P": continue
    m, n = r["sgira_month"], r.get("car_num") or 0
    month_tot[m] += n
    month_tech[m][tech(cat_any.get((r["tozeret_cd"], r["degem_cd"]))) or "other"] += n
    fam = new_family_of(r["tozeret_nm"], r["kinuy_mishari"])
    if fam >= 0: deliv[fam][m] += n

months = sorted(month_tot)
LAST = months[-1]                                          # latest month published, e.g. 202611
def back(m, k):                                            # month m minus k months
    y, mm = divmod(m, 100); t = y * 12 + mm - 1 - k
    return (t // 12) * 100 + t % 12 + 1
L12 = [back(LAST, k) for k in range(11, -1, -1)]
L24 = [back(LAST, k) for k in range(23, -1, -1)]
YTD = [m for m in months if m // 100 == LAST // 100]
YTD_PREV = [m - 100 for m in YTD]

# ---------- price lists ----------
price_rows = collections.defaultdict(list)                 # fam -> rows
for r in zjson("prices.jsonl.gz"):
    if r.get("sug_degem") != "P" or not r.get("mehir"): continue
    fam = new_family_of(r["tozeret_nm"], r["kinuy_mishari"])
    if fam >= 0: price_rows[fam].append(r)

# main importer of a brand = the importer with the most price-list rows for it in the last 3 years
imp_n = collections.defaultdict(collections.Counter)
for fam, rows in price_rows.items():
    for r in rows:
        if r["shnat_yitzur"] >= LAST // 100 - 2: imp_n[ALL_FAMILIES[fam][1]][(r.get("shem_yevuan") or "").strip()] += 1
MAIN_IMP = {b: c.most_common(1)[0][0] for b, c in imp_n.items()}

models = []
for fam, f in enumerate(ALL_FAMILIES):
    d = deliv[fam]; s12 = sum(d[m] for m in L12)
    rows = price_rows[fam]
    if s12 < MIN_SALES_12M or not rows: continue
    years = sorted({r["shnat_yitzur"] for r in rows})
    cur_years = [y for y in years if y >= LAST // 100]      # current lineup: this year's and next year's price lists
    if not cur_years: continue                              # no current price list: model not sold new any more
    cur = cur_years[-1]
    trims = {}
    for r in sorted(rows, key=lambda r: -r["shnat_yitzur"]):
        y = r["shnat_yitzur"]
        if y not in cur_years: continue
        c = cat.get((r["tozeret_cd"], r["degem_cd"], y)) or {}
        imp = (r.get("shem_yevuan") or "").strip()
        key = (re.sub(r"[\s\-]", "", r["kinuy_mishari"] or ""), c.get("ramat_gimur"), imp)   # newest model year wins for the same version
        if key in trims: continue
        trims[key] = {
            "name": r["kinuy_mishari"], "trim": c.get("ramat_gimur"), "price": r["mehir"], "year": y,
            "importer": imp, "main_importer": imp == MAIN_IMP.get(f[1]), "hp": c.get("koah_sus"), "cc": c.get("nefah_manoa"),
            "fuel": c.get("delek_nm"), "tech": tech(c), "seats": c.get("mispar_moshavim"), "body": c.get("merkav"),
            "drive": c.get("hanaa_nm"), "safety": c.get("ramat_eivzur_betihuty"), "green": c.get("madad_yarok"),
            "pollution": c.get("kvutzat_zihum"), "co2": c.get("CO2_WLTP"), "airbags": c.get("mispar_kariot_avir"),
            "country": c.get("tozeret_eretz_nm"),
        }
    trims = sorted(trims.values(), key=lambda t: t["price"])
    mrows = [r for r in rows if (r.get("shem_yevuan") or "").strip() == MAIN_IMP.get(f[1])] or rows   # main importer only, so years compare like for like
    myears = sorted({r["shnat_yitzur"] for r in mrows})[-4:]
    by_year = {y: med([r["mehir"] for r in mrows if r["shnat_yitzur"] == y]) for y in myears}
    min_by_year = {y: min(r["mehir"] for r in mrows if r["shnat_yitzur"] == y) for y in myears}
    models.append({
        "slug": f[0], "brand": f[3], "model": f[4], "segment": f[5], "year": cur,
        "trims": trims, "price_from": trims[0]["price"], "price_to": trims[-1]["price"],
        "importers": [i for i, _ in collections.Counter(t["importer"] for t in trims).most_common()],
        "main_importer": MAIN_IMP.get(f[1]),
        "main_from": next((t["price"] for t in trims if t["main_importer"]), None),
        "main_to": next((t["price"] for t in reversed(trims) if t["main_importer"]), None),
        "techs": [t for t, _ in collections.Counter(t["tech"] for t in trims if t["tech"]).most_common()],
        "price_median_by_year": by_year, "price_from_by_year": min_by_year,
        "sales_12m": s12, "sales_prev_12m": sum(d[back(m, 12)] for m in L12),
        "sales_ytd": sum(d[m] for m in YTD), "sales_ytd_prev": sum(d[m] for m in YTD_PREV),
        "monthly": [[m, d[m]] for m in L24],
    })

models.sort(key=lambda m: -m["sales_12m"])
for i, m in enumerate(models, 1): m["rank"] = i
seg_rank = collections.Counter()
for m in models:
    seg_rank[m["segment"]] += 1; m["seg_rank"] = seg_rank[m["segment"]]

market = {
    "last_month": LAST, "months_l24": L24,
    "total_12m": sum(month_tot[m] for m in L12), "total_prev_12m": sum(month_tot[back(m, 12)] for m in L12),
    "total_ytd": sum(month_tot[m] for m in YTD), "total_ytd_prev": sum(month_tot[m] for m in YTD_PREV),
    "monthly": [[m, month_tot[m]] for m in L24],
    "tech_12m": dict(sum((month_tech[m] for m in L12), collections.Counter())),
    "tech_monthly": [[m, dict(month_tech[m])] for m in L24],
}
with open(OUT, "w", encoding="utf-8") as fo:
    json.dump({"market": market, "models": models}, fo, ensure_ascii=False)
print("new-car models:", len(models), "last month:", LAST, "wrote", OUT)
