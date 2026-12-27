# תיק רכב: המחולל

האתר כולו נבנה מהקבצים כאן. **לא עורכים HTML ידנית**: משנים את `scripts/build_site.py` (או `aggregate.py`) ובונים מחדש.

## עדכון יומי אוטומטי
`.github/workflows/daily-data-refresh.yml` רץ כל לילה (03:30 שעון ישראל בחורף): מוריד את המאגרים מ-data.gov.il, מאחד, בודק שהנתונים שלמים, בונה את כל האתר ודוחף ל-main. GitHub Pages מפרסם.
- עמוד שהנתונים שלו לא השתנו נשאר עם תאריך ה"עודכן" הקודם (`--prev .`). ה-sitemap מקבל lastmod אמיתי לכל עמוד.
- עמוד שכבר באוויר שומר את datePublished שלו; עמוד חדש מקבל את תאריך היום.
- עמודים לא נמחקים אוטומטית. השוואות שכבר באוויר נשמרות.
- אפשר להריץ ידנית: Actions → Daily data refresh → Run workflow.

## טפסי לידים
הטפסים שולחים ישירות ל-Web3Forms (אותו מפתח כמו ב-510kdb), והלידים מגיעים למייל של מורן. `--lead-endpoint off` בונה תצוגה מקדימה שלא שולחת כלום.

## להוסיף תוכן
- דגם חדש: שורה ב-`FAMILIES` בראש `scripts/aggregate.py`.
- מאמר לונג טייל: קובץ JSON ב-`articles/` (הפורמט של `scripts/longtail.py`).
- תמונה: הקובץ ב-`img/` בשורש הריפו ורשומה ב-`images.json`.

## בנייה מקומית
```
python3 scripts/fetch_registry.py DATA/registry.csv.gz   # ושאר המאגרים, ראו את ה-workflow
python3 scripts/aggregate.py DATA /tmp/model_years.json
python3 scripts/build_site.py /tmp/model_years.json /tmp/out --site-url https://tikrehev.co.il --gtm-id GTM-PWDW29TH \
  --contact-email morannba@gmail.com \
  --articles articles --images images.json --prev ..
```

## רכב חדש (`new/`)
`scripts/newcars.py DATA /tmp/new_cars.json` מחבר שלושה מאגרים של משרד התחבורה: מחירוני יבואנים (39f455bf), קטלוג דגמים (142afde2) ומסירות רכב חדש לפי חודש (602ac32d). `build_site.py --new-cars /tmp/new_cars.json` בונה עמוד לכל דגם שנמסרו ממנו 300+ רכבים בשנה האחרונה (`new/<slug>.html`), מחירון (`new/index.html`) והנמכרים ביותר (`new/best-sellers.html`).
- דגמים: `FAMILIES` (משותף ליד 2) ועוד `NEW_FAMILIES` ב-`scripts/families.py` לדגמים שעוד אין מהם מספיק יד 2 (רובם סיניים).
- "יבואן רשמי" = היבואן עם הכי הרבה שורות מחירון למותג ב-3 השנים האחרונות. השאר מוצגים כיבואנים נוספים.
- העמודים noindex עד שנכנסים ל-`indexable.txt` בגלים, כמו כל השאר.
