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
- עמוד אביזרים (קישורי שותפים): קובץ JSON ב-`accessories/` (ראו `tesla.json`). שדה `link` במוצר = קישור השותפים מ-AliExpress Portals; בלעדיו הקישור הוא לעמוד המוצר הרגיל. בעמוד הדגם (models) מופיע בלוק שמפנה לעמוד. להוסיף את העמוד ל-`indexable.txt`.
- תמונה: הקובץ ב-`img/` בשורש הריפו ורשומה ב-`images.json`.

## בנייה מקומית
```
python3 scripts/fetch_registry.py DATA/registry.csv.gz   # ושאר המאגרים, ראו את ה-workflow
python3 scripts/aggregate.py DATA /tmp/model_years.json
python3 scripts/build_site.py /tmp/model_years.json /tmp/out --site-url https://tikrehev.co.il --gtm-id GTM-PWDW29TH \
  --contact-email morannba@gmail.com \
  --articles articles --images images.json --prev ..
```
