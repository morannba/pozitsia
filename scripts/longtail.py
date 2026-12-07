"""Long-tail articles for tikrehev: data helpers + rendering.

Articles live as JSON files in car-seo/articles/<slug>.json:
  {"slug", "title", "desc", "h1", "lede", "published", "crumb",
   "picks": [{"id": "suv", "filter": {...}, "sort": "off", "limit": 12}],
   "sections": [{"h": "...", "html": "... {{table:suv}} ..."}],
   "faq": [{"q": "...", "a": "..."}]}
Prose (lede/sections/faq) is drafted by the local model from a brief, then fact-checked.
Tables are computed here from model_years.json at build time, so they never go stale.
"""
import json, os

Y0, Y1 = 2017, 2021  # used-car sweet spot: 5-9 years old, with km/owners/lease data (2017+)
ALL_FEATS = 10


def _w(rows, key):
    """Cars-weighted mean of a per-year metric."""
    pts = [(q[key], q["cars"]) for q in rows if isinstance(q.get(key), (int, float))]
    n = sum(c for _, c in pts)
    return sum(v * c for v, c in pts) / n if n else None


def _wratio(rows, key, base):
    """Cars-weighted mean of metric / same-year baseline."""
    pts = [(q[key] / base[q["year"]][key], q["cars"]) for q in rows
           if isinstance(q.get(key), (int, float)) and base.get(q["year"], {}).get(key)]
    n = sum(c for _, c in pts)
    return sum(v * c for v, c in pts) / n if n else None


def trims(m, y0=Y0, y1=Y1):
    return [t for q in m["years"] if y0 <= q["year"] <= y1 for t in (q.get("trim_specs") or [])]


def is_hybrid(t): return "היברידי" in (t.get("tech") or "")
def is_plugin(t): return "PLUG" in (t.get("tech") or "")
def is_ev(t): return "חשמלי" in (t.get("tech") or "")


def stats(m, base, y0=Y0, y1=Y1, tech=None):
    """Model-level summary over production years y0..y1. tech: None | 'hybrid' (only hybrid trims for fuel/safety)."""
    rows = [q for q in m["years"] if y0 <= q["year"] <= y1]
    if not rows: return None
    ts = trims(m, y0, y1)
    if tech == "hybrid": ts = [t for t in ts if is_hybrid(t)]
    l100 = sorted(t["l100"] for t in ts if t.get("l100") and not is_ev(t) and not is_plugin(t))
    feats = [len(t.get("feats") or []) for t in ts]
    prices = [p for q in rows for p in (q.get("price_new") or [])]
    return {
        "slug": m["slug"], "name": f'{m["brand"]} {m["model"]}', "segment": m["segment"],
        "years": f"{rows[0]['year']}–{rows[-1]['year']}",
        "cars": sum(q["cars"] for q in rows),
        "off_ratio": _wratio(rows, "off_road_pct", base),   # <1 = fewer taken off road than same-year average
        "owners": _w(rows, "owners_avg"), "owners_ratio": _wratio(rows, "owners_avg", base),
        "km_ratio": _wratio(rows, "km_median", base),
        "lease": _w(rows, "ex_lease_pct"),
        "open_recall": _w(rows, "open_recall_pct"),
        "l100": (l100[0], l100[-1]) if l100 else None,
        "l100_med": l100[len(l100) // 2] if l100 else None,
        "feats": (min(feats), max(feats)) if feats else None,
        "airbags": max((t.get("airbags") or 0) for t in ts) if ts else None,
        "price_new": (min(prices), max(prices)) if prices else None,
        "hybrid_trims": sum(1 for t in trims(m, y0, y1) if is_hybrid(t)),
        "all_trims": len(trims(m, y0, y1)),
    }


def select(models, base, flt):
    """flt keys: segments [list], min_cars int, hybrid bool, exclude_ev bool, y0, y1."""
    y0, y1 = flt.get("y0", Y0), flt.get("y1", Y1)
    out = []
    for m in models:
        if flt.get("segments") and m["segment"] not in flt["segments"]: continue
        s = stats(m, base, y0, y1, "hybrid" if flt.get("hybrid") else None)
        if not s or s["cars"] < flt.get("min_cars", 1000): continue
        if flt.get("hybrid") and s["hybrid_trims"] < max(1, s["all_trims"] * flt.get("hybrid_share", 0.5)): continue
        if flt.get("need_l100") and not s["l100"]: continue
        out.append(s)
    return out


SORTS = {
    "off": lambda s: (s["off_ratio"] is None, s["off_ratio"] or 9),
    "l100": lambda s: (s["l100_med"] is None, s["l100_med"] or 99),
    "feats": lambda s: (s["feats"] is None, -((s["feats"] or (0, 0))[1]), -(s["airbags"] or 0)),
    "owners": lambda s: (s["owners_ratio"] is None, s["owners_ratio"] or 9),
}


def pick_rows(models, base, p):
    rows = select(models, base, p.get("filter", {}))
    rows.sort(key=SORTS[p.get("sort", "off")])
    return rows[: p.get("limit", 12)]


# ---------- formatting ----------
def vs(r):
    if r is None: return "–"
    d = round(abs(1 - r) * 100)
    if d < 3: return "כמו הממוצע"
    return f"{d}% {'פחות' if r < 1 else 'יותר'} מהממוצע"


def _f(n): return f"{n:,.0f}" if isinstance(n, (int, float)) else "–"
def _p(n): return (f"{n:.1f}".rstrip("0").rstrip(".") + "%") if isinstance(n, (int, float)) else "–"
def _rng(r, unit=""):
    if not r: return "–"
    a, b = r
    fa = f"{a:g}" if isinstance(a, float) else _f(a)
    fb = f"{b:g}" if isinstance(b, float) else _f(b)
    return f"{fa}{unit}" if a == b else f"{fa}–{fb}{unit}"


COLS = {
    "off": ("ירדו מהכביש", lambda s: vs(s["off_ratio"])),
    "owners": ("ידיים בממוצע", lambda s: f'{s["owners"]:.1f}' if s["owners"] else "–"),
    "lease": ("הגיעו מליסינג/השכרה", lambda s: _p(s["lease"])),
    "l100": ("ליטר ל-100 ק\"מ", lambda s: _rng(s["l100"])),
    "l100_med": ("צריכה טיפוסית", lambda s: f'{s["l100_med"]:g}' if s["l100_med"] else "–"),
    "feats": ("מערכות בטיחות", lambda s: f'{_rng(s["feats"])} מתוך {ALL_FEATS}' if s["feats"] else "–"),
    "airbags": ("כריות אוויר", lambda s: _f(s["airbags"]) if s["airbags"] else "–"),
    "price": ("מחיר חדש", lambda s: "₪" + _f(s["price_new"][0]) + (f'–{_f(s["price_new"][1])}' if s["price_new"][1] != s["price_new"][0] else "") if s["price_new"] else "–"),
    "cars": ("על הכביש", lambda s: _f(s["cars"])),
}


def table_html(rows, cols, e, root="../"):
    th = "".join(f"<th>{e(COLS[c][0])}</th>" for c in cols)
    tr = "".join(
        f'<tr><td>{i}</td><td><a href="{root}{s["slug"]}/index.html">{e(s["name"])}</a> <span class="note">{s["years"]}</span></td>'
        + "".join(f"<td>{e(COLS[c][1](s))}</td>" for c in cols) + "</tr>"
        for i, s in enumerate(rows, 1))
    return f'<div class="tablewrap"><table><thead><tr><th>#</th><th>דגם ושנים</th>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def load_articles(d):
    if not d or not os.path.isdir(d): return []
    arts = [json.load(open(os.path.join(d, f), encoding="utf-8")) for f in sorted(os.listdir(d)) if f.endswith(".json")]
    return [x for x in arts if x.get("status", "published") == "published"]


def brief(art, models, base):
    """Facts the local model may use, and nothing else."""
    facts = {}
    for p in art.get("picks", []):
        facts[p["id"]] = [{k: _r(v) for k, v in s.items() if k not in ("hybrid_trims", "all_trims", "slug", "segment")} for s in pick_rows(models, base, p)]
    return facts


def _r(v):
    if isinstance(v, float): return round(v, 2)
    if isinstance(v, (list, tuple)): return [_r(x) for x in v]
    return v
