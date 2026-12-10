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

# Model families. brand = prefix of tozeret_nm (brand + country, e.g. "טויוטה אנגליה").
# match = regex on kinuy_mishari (commercial name). he = how Israelis search it.
FAMILIES = [
    # slug, brand prefix, kinuy regex, Hebrew brand, Hebrew model, segment, recall model tokens
    ("toyota-corolla", "טויוטה", r"^COROLLA(?! CROSS)", "טויוטה", "קורולה", "compact", ["COROLLA"]),
    ("kia-picanto", "קיה", r"^PICANTO", "קיה", "פיקנטו", "mini", ["PICANTO"]),
    ("kia-sportage", "קיה", r"^SPORTAGE", "קיה", "ספורטז'", "suv", ["SPORTAGE"]),
    ("mazda-3", "מזדה", r"^(MAZDA ?3|3)\b", "מאזדה", "3", "compact", ["3", "MAZDA3", "MAZDA 3"]),
    ("mitsubishi-outlander", "מיצובישי", r"^OUTLANDER", "מיצובישי", "אאוטלנדר", "suv", ["OUTLANDER"]),
    ("skoda-octavia", "סקודה", r"^OCTAVIA", "סקודה", "אוקטביה", "compact", ["OCTAVIA"]),
    ("hyundai-i10", "יונדאי", r"^I ?10\b", "יונדאי", "i10", "mini", ["I10"]),
    ("hyundai-i20", "יונדאי", r"^I ?20\b", "יונדאי", "i20", "small", ["I20"]),
    ("hyundai-tucson", "יונדאי", r"^TUCSON", "יונדאי", "טוסון", "suv", ["TUCSON"]),
    ("mazda-2", "מזדה", r"^(MAZDA ?2|2)\b", "מאזדה", "2", "small", ["2", "MAZDA2", "MAZDA 2"]),
    ("hyundai-ioniq", "יונדאי", r"^IONIQ(?! ?\d)", "יונדאי", "איוניק", "compact", ["IONIQ"]),
    ("seat-ibiza", "סיאט", r"^IBIZA", "סיאט", "איביזה", "small", ["IBIZA"]),
    ("ford-focus", "פורד", r"^FOCUS", "פורד", "פוקוס", "compact", ["FOCUS"]),
    ("honda-civic", "הונדה", r"^CIVIC", "הונדה", "סיוויק", "compact", ["CIVIC"]),
    ("nissan-qashqai", "ניסאן", r"^QASHQAI", "ניסאן", "קשקאי", "suv", ["QASHQAI"]),
    ("hyundai-i30", "יונדאי", r"^I ?30\b", "יונדאי", "i30", "compact", ["I30"]),
    ("toyota-yaris", "טויוטה", r"^YARIS(?! CROSS)", "טויוטה", "יאריס", "small", ["YARIS"]),
    ("suzuki-swift", "סוזוקי", r"^SWIFT", "סוזוקי", "סוויפט", "small", ["SWIFT"]),
    ("volkswagen-golf", "פולקסווגן", r"^GOLF(?! ?(PLUS|SPORTSVAN))", "פולקסווגן", "גולף", "compact", ["GOLF"]),
    ("mazda-cx5", "מזדה", r"^(MAZDA )?CX-?5\b", "מאזדה", "CX-5", "suv", ["CX-5", "CX5"]),
    ("toyota-rav4", "טויוטה", r"^RAV ?4", "טויוטה", "RAV4", "suv", ["RAV4", "RAV 4"]),
    ("toyota-chr", "טויוטה", r"^C-?HR\b", "טויוטה", "C-HR", "suv", ["C-HR", "CHR"]),
    ("toyota-yaris-cross", "טויוטה", r"^YARIS CROSS", "טויוטה", "יאריס קרוס", "suv", ["YARIS CROSS"]),
    ("toyota-corolla-cross", "טויוטה", r"^COROLLA CROSS", "טויוטה", "קורולה קרוס", "suv", ["COROLLA CROSS"]),
    ("toyota-land-cruiser", "טויוטה", r"^LAND ?CRUISER", "טויוטה", "לנד קרוזר", "suv", ["LAND CRUISER"]),
    ("hyundai-kona", "יונדאי", r"^KONA", "יונדאי", "קונה", "suv", ["KONA"]),
    ("hyundai-elantra", "יונדאי", r"^ELANTRA", "יונדאי", "אלנטרה", "compact", ["ELANTRA"]),
    ("hyundai-i25", "יונדאי", r"^I ?25\b", "יונדאי", "i25", "small", ["I25", "ACCENT"]),
    ("hyundai-i35", "יונדאי", r"^I ?35\b", "יונדאי", "i35", "compact", ["I35"]),
    ("hyundai-venue", "יונדאי", r"^VENUE", "יונדאי", "ונו", "suv", ["VENUE"]),
    ("kia-niro", "קיה", r"^NIRO", "קיה", "נירו", "suv", ["NIRO"]),
    ("kia-stonic", "קיה", r"^STONIC", "קיה", "סטוניק", "suv", ["STONIC"]),
    ("kia-rio", "קיה", r"^RIO\b", "קיה", "ריו", "small", ["RIO"]),
    ("kia-seltos", "קיה", r"^SELTOS", "קיה", "סלטוס", "suv", ["SELTOS"]),
    ("kia-ceed", "קיה", r"^CEED", "קיה", "סיד", "compact", ["CEED"]),
    ("kia-forte", "קיה", r"^FORTE", "קיה", "פורטה", "compact", ["FORTE"]),
    ("seat-arona", "סיאט", r"^ARONA", "סיאט", "ארונה", "suv", ["ARONA"]),
    ("skoda-fabia", "סקודה", r"^FABIA", "סקודה", "פאביה", "small", ["FABIA"]),
    ("skoda-kodiaq", "סקודה", r"^KODIAQ", "סקודה", "קודיאק", "suv", ["KODIAQ"]),
    ("suzuki-sx4", "סוזוקי", r"^(SX4|S-? ?CROSS)", "סוזוקי", "SX4 קרוסאובר", "suv", ["SX4", "S-CROSS"]),
    ("suzuki-vitara", "סוזוקי", r"^VITARA", "סוזוקי", "ויטרה", "suv", ["VITARA"]),
    ("subaru-xv", "סובארו", r"^(XV|CROSSTREK)\b", "סובארו", "XV", "suv", ["XV"]),
    ("subaru-forester", "סובארו", r"^FORESTER", "סובארו", "פורסטר", "suv", ["FORESTER"]),
    ("nissan-micra", "ניסאן", r"^MICRA", "ניסאן", "מיקרה", "small", ["MICRA"]),
    ("nissan-juke", "ניסאן", r"^JUKE", "ניסאן", "ג'וק", "suv", ["JUKE"]),
    ("mitsubishi-space-star", "מיצובישי", r"^SPACE ?STAR", "מיצובישי", "ספייס סטאר", "mini", ["SPACE STAR"]),
    ("byd-atto3", "בי ווי די", r"^ATTO ?3", "BYD", "אטו 3", "suv", ["ATTO 3", "ATTO3"]),
    ("tesla-model3", "טסלה", r"^MODEL ?3", "טסלה", "מודל 3", "compact", ["MODEL 3"]),
    ("peugeot-3008", "פיג'ו", r"^3008", "פיג'ו", "3008", "suv", ["3008"]),
    ("mazda-6", "מזדה", r"^(MAZDA ?6|6)\b", "מאזדה", "6", "compact", ["6", "MAZDA6", "MAZDA 6"]),
    ("renault-megane", "רנו", r"^(MEGANE|GRAND COUPE)", "רנו", "מגאן", "compact", ["MEGANE"]),
    ("chevrolet-spark", "שברולט", r"^SPARK", "שברולט", "ספארק", "mini", ["SPARK"]),
    # --- premium brands (added 2026-12-02) ---
    ("volvo-xc60", "וולבו", r"^XC ?60", "וולוו", "XC60", "psuv", ["XC60", "60XC"]),
    ("volvo-xc40", "וולבו", r"^XC ?40", "וולוו", "XC40", "psuv", ["XC40"]),
    ("volvo-xc90", "וולבו", r"^XC ?90", "וולוו", "XC90", "psuv", ["XC90"]),
    ("volvo-s60", "וולבו", r"^S ?60", "וולוו", "S60", "premium", ["S60"]),
    ("volvo-v40", "וולבו", r"^V ?40", "וולוו", "V40", "premium", ["V40", "V40CC"]),
    ("bmw-1-series", "ב מ וו", r"^M?1\d\d", "ב.מ.וו", "סדרה 1", "premium", ["1"]),
    ("bmw-3-series", "ב מ וו", r"^(M?3\d\d|M3\b)", "ב.מ.וו", "סדרה 3", "premium", ["3", "M3"]),
    ("bmw-5-series", "ב מ וו", r"^(M?5\d\d|M5\b)", "ב.מ.וו", "סדרה 5", "premium", ["5"]),
    ("bmw-x1", "ב מ וו", r"^X1\b", "ב.מ.וו", "X1", "psuv", ["X1"]),
    ("bmw-x3", "ב מ וו", r"^X3\b", "ב.מ.וו", "X3", "psuv", ["X3"]),
    ("bmw-x5", "ב מ וו", r"^X5\b", "ב.מ.וו", "X5", "psuv", ["X5"]),
    ("bmw-x6", "ב מ וו", r"^X6\b", "ב.מ.וו", "X6", "psuv", ["X6"]),
    ("mini-cooper", "ב מ וו", r"^(MINI )?(COOPER|ONE)\b(?!.*COUNTRYMAN)", "מיני", "קופר", "premium", ["MINI", "F56"]),
    ("mini-countryman", "ב מ וו", r"COUNTRYMAN", "מיני", "קאנטרימן", "psuv", ["COUNTRYMAN"]),
    ("mercedes-a-class", "מרצדס", r"^A ?\d{3}", "מרצדס", "A-Class", "premium", ["A CLASS", "A-CLASS", "ACLASS176/177", "A.CLASS"]),
    ("mercedes-c-class", "מרצדס", r"^C ?\d{3}", "מרצדס", "C-Class", "premium", ["C", "C CLASS", "C-CLASS", "C.CLASS"]),
    ("mercedes-e-class", "מרצדס", r"^E ?\d{3}", "מרצדס", "E-Class", "premium", ["E CLASS", "E-CLASS", "E.CLASS"]),
    ("mercedes-cla", "מרצדס", r"^CLA ?\d", "מרצדס", "CLA", "premium", ["CLA", "CLA117/118"]),
    ("mercedes-gla", "מרצדס", r"^GLA ?\d", "מרצדס", "GLA", "psuv", ["GLA"]),
    ("mercedes-glc", "מרצדס", r"^GLC ?\d", "מרצדס", "GLC", "psuv", ["GLC"]),
    ("mercedes-gle", "מרצדס", r"^GLE ?\d", "מרצדס", "GLE", "psuv", ["GLE", "GLE/GLS"]),
    ("audi-a1", "אאודי", r"^A1\b", "אאודי", "A1", "premium", ["A1"]),
    ("audi-a3", "אאודי", r"^A3\b", "אאודי", "A3", "premium", ["A3"]),
    ("audi-a4", "אאודי", r"^A4\b", "אאודי", "A4", "premium", ["A4"]),
    ("audi-a6", "אאודי", r"^A6\b", "אאודי", "A6", "premium", ["A6"]),
    ("audi-q2", "אאודי", r"^Q2\b", "אאודי", "Q2", "psuv", ["Q2"]),
    ("audi-q3", "אאודי", r"^Q3\b", "אאודי", "Q3", "psuv", ["Q3", "Q3 PHEV"]),
    ("audi-q5", "אאודי", r"^Q5\b", "אאודי", "Q5", "psuv", ["Q5", "Q5 PHEV"]),
    ("audi-q7", "אאודי", r"^Q7\b", "אאודי", "Q7", "psuv", ["Q7"]),
    ("lexus-nx", "לקסוס", r"^(LEXUS )?NX", "לקסוס", "NX", "psuv", ["NX", "LEXUS NX", "NX200T", "NX300H"]),
    ("lexus-rx", "לקסוס", r"^(LEXUS )?RX", "לקסוס", "RX", "psuv", ["RX", "RX350", "RX450H", "RX400H"]),
    ("lexus-ux", "לקסוס", r"^(LEXUS )?UX", "לקסוס", "UX", "psuv", ["UX", "UX300", "UX250H"]),
    ("lexus-ct", "לקסוס", r"^(LEXUS )?CT", "לקסוס", "CT", "premium", ["CT200H", "LEXUS CT200H"]),
    ("lexus-is", "לקסוס", r"^(LEXUS )?IS", "לקסוס", "IS", "premium", ["IS", "IS250", "IS300H"]),
    # --- wave 2026-12-10: popular models not yet covered ---
    ("toyota-prius", "טויוטה", r"^PRIUS(?! ?PLUS)", "טויוטה", "פריוס", "compact", ["PRIUS"]),
    ("toyota-prius-plus", "טויוטה", r"^PRIUS ?PLUS", "טויוטה", "פריוס פלוס", "mpv", ["PRIUS PLUS", "PRIUS+"]),
    ("toyota-auris", "טויוטה", r"^AURIS", "טויוטה", "אוריס", "compact", ["AURIS"]),
    ("toyota-camry", "טויוטה", r"^CAMRY", "טויוטה", "קאמרי", "compact", ["CAMRY"]),
    ("toyota-aygo", "טויוטה", r"^AYGO", "טויוטה", "אייגו", "mini", ["AYGO"]),
    ("toyota-verso", "טויוטה", r"^(SPACE )?VERSO", "טויוטה", "ורסו", "mpv", ["VERSO", "SPACE VERSO"]),
    ("toyota-avensis", "טויוטה", r"^AVENSIS", "טויוטה", "אוונסיס", "compact", ["AVENSIS"]),
    ("toyota-highlander", "טויוטה", r"^(GRAND )?HIG?HLANDE?R?", "טויוטה", "היילנדר", "suv", ["HIGHLANDER"]),
    ("honda-jazz", "הונדה", r"^JAZZ", "הונדה", "ג'אז", "small", ["JAZZ", "FIT"]),
    ("honda-crv", "הונדה", r"^CR-? ?V", "הונדה", "CR-V", "suv", ["CR-V", "CRV"]),
    ("honda-hrv", "הונדה", r"^HR-? ?V", "הונדה", "HR-V", "suv", ["HR-V", "HRV"]),
    ("honda-accord", "הונדה", r"^ACCORD", "הונדה", "אקורד", "compact", ["ACCORD"]),
    ("honda-insight", "הונדה", r"^INSIGHT", "הונדה", "אינסייט", "compact", ["INSIGHT"]),
    ("opel-corsa", "אופל", r"^CORSA", "אופל", "קורסה", "small", ["CORSA"]),
    ("opel-astra", "אופל", r"^ASTRA", "אופל", "אסטרה", "compact", ["ASTRA"]),
    ("opel-mokka", "אופל", r"^MOKKA", "אופל", "מוקה", "suv", ["MOKKA"]),
    ("volkswagen-polo", "פולקסווגן", r"^POLO", "פולקסווגן", "פולו", "small", ["POLO"]),
    ("volkswagen-tiguan", "פולקסווגן", r"^TIGUAN", "פולקסווגן", "טיגואן", "suv", ["TIGUAN"]),
    ("volkswagen-jetta", "פולקסווגן", r"^JETTA", "פולקסווגן", "ג'טה", "compact", ["JETTA"]),
    ("volkswagen-passat", "פולקסווגן", r"^PASSAT", "פולקסווגן", "פאסאט", "compact", ["PASSAT"]),
    ("volkswagen-t-cross", "פולקסווגן", r"^T-? ?CROSS", "פולקסווגן", "טי-קרוס", "suv", ["T-CROSS"]),
    ("volkswagen-t-roc", "פולקסווגן", r"^T-? ?ROC", "פולקסווגן", "טי-רוק", "suv", ["T-ROC"]),
    ("volkswagen-caddy", "פולקסווגן", r"^CADDY", "פולקסווגן", "קאדי", "mpv", ["CADDY"]),
    ("citroen-c1", "סיטרואן", r"^C1\b", "סיטרואן", "C1", "mini", ["C1"]),
    ("citroen-c3", "סיטרואן", r"^C3(?! ?(PICASS|AIRCROSS))", "סיטרואן", "C3", "small", ["C3"]),
    ("citroen-c4", "סיטרואן", r"^C4(?! ?(GD |  )?(PICASS|SPACETOURER|CACTUS))", "סיטרואן", "C4", "compact", ["C4"]),
    ("citroen-c4-picasso", "סיטרואן", r"^C4 ?(GD |  )?(PICASS|SPACETOURER)", "סיטרואן", "C4 פיקאסו", "mpv", ["C4 PICASSO", "C4 SPACETOURER", "GRAND C4 PICASSO"]),
    ("citroen-c5-aircross", "סיטרואן", r"^C5 AIRCROSS", "סיטרואן", "C5 איירקרוס", "suv", ["C5 AIRCROSS"]),
    ("citroen-berlingo", "סיטרואן", r"^BERLINGO", "סיטרואן", "ברלינגו", "mpv", ["BERLINGO"]),
    ("peugeot-208", "פיג'ו", r"^208\b", "פיג'ו", "208", "small", ["208"]),
    ("peugeot-2008", "פיג'ו", r"^2008\b", "פיג'ו", "2008", "suv", ["2008"]),
    ("peugeot-308", "פיג'ו", r"^308\b", "פיג'ו", "308", "compact", ["308"]),
    ("peugeot-301", "פיג'ו", r"^301\b", "פיג'ו", "301", "small", ["301"]),
    ("peugeot-5008", "פיג'ו", r"^5008\b", "פיג'ו", "5008", "mpv", ["5008"]),
    ("renault-clio", "רנו", r"^CLIO", "רנו", "קליאו", "small", ["CLIO"]),
    ("renault-captur", "רנו", r"^CAPTUR", "רנו", "קפצ'ור", "suv", ["CAPTUR"]),
    ("renault-kangoo", "רנו", r"^KANGOO", "רנו", "קנגו", "mpv", ["KANGOO"]),
    ("renault-fluence", "רנו", r"^FLUENCE", "רנו", "פלואנס", "compact", ["FLUENCE"]),
    ("renault-kadjar", "רנו", r"^KADJAR", "רנו", "קדג'אר", "suv", ["KADJAR"]),
    ("dacia-duster", "דאצ'יה", r"^DUSTER", "דאצ'יה", "דאסטר", "suv", ["DUSTER"]),
    ("dacia-sandero", "דאצ'יה", r"^SANDERO", "דאצ'יה", "סנדרו", "small", ["SANDERO"]),
    ("skoda-superb", "סקודה", r"^SUPERB", "סקודה", "סופרב", "compact", ["SUPERB"]),
    ("skoda-karoq", "סקודה", r"^KAROQ", "סקודה", "קארוק", "suv", ["KAROQ"]),
    ("skoda-kamiq", "סקודה", r"^KAMIQ", "סקודה", "קאמיק", "suv", ["KAMIQ"]),
    ("skoda-rapid", "סקודה", r"^RAPID", "סקודה", "ראפיד", "compact", ["RAPID"]),
    ("skoda-scala", "סקודה", r"^SCALA", "סקודה", "סקאלה", "compact", ["SCALA"]),
    ("skoda-yeti", "סקודה", r"^YETI", "סקודה", "ייטי", "suv", ["YETI"]),
    ("skoda-roomster", "סקודה", r"^ROOMSTER", "סקודה", "רומסטר", "mpv", ["ROOMSTER"]),
    ("skoda-citigo", "סקודה", r"^CITIGO", "סקודה", "סיטיגו", "mini", ["CITIGO"]),
    ("seat-leon", "סיאט", r"^LEON", "סיאט", "לאון", "compact", ["LEON"]),
    ("seat-ateca", "סיאט", r"^ATECA", "סיאט", "אטקה", "suv", ["ATECA"]),
    ("hyundai-santa-fe", "יונדאי", r"^SANTA ?FE", "יונדאי", "סנטה פה", "suv", ["SANTA FE"]),
    ("hyundai-sonata", "יונדאי", r"^SONATA", "יונדאי", "סונטה", "compact", ["SONATA"]),
    ("hyundai-accent", "יונדאי", r"^ACCENT", "יונדאי", "אקסנט", "small", ["ACCENT"]),
    ("hyundai-ix35", "יונדאי", r"^IX ?35", "יונדאי", "ix35", "suv", ["IX35", "IX 35"]),
    ("hyundai-ioniq-5", "יונדאי", r"^IONIQ ?5", "יונדאי", "איוניק 5", "suv", ["IONIQ 5", "IONIQ5"]),
    ("kia-sorento", "קיה", r"^SORENTO", "קיה", "סורנטו", "suv", ["SORENTO"]),
    ("kia-carnival", "קיה", r"^CARNIVAL", "קיה", "קרניבל", "mpv", ["CARNIVAL"]),
    ("nissan-x-trail", "ניסאן", r"^X-? ?TRAIL", "ניסאן", "אקס-טרייל", "suv", ["X-TRAIL"]),
    ("nissan-sentra", "ניסאן", r"^SENTRA", "ניסאן", "סנטרה", "compact", ["SENTRA"]),
    ("nissan-note", "ניסאן", r"^NOTE", "ניסאן", "נוט", "small", ["NOTE"]),
    ("nissan-tiida", "ניסאן", r"^TIIDA", "ניסאן", "טידה", "compact", ["TIIDA"]),
    ("mitsubishi-asx", "מיצובישי", r"^ASX", "מיצובישי", "ASX", "suv", ["ASX"]),
    ("mitsubishi-lancer", "מיצובישי", r"^LANCER", "מיצובישי", "לנסר", "compact", ["LANCER"]),
    ("mitsubishi-eclipse-cross", "מיצובישי", r"^ECLIPSE ?CROSS", "מיצובישי", "אקליפס קרוס", "suv", ["ECLIPSE CROSS"]),
    ("mitsubishi-attrage", "מיצובישי", r"^ATTRAGE", "מיצובישי", "אטראז'", "small", ["ATTRAGE"]),
    ("mitsubishi-pajero", "מיצובישי", r"^PAJERO", "מיצובישי", "פג'רו", "suv", ["PAJERO"]),
    ("suzuki-ignis", "סוזוקי", r"^IGNIS", "סוזוקי", "איגניס", "mini", ["IGNIS"]),
    ("suzuki-jimny", "סוזוקי", r"^JIMNY", "סוזוקי", "ג'ימני", "suv", ["JIMNY"]),
    ("suzuki-baleno", ("מרוטי סוזוקי", "סוזוקי"), r"^BALENO", "סוזוקי", "באלנו", "small", ["BALENO"]),
    ("suzuki-alto", ("מרוטי סוזוקי", "סוזוקי"), r"^ALTO", "סוזוקי", "אלטו", "mini", ["ALTO"]),
    ("suzuki-splash", ("סוזוקי", "מרוטי סוזוקי"), r"^SPLASH", "סוזוקי", "ספלאש", "small", ["SPLASH"]),
    ("suzuki-celerio", ("מרוטי סוזוקי", "סוזוקי"), r"^CELERIO", "סוזוקי", "סלריו", "mini", ["CELERIO"]),
    ("suzuki-grand-vitara", "סוזוקי", r"^GRAND ?VITARA", "סוזוקי", "גרנד ויטרה", "suv", ["GRAND VITARA"]),
    ("subaru-impreza", "סובארו", r"^IMPREZA", "סובארו", "אימפרזה", "compact", ["IMPREZA"]),
    ("subaru-b4", "סובארו", r"^(B4|LEGACY)", "סובארו", "B4", "compact", ["B4", "LEGACY"]),
    ("chevrolet-trax", "שברולט", r"^TRAX", "שברולט", "טראקס", "suv", ["TRAX"]),
    ("chevrolet-cruze", "שברולט", r"^CRUZE", "שברולט", "קרוז", "compact", ["CRUZE"]),
    ("chevrolet-malibu", "שברולט", r"^MALIBU", "שברולט", "מאליבו", "compact", ["MALIBU"]),
    ("chevrolet-traverse", "שברולט", r"^TRAVERSE", "שברולט", "טראוורס", "mpv", ["TRAVERSE"]),
    ("chevrolet-equinox", "שברולט", r"^EQUINOX", "שברולט", "אקווינוקס", "suv", ["EQUINOX"]),
    ("chevrolet-sonic", "שברולט", r"^SONIC", "שברולט", "סוניק", "small", ["SONIC"]),
    ("jeep-grand-cherokee", ("ג'יפ", "קרייזלר"), r"^GRAND ?CH?E?E?R+O+KE", "ג'יפ", "גרנד צ'ירוקי", "suv", ["GRAND CHEROKEE"]),
    ("chrysler-grand-voyager", "קרייזלר", r"^GRAND ?VOYAGER", "קרייזלר", "גרנד וויאג'ר", "mpv", ["GRAND VOYAGER", "VOYAGER"]),
    ("ford-fiesta", "פורד", r"^FIESTA", "פורד", "פיאסטה", "small", ["FIESTA"]),
    ("ford-explorer", "פורד", r"^EXPLORER", "פורד", "אקספלורר", "suv", ["EXPLORER"]),
    ("ford-kuga", "פורד", r"^KUGA", "פורד", "קוגה", "suv", ["KUGA", "ESCAPE"]),
    ("fiat-500", "פיאט", r"^500(?!X| ?L)", "פיאט", "500", "mini", ["500"]),
    ("fiat-tipo", "פיאט", r"^TIPO", "פיאט", "טיפו", "compact", ["TIPO"]),
    ("mg-zs", "מ.ג'י", r"^ZS", "MG", "ZS", "suv", ["ZS", "ZS EV"]),
    ("mg-ehs", "מ.ג'י", r"^EHS", "MG", "EHS", "suv", ["EHS"]),
    ("mg-4", "מ.ג'י", r"^MG ?4", "MG", "4", "compact", ["MG4"]),
    ("chery-tiggo-8", "צ'רי", r"^TIGGO ?8", "צ'רי", "טיגו 8", "suv", []),
    ("chery-tiggo-7", "צ'רי", r"^TIGGO ?7", "צ'רי", "טיגו 7", "suv", []),
    ("chery-tiggo-4", "צ'רי", r"^TIGGO ?4", "צ'רי", "טיגו 4", "suv", []),
    ("chery-fx", "צ'רי", r"^FX\b", "צ'רי", "FX", "suv", []),
    ("geely-geometry-c", "ג'ילי", r"^GEOMETRY ?C", "ג'ילי", "ג'ומטרי C", "compact", ["GEOMETRY C"]),
    ("byd-seal-u", "בי ווי די", r"^SEAL ?U", "BYD", "סיל U", "suv", ["SEAL U"]),
    ("byd-dolphin", "בי ווי די", r"^DOLPHIN(?! ?SURF)", "BYD", "דולפין", "small", ["DOLPHIN"]),
    ("tesla-model-y", "טסלה", r"^MODEL ?Y", "טסלה", "מודל Y", "suv", ["MODEL Y"]),
    ("mazda-cx3", "מזדה", r"^(MAZDA )?CX-? ?3\b", "מאזדה", "CX-3", "suv", ["CX-3", "CX3"]),
    ("mazda-cx30", "מזדה", r"^(MAZDA )?CX-? ?30\b", "מאזדה", "CX-30", "suv", ["CX-30", "CX30"]),
    ("mazda-5", "מזדה", r"^(MAZDA ?5|5)\b", "מאזדה", "5", "mpv", ["5", "MAZDA5", "MAZDA 5"]),
]
RECALL_BRAND = {"טויוטה": "TOYOTA", "קיה": "KIA", "מזדה": "MAZDA", "מיצובישי": "MITSUBISHI", "סקודה": "SKODA",
                "יונדאי": "HYUNDAI", "סיאט": "SEAT", "פורד": "FORD", "הונדה": "HONDA", "ניסאן": "NISSAN",
                "סוזוקי": "SUZUKI", "פולקסווגן": "VOLKSWAGEN", "סובארו": "SUBARU", "טסלה": "TESLA",
                "פיג'ו": "PEUGEOT", "רנו": "RENAULT", "שברולט": "CHEVROLET", "בי ווי די": "BYD",
                "וולבו": "VOLVO", "ב מ וו": "BMW", "מרצדס": "MERCEDES BENZ", "אאודי": "AUDI", "לקסוס": "LEXUS",
                "אופל": "OPEL", "סיטרואן": "CITROEN", "דאצ'יה": "DACIA", "פיאט": "FIAT", "מ.ג'י": "MG", "ג'יפ": "JEEP",
                "קרייזלר": "CHRYSLER", "ג'ילי": "GEELY", "מרוטי סוזוקי": "SUZUKI"}
FAM_RE = [re.compile(f[2]) for f in FAMILIES]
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

fam_cache = {}
PREFIX_RE = re.compile(r"^(NEW|TOYOTA|SKODA|HYUNDAI|KIA|FIAT|BYD|HONDA|NISSAN|SUZUKI|OPEL|RENAULT|PEUGEOT|CITROEN|VW|VOLKSWAGEN) +")
def family_of(tozeret_nm, kinuy):
    key = (tozeret_nm, kinuy)
    if key not in fam_cache:
        k = PREFIX_RE.sub("", re.sub(r"\s+", " ", (kinuy or "").upper().strip()))
        fam_cache[key] = next((i for i, f in enumerate(FAMILIES) if (tozeret_nm or "").startswith(f[1]) and FAM_RE[i].search(k)), -1)
    return fam_cache[key]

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
