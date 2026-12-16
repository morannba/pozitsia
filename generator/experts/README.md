# מומחים בודקים

קובץ JSON לכל מומחה: `generator/experts/<slug>.json` (ה-slug הוא הכתובת: `moshe-cohen` → /experts/moshe-cohen.html).
רק `"status": "published"` נבנה ומקושר. `_example.json` הוא תבנית (טיוטה, לא נבנה).

שדות: name, job_title, short_title (מה שמופיע בשורת "נבדק על ידי", לא חובה), org, org_url, website, linkedin,
same_as (פרופילים נוספים), photo (למשל img/experts/moshe-cohen.jpg, ריבועית), credentials (רשימה), areas (רשימה),
bio (HTML), meta_description, status.

כדי לתת קרדיט על מאמר, מוסיפים לקובץ המאמר ב-`articles/`:

    "reviewed_by": "moshe-cohen", "reviewed": "2026-12-20"

ובונים מחדש (או מחכים לריצה הלילית). מתחת לכותרת יופיע "✓ נבדק על ידי ...", וב-Schema יתווסף WebPage עם reviewedBy
ו-lastReviewed. כל מומחה מקבל עמוד /experts/<slug>.html עם ProfilePage + Person (sameAs ללינקדאין ולאתר שלו).

חשוב:
- להוסיף את `experts/index.html` ואת `experts/<slug>.html` ל-`indexable.txt`, אחרת הם יקבלו noindex.
- לתת קרדיט רק על מאמרים שהמומחה באמת קרא, עם התאריך האמיתי.
- לבקש מהמומחה לקשר לעמוד שלו מהלינקדאין או מהאתר שלו.
