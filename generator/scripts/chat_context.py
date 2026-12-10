"""Builds the per-model data the tikrehev chat answers from.

Usage: python3 chat_context.py ../data/model_years.json OUT.json
OUT.json maps slug -> {"name", "ctx"}; ctx is a compact Hebrew text block with every number the
site shows for that model (per model year: fleet, survival, km, owners, ex-lease, recalls, specs).
Copy it to ai-checker/checker/car_context.json (the server only answers for slugs listed there).
"""
import json
import sys

SEG_HE = {"mini": "מיני", "small": "קטנים", "compact": "משפחתיים", "suv": "פנאי-שטח", "premium": "פרימיום", "psuv": "פנאי-שטח יוקרתיים"}
SITE = "https://tikrehev.co.il"


def f(n, d=0):
    if not isinstance(n, (int, float)):
        return None
    return f"{n:,.{d}f}"


def vs(v, b, unit="", d=1):
    if not isinstance(v, (int, float)):
        return None
    s = f"{f(v, d)}{unit}"
    return s + (f" (ממוצע לשנתון {f(b, d)}{unit})" if isinstance(b, (int, float)) else "")


def model_ctx(m, base):
    n = f"{m['brand']} {m['model']}"
    L = [f"דגם: {n}. קטגוריה: {SEG_HE.get(m['segment'], m['segment'])}. "
         f"שנתונים באתר: {m['years'][0]['year']}–{m['years'][-1]['year']}. עמוד הדגם: {SITE}/{m['slug']}/index.html. "
         "צריכת דלק בל'/100 היא הערכה לפי פליטת CO2 ביצרן; \"ממוצע לשנתון\" הוא כל הרכבים הפרטיים מאותה שנת ייצור."]
    recalls = {}
    for q in m["years"]:
        y, b = q["year"], base.get(str(q["year"]), {})
        p = [f"{f(q['cars'])} רכבים רשומים"]
        for key, label, unit, d in [("off_road_pct", "ירדו מהכביש", "%", 1), ("km_median", "קילומטראז' חציוני", " ק\"מ", 0),
                                    ("owners_avg", "ידיים בממוצע", "", 1), ("ex_lease_pct", "הגיעו מליסינג/השכרה", "%", 1)]:
            t = vs(q.get(key), b.get(key), unit, d)
            if t:
                p.append(f"{label} {t}")
        if q.get("open_recall_pct"):
            p.append(f"ריקול פתוח ב-{f(q['open_recall_pct'], 1)}% מהרכבים")
        pn = q.get("price_new")
        if pn and pn[0]:
            p.append(f"מחיר מחירון כשהיה חדש {f(pn[0])}" + (f"–{f(pn[1])}" if pn[1] and pn[1] != pn[0] else "") + " ש\"ח")
        sp = q.get("spec") or {}
        if sp:
            p.append(" ".join(x for x in [sp.get("merkav"), sp.get("delek_nm"),
                                           "אוטומטי" if sp.get("automatic_ind") else None] if x))
        if q.get("fuel"):
            p.append("דלק: " + ", ".join(f"{a} {f(c)}" for a, c in q["fuel"][:3]))
        if q.get("owner_now"):
            p.append("בעלות היום: " + ", ".join(f"{a} {f(c)}" for a, c in q["owner_now"][:4]))
        ts, seen = [], set()
        for t in q.get("trim_specs") or []:
            if (t["trim"].upper(), t.get("hp")) in seen:
                continue
            seen.add((t["trim"].upper(), t.get("hp")))
            bits = [t["trim"]]
            if t.get("hp"):
                bits.append(f"{t['hp']} כ\"ס")
            if t.get("cc"):
                bits.append(f"{f(t['cc'])} סמ\"ק")
            if t.get("fuel"):
                bits.append(t["fuel"])
            if t.get("l100"):
                bits.append(f"כ-{t['l100']} ל'/100")
            if t.get("airbags"):
                bits.append(f"{t['airbags']} כריות אוויר")
            if t.get("feats") is not None:
                bits.append(f"מערכות: {', '.join(t['feats']) or 'אין'}")
            ts.append(" ".join(bits))
        if ts:
            p.append("גימורים: " + " | ".join(ts))
        L.append(f"{y} ({SITE}/{m['slug']}/{y}.html): " + "; ".join(p) + ".")
        for r in q.get("recalls") or []:
            e = recalls.setdefault(r["id"], {**r, "years": []})
            e["years"].append(y)
    if recalls:
        L.append("ריקולים (קריאות שירות) לפי משרד התחבורה:")
        for r in sorted(recalls.values(), key=lambda r: -r["year"]):
            L.append(f"- {r['year']}, {r['type']}: {r['desc'].strip()} טיפול: {r['fix']}. שנתונים: {', '.join(map(str, r['years']))}.")
    return n, "\n".join(L)


def main():
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    base = d["baseline"]
    out = {}
    for m in d["models"]:
        n, ctx = model_ctx(m, base)
        out[m["slug"]] = {"name": n, "ctx": ctx}
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    sizes = sorted(len(v["ctx"]) for v in out.values())
    print(len(out), "models; ctx chars min/median/max", sizes[0], sizes[len(sizes) // 2], sizes[-1])


if __name__ == "__main__":
    main()
