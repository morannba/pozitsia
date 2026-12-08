"""Draft long-tail article prose with the local model (Ollama), from data facts only.

Run on the Mac (Ollama running):  python3 scripts/draft_articles.py
  [--model gemma3:12b] [--only SLUG] [--force]
Reads articles/*.json with "status": "draft", computes the facts from data/model_years.json,
asks the model for the prose, and writes articles/drafts/<slug>.json for Claude to fact-check.
Nothing is published from here.
"""
import argparse, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import longtail as L

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="gemma3:12b")
ap.add_argument("--only", default="")
ap.add_argument("--force", action="store_true")
ap.add_argument("--ollama", default="http://localhost:11434")
a = ap.parse_args()

D = json.load(open(os.path.join(ROOT, "data", "model_years.json"), encoding="utf-8"))
BASE = {int(k): v for k, v in D["baseline"].items()}
ART = os.path.join(ROOT, "articles")
OUT = os.path.join(ART, "drafts")
os.makedirs(OUT, exist_ok=True)

GLOSSARY = """הסבר למדדים בעובדות:
- off_ratio: כמה מהרכבים מהדגם כבר ירדו מהכביש, ביחס לממוצע של כל הרכבים מאותה שנת ייצור. 0.5 = חצי מהממוצע (טוב), 1.3 = 30% יותר מהממוצע (פחות טוב).
- owners: מספר ידיים ממוצע (בלי סוחרים). lease: אחוז שהגיעו מליסינג או השכרה.
- l100: טווח צריכת דלק בליטר ל-100 ק"מ לפי גימור (הערכה לפי פליטת CO2 רשמית). l100_med: צריכה טיפוסית.
- feats: כמה מתוך 10 מערכות בטיחות יש בגימורים (מינימום ומקסימום). airbags: מספר כריות אוויר מקסימלי.
- price_new: מחיר מחירון כשהרכב היה חדש, בשקלים (לא מחיר יד 2!).
- years: שנות הייצור שנבדקו. cars: כמה רכבים כאלה על הכביש."""

RULES = """כללים מחייבים:
1. כתיבה בעברית פשוטה וברורה, משפטים קצרים, פנייה ניטרלית מגדרית (בלי את/אתה, בלי תרצה/תרצי).
2. כל מספר במאמר חייב להופיע בעובדות. אסור להמציא מספרים, מחירי יד 2, דירוגי בטיחות, חוות דעת של גולשים או ציטוטים.
3. אין לנו מחירי יד 2. מותר להזכיר רק מחיר כשהרכב היה חדש, ולציין שזה מחיר מחירון חדש.
4. לא להמליץ על דגם בגלל מוניטין או ידע כללי. רק לפי הנתונים בעובדות.
5. ירידה מהכביש יכולה לנבוע גם מתאונות ומשימוש אינטנסיבי (ליסינג, מוניות), לא רק מתקלות. לציין את זה פעם אחת.
6. להזכיר שתמיד צריך בדיקת מכון ובדיקת היסטוריה לרכב הספציפי.
7. בלי סימני קריאה, בלי מקפים ארוכים (—), בלי סופרלטיבים שיווקיים.
8. אורך כולל: 500 עד 800 מילים."""

FORMAT = """החזר JSON בלבד, במבנה הזה:
{"desc": "תיאור מטא עד 150 תווים",
 "lede": "פסקת פתיחה של 2-3 משפטים שעונה מיד על השאלה",
 "sections": [
   {"h": "כותרת", "html": "<p>...</p>"},
   ...
 ],
 "faq": [{"q": "שאלה", "a": "תשובה קצרה"}, ...]}
מבנה הסעיפים:
- סעיף "איך בחרנו" שמסביר את המדדים בקצרה.
- סעיף עם הטבלה: ה-html שלו חייב לכלול את הטקסט {{table:ID}} בדיוק (ID מופיע בעובדות), ומשפט אחד לפניו.
- 3 עד 5 סעיפים קצרים, אחד לכל דגם בולט מהטבלה, עם המספרים שלו מהעובדות.
- סעיף "מה לבדוק לפני שקונים".
- 3 עד 4 שאלות נפוצות.
מותר להשתמש רק בתגיות <p>, <ul>, <li>, <b>."""


def ask(prompt):
    body = json.dumps({"model": a.model, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0.3, "num_ctx": 8192}}).encode()
    req = urllib.request.Request(a.ollama + "/api/generate", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(json.loads(r.read())["response"])


for f in sorted(os.listdir(ART)):
    if not f.endswith(".json"): continue
    art = json.load(open(os.path.join(ART, f), encoding="utf-8"))
    if art.get("status") != "draft" or (a.only and art["slug"] != a.only): continue
    dst = os.path.join(OUT, art["slug"] + ".json")
    if os.path.exists(dst) and not a.force:
        print("skip (draft exists):", art["slug"]); continue
    facts = L.brief(art, D["models"], BASE)
    prompt = (f"את/ה כותב/ת מאמר לאתר 'תיק רכב', אתר נתונים על רכבים משומשים בישראל (מקור: משרד התחבורה).\n"
              f"נושא המאמר: {art['title']}\nמילת מפתח עיקרית: {art.get('kw', '')}\n\n"
              f"עובדות (JSON, ממוינות מהטוב לפחות טוב):\n{json.dumps(facts, ensure_ascii=False)}\n\n"
              f"{GLOSSARY}\n\n{RULES}\n\n{FORMAT}")
    t = time.time()
    print("drafting:", art["slug"], "...", flush=True)
    d = None
    for attempt in range(1, 5):  # Ollama sometimes cuts off with HTTP 500; retrying works
        try:
            d = ask(prompt); break
        except Exception as ex:
            print(f"  attempt {attempt} failed:", ex); time.sleep(5)
    if d is None: continue
    d["_model"], d["_seconds"], d["_facts"] = a.model, round(time.time() - t), facts
    json.dump(d, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  saved {dst} ({d['_seconds']}s)")
