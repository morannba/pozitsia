"""Aggregate data.gov.il vehicle datasets into one JSON file per model+year.

Input dir must contain (made by fetch_registry.py / fetch_dataset.py):
  registry.csv.gz        active registry (053cea08...)
  quantities.jsonl.gz    active / inactive counts by brand, model code, year (5e87a7a1...)
  catalog.jsonl.gz       model catalog + specs, WLTP (142afde2...)
  prices.jsonl.gz        importer new-car price lists (39f455bf...)
  recalls.jsonl.gz       manufacturer recall notices (2c33523f...)
  open_recalls.jsonl.gz  cars that did not do a recall (36bf1404...)
  history.jsonl.gz       private car history: km at last test, origin (56063a99...)
  owners.jsonl.gz        ownership changes (bb2355dc...)

Usage: aggregate.py DATA_DIR OUT_JSON
"""
import collections, csv, gzip, json, os, re, statistics, sys

DATA, OUT = sys.argv[1], sys.argv[2]

from families import FAMILIES, RECALL_BRAND, FAM_RE, family_of
YEARS_PER_MODEL = 19
MIN_YEAR, MAX_YEAR = 2008, 2026
PREFER_FROM = 2014      # buyers look at recent years first; older years only fill gaps
HISTORY_FROM = 2017     # history/ownership datasets only cover cars registered from ~2016; 2016 is partial

def zjson(name):
    with gzip.open(f"{DATA}/{name}", "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

def toint(v):
    try: return int(float(v))
    except (TypeError, ValueError): return None

# ---------- registry ----------
print("registry...", flush=True)
plate_key = {}                      # plate -> fam*10000 + year   (fam = -1 -> 99)
fy = collections.defaultdict(lambda: {"n": 0, "fuel": collections.Counter(), "own": collections.Counter(),
                                      "trim": collections.Counter(), "color": collections.Counter(),
                                      "degem": collections.Counter(), "safety": [], "kinuy": collections.Counter()})
year_n = collections.Counter(); year_own = collections.defaultdict(collections.Counter)
with gzip.open(f"{DATA}/registry.csv.gz", "rt", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["sug_degem"] != "P": continue
        y = toint(r["shnat_yitzur"]); p = toint(r["mispar_rechev"])
        if not y or not p: continue
        fam = family_of(r["tozeret_nm"], r["kinuy_mishari"])
        plate_key[p] = (fam if fam >= 0 else 99) * 10000 + y
        year_n[y] += 1; year_own[y][r["baalut"]] += 1
        if fam < 0: continue
        a = fy[(fam, y)]
        a["n"] += 1; a["fuel"][r["sug_delek_nm"]] += 1; a["own"][r["baalut"]] += 1
        if r["ramat_gimur"]: a["trim"][r["ramat_gimur"].strip()] += 1
        if r["tzeva_rechev"]: a["color"][r["tzeva_rechev"].strip()] += 1
        a["degem"][(toint(r["tozeret_cd"]), toint(r["degem_cd"]))] += 1
        a["kinuy"][r["kinuy_mishari"]] += 1
        s = toint(r["ramat_eivzur_betihuty"])
        if s is not None and r["ramat_eivzur_betihuty"] != "": a["safety"].append(s)
print(" cars:", len(plate_key), flush=True)

# ---------- quantities: active vs taken off the road ----------
print("quantities...", flush=True)
q_fy = collections.defaultdict(lambda: [0, 0]); q_y = collections.defaultdict(lambda: [0, 0])
for r in zjson("quantities.jsonl.gz"):
    if r["sug_degem"] != "P": continue
    y = r["shnat_yitzur"]; act = r["mispar_rechavim_pailim"] or 0; gone = r["mispar_rechavim_le_pailim"] or 0
    q_y[y][0] += act; q_y[y][1] += gone
    fam = family_of(r["tozeret_nm"], r["kinuy_mishari"])
    if fam >= 0: q_fy[(fam, y)][0] += act; q_fy[(fam, y)][1] += gone

# ---------- km at last test + origin (leasing / rental) ----------
print("history...", flush=True)
km_fy = collections.defaultdict(list); km_y = collections.defaultdict(list)
orig_fy = collections.defaultdict(collections.Counter); orig_y = collections.defaultdict(collections.Counter)
for r in zjson("history.jsonl.gz"):
    k = plate_key.get(r["mispar_rechev"])
    if k is None: continue
    fam, y = divmod(k, 10000)
    o = r.get("mkoriut_nm") or "פרטי"
    orig_y[y][o] += 1
    if fam != 99: orig_fy[(fam, y)][o] += 1
    km = r.get("kilometer_test_aharon")
    if km and 1000 <= km <= 900000:
        km_y[y].append(km)
        if fam != 99: km_fy[(fam, y)].append(km)

# ---------- ownership changes ("יד") ----------
print("owners...", flush=True)
owners = collections.Counter(); fleet = set()
for r in zjson("owners.jsonl.gz"):
    p = r["mispar_rechev"]
    if p not in plate_key: continue
    if r.get("baalut") == "סוחר": continue          # a dealer holding the car is not a "hand"
    owners[p] += 1
    if r.get("baalut") in ("החכר", "ליסינג", "השכרה"): fleet.add(p)
own_fy = collections.defaultdict(list); own_y = collections.defaultdict(list)
fleet_fy = collections.Counter(); fleet_y = collections.Counter()
for p, n in owners.items():
    fam, y = divmod(plate_key[p], 10000)
    own_y[y].append(n)
    if p in fleet: fleet_y[y] += 1
    if fam != 99:
        own_fy[(fam, y)].append(n)
        if p in fleet: fleet_fy[(fam, y)] += 1

# ---------- recalls ----------
print("recalls...", flush=True)
recalls = {r["RECALL_ID"]: r for r in zjson("recalls.jsonl.gz")}
open_fy = collections.defaultdict(collections.Counter); open_cars_fy = collections.defaultdict(set)
open_cars_y = collections.defaultdict(set)
for r in zjson("open_recalls.jsonl.gz"):
    k = plate_key.get(r["MISPAR_RECHEV"])
    if k is None: continue
    fam, y = divmod(k, 10000)
    open_cars_y[y].add(r["MISPAR_RECHEV"])
    if fam != 99:
        open_fy[(fam, y)][r["RECALL_ID"]] += 1; open_cars_fy[(fam, y)].add(r["MISPAR_RECHEV"])

def catalog_recalls(fam, y):
    f = FAMILIES[fam]; brand = RECALL_BRAND.get(f[1] if isinstance(f[1], str) else f[1][0]); out = []
    for rid, r in recalls.items():
        if r["TOZAR_TEUR"] != brand: continue
        models = [m.strip().upper() for m in re.split(r"[,/]", r["DEGEM"] or "")]
        if not any(m == t or m.startswith(t + " ") for m in models for t in f[6]): continue
        b, e = (r.get("BUILD_BEGIN_A") or "")[:4], (r.get("BUILD_END_A") or "")[:4]
        if b.isdigit() and e.isdigit() and int(b) <= y <= int(e): out.append(rid)
    return out

# ---------- specs + new price ----------
print("catalog + prices...", flush=True)
spec = {}
for r in zjson("catalog.jsonl.gz"):
    spec[(r["tozeret_cd"], r["degem_cd"], r["shnat_yitzur"])] = r
full = collections.defaultdict(list)                 # all catalog rows (one per trim) with safety + emissions
if os.path.exists(f"{DATA}/catalog_full.jsonl.gz"):
    for r in zjson("catalog_full.jsonl.gz"):
        full[(r["tozeret_cd"], r["degem_cd"], r["shnat_yitzur"])].append(r)
FEATS = [("bakarat_stiya_menativ_ind", "בקרת סטייה מנתיב"), ("nitur_merhak_milfanim_ind", "ניטור מרחק מלפנים"),
         ("zihuy_holchey_regel_ind", "זיהוי הולכי רגל"), ("maarechet_ezer_labalam_ind", "בלימה אוטונומית"),
         ("zihuy_beshetah_nistar_ind", "זיהוי רכב בשטח מת"), ("bakarat_shyut_adaptivit_ind", "בקרת שיוט אדפטיבית"),
         ("shlita_automatit_beorot_gvohim_ind", "אורות גבוהים אוטומטיים"), ("zihuy_tamrurey_tnua_ind", "זיהוי תמרורים"),
         ("matzlemat_reverse_ind", "מצלמת רוורס"), ("bakarat_yatzivut_ind", "בקרת יציבות")]
def co2(r):
    v = r.get("CO2_WLTP") or r.get("kamut_CO2")
    if not v and r.get("kamut_CO2_city") and r.get("kamut_CO2_hway"): v = (r["kamut_CO2_city"] + r["kamut_CO2_hway"]) / 2
    return v or None
def l100(r):
    c = co2(r); f = r.get("delek_nm") or ""
    if not c or "חשמל" in f: return None          # electric and plug-in: CO2-based litres would mislead
    return round(c / (26.4 if "דיזל" in f else 23.1), 1)
def trim_specs(degems, y):
    seen, out = set(), []
    for t, d in degems:
        for r in full.get((t, d, y), []):
            k = (r.get("ramat_gimur"), r.get("koah_sus"), r.get("delek_nm"), r.get("technologiat_hanaa_nm"))
            if k in seen: continue
            seen.add(k)
            out.append({"trim": (r.get("ramat_gimur") or "").strip(), "hp": r.get("koah_sus"), "cc": r.get("nefah_manoa"),
                        "fuel": r.get("delek_nm"), "tech": r.get("technologiat_hanaa_nm"), "co2": co2(r), "l100": l100(r),
                        "safety": r.get("nikud_betihut"), "airbags": r.get("mispar_kariot_avir"), "agra": r.get("kvuzat_agra_cd"),
                        "zihum": r.get("kvutzat_zihum"), "green": r.get("madad_yarok"),
                        "feats": [h for f_, h in FEATS if r.get(f_) == 1]})
    return out[:8]
price = collections.defaultdict(list)
for r in zjson("prices.jsonl.gz"):
    if r.get("mehir"): price[(r["tozeret_cd"], r["degem_cd"], r["shnat_yitzur"])].append(r["mehir"])

# ---------- assemble ----------
def med(xs): return int(statistics.median(xs)) if xs else None
def mean(xs, d=2): return round(sum(xs) / len(xs), d) if xs else None
def pct(a, b): return round(100 * a / b, 1) if b else None

baseline = {}
for y in range(MIN_YEAR, MAX_YEAR + 1):
    act, gone = q_y[y]
    baseline[y] = {
        "cars": year_n[y], "off_road_pct": pct(gone, act + gone), "km_median": med(km_y[y]),
        "owners_avg": mean(own_y[y]), "fleet_pct": pct(fleet_y[y], len(own_y[y])),
        "open_recall_pct": pct(len(open_cars_y[y]), year_n[y]),
        "ex_lease_pct": pct(orig_y[y]["החכר"] + orig_y[y]["השכרה"], sum(orig_y[y].values())),
    }

models = []
for fam, f in enumerate(FAMILIES):
    min_n = 120 if f[5] in ("premium", "psuv") else 300          # premium models sell in smaller numbers
    years = sorted((y for y in range(MIN_YEAR, MAX_YEAR + 1) if fy[(fam, y)]["n"] >= min_n),
                   key=lambda y: (y < PREFER_FROM, -fy[(fam, y)]["n"]))
    years = sorted(years[:YEARS_PER_MODEL])
    pages = []
    for y in years:
        a = fy[(fam, y)]; act, gone = q_fy[(fam, y)]
        degems = [d for d, _ in a["degem"].most_common()]
        specs = [spec[(t, d, y)] for t, d in degems if (t, d, y) in spec]
        top = specs[0] if specs else {}
        prices = sorted(p for t, d in degems for p in price.get((t, d, y), []))
        orig = orig_fy[(fam, y)]; norig = sum(orig.values())
        rec_ids = set(catalog_recalls(fam, y)) | set(open_fy[(fam, y)])
        rec = [{"id": rid, "type": recalls[rid].get("SUG_TAKALA"), "desc": (recalls[rid].get("TEUR_TAKALA") or "").strip(),
                "fix": recalls[rid].get("OFEN_TIKUN"), "year": recalls[rid].get("SHNAT_RECALL"),
                "open_cars": open_fy[(fam, y)].get(rid, 0)} for rid in rec_ids if rid in recalls]
        merged = {}                                  # importers file one notice per variant: merge same text
        for r in rec:
            k = r["desc"] or r["id"]
            if k in merged: merged[k]["open_cars"] += r["open_cars"]
            else: merged[k] = r
        rec = sorted(merged.values(), key=lambda r: (-r["open_cars"], -(r["year"] or 0)))
        def rng(field):
            v = sorted({s[field] for s in specs if s.get(field)})
            return [v[0], v[-1]] if v else None
        pages.append({
            "year": y, "cars": a["n"], "taken_off": gone, "off_road_pct": pct(gone, act + gone),
            "km_median": med(km_fy[(fam, y)]), "km_n": len(km_fy[(fam, y)]),
            "owners_avg": mean(own_fy[(fam, y)]), "fleet_pct": pct(fleet_fy[(fam, y)], len(own_fy[(fam, y)])),
            "ex_lease_pct": pct(orig["החכר"] + orig["השכרה"], norig),
            "open_recall_cars": len(open_cars_fy[(fam, y)]), "open_recall_pct": pct(len(open_cars_fy[(fam, y)]), a["n"]),
            "recalls": rec,
            "fuel": a["fuel"].most_common(4), "owner_now": a["own"].most_common(5),
            "trims": a["trim"].most_common(6), "colors": a["color"].most_common(5),
            "variants": a["kinuy"].most_common(5),
            "safety_avg": mean(a["safety"], 1),
            "spec": {k: top.get(k) for k in ("nefah_manoa", "koah_sus", "automatic_ind", "mispar_kariot_avir", "merkav",
                                             "delek_nm", "mishkal_kolel", "mispar_dlatot", "mispar_moshavim", "hanaa_nm",
                                             "kamut_CO2", "technologiat_hanaa_nm")},
            "hp_range": rng("koah_sus"), "cc_range": rng("nefah_manoa"),
            "price_new": [prices[0], prices[-1]] if prices else None,
            "trim_specs": trim_specs(degems, y),
        })
    if len(pages) < 3: print("  skip (too few years)", f[0]); continue
    models.append({"slug": f[0], "brand": f[3], "model": f[4], "segment": f[5], "years": pages})
    print(" ", f[0], [p["year"] for p in pages], flush=True)

HIST_FIELDS = ("km_median", "owners_avg", "fleet_pct", "ex_lease_pct")
for y, b in baseline.items():
    if y < HISTORY_FROM: b.update({k: None for k in HIST_FIELDS})
for mo in models:
    for pg in mo["years"]:
        if pg["year"] < HISTORY_FROM: pg.update({k: None for k in HIST_FIELDS}); pg["km_n"] = 0

with open(OUT, "w", encoding="utf-8") as fo:
    json.dump({"baseline": baseline, "models": models}, fo, ensure_ascii=False)
print("wrote", OUT)
