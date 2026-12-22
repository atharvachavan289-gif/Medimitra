"""Drug knowledge used by the rule engine. Plain data — reviewable by a pharmacist.

These tables are a *general reference* compiled from widely published labelling
and guidance. They are deliberately conservative and incomplete; the app tells
users to confirm everything with a doctor or pharmacist.
"""
from __future__ import annotations

# generic name -> info. `max_mg` is the usual adult maximum per day from standard
# labelling (doctors may prescribe differently). `cls` drives duplicate checks.
DRUGS: dict[str, dict] = {
    "paracetamol": {"purpose": "Relieves pain and brings down fever.", "max_mg": 4000},
    "aspirin": {"purpose": "Relieves pain and fever; low doses help prevent blood clots.", "cls": "aspirin"},
    "ibuprofen": {"purpose": "Relieves pain, swelling and fever (an anti-inflammatory).", "max_mg": 3200, "cls": "nsaid"},
    "diclofenac": {"purpose": "Relieves pain and swelling in muscles and joints (an anti-inflammatory).", "max_mg": 150, "cls": "nsaid"},
    "naproxen": {"purpose": "Relieves pain and swelling (an anti-inflammatory).", "cls": "nsaid"},
    "aceclofenac": {"purpose": "Relieves pain and swelling in muscles and joints.", "cls": "nsaid"},
    "etoricoxib": {"purpose": "Relieves pain and swelling in joint conditions.", "cls": "nsaid"},
    "ketorolac": {"purpose": "Short-term relief of moderate to severe pain.", "cls": "nsaid"},
    "amoxicillin": {"purpose": "An antibiotic for bacterial infections.", "cls": "penicillin"},
    "ampicillin": {"purpose": "An antibiotic for bacterial infections.", "cls": "penicillin"},
    "clavulanic acid": {"purpose": "Added to an antibiotic so it works against more bacteria."},
    "azithromycin": {"purpose": "An antibiotic for bacterial infections.", "cls": "macrolide"},
    "clarithromycin": {"purpose": "An antibiotic for bacterial infections.", "cls": "macrolide"},
    "erythromycin": {"purpose": "An antibiotic for bacterial infections.", "cls": "macrolide"},
    "cefixime": {"purpose": "An antibiotic for bacterial infections.", "cls": "cephalosporin"},
    "cefuroxime": {"purpose": "An antibiotic for bacterial infections.", "cls": "cephalosporin"},
    "ceftriaxone": {"purpose": "An antibiotic for bacterial infections.", "cls": "cephalosporin"},
    "ciprofloxacin": {"purpose": "An antibiotic for bacterial infections.", "cls": "fluoroquinolone"},
    "levofloxacin": {"purpose": "An antibiotic for bacterial infections.", "cls": "fluoroquinolone"},
    "metronidazole": {"purpose": "An antibiotic for certain bacterial and parasitic infections."},
    "sulfamethoxazole": {"purpose": "An antibiotic (used with trimethoprim).", "cls": "sulfa"},
    "trimethoprim": {"purpose": "An antibiotic (used with sulfamethoxazole)."},
    "metformin": {"purpose": "Lowers blood sugar in type 2 diabetes.", "max_mg": 3000},
    "glimepiride": {"purpose": "Lowers blood sugar in type 2 diabetes.", "max_mg": 8},
    "atorvastatin": {"purpose": "Lowers cholesterol to protect the heart and blood vessels.", "max_mg": 80, "cls": "statin"},
    "rosuvastatin": {"purpose": "Lowers cholesterol to protect the heart and blood vessels.", "max_mg": 40, "cls": "statin"},
    "simvastatin": {"purpose": "Lowers cholesterol to protect the heart and blood vessels.", "max_mg": 80, "cls": "statin"},
    "amlodipine": {"purpose": "Lowers blood pressure and prevents chest pain.", "max_mg": 10},
    "telmisartan": {"purpose": "Lowers blood pressure.", "max_mg": 80, "cls": "arb"},
    "losartan": {"purpose": "Lowers blood pressure.", "max_mg": 100, "cls": "arb"},
    "lisinopril": {"purpose": "Lowers blood pressure and helps the heart.", "max_mg": 80, "cls": "acei"},
    "enalapril": {"purpose": "Lowers blood pressure and helps the heart.", "cls": "acei"},
    "ramipril": {"purpose": "Lowers blood pressure and helps the heart.", "cls": "acei"},
    "clopidogrel": {"purpose": "Helps prevent blood clots (heart attack and stroke).", "cls": "antiplatelet"},
    "warfarin": {"purpose": "A blood thinner that helps prevent clots.", "cls": "anticoagulant"},
    "pantoprazole": {"purpose": "Reduces stomach acid (acidity, heartburn, ulcers).", "cls": "ppi"},
    "omeprazole": {"purpose": "Reduces stomach acid (acidity, heartburn, ulcers).", "cls": "ppi"},
    "esomeprazole": {"purpose": "Reduces stomach acid (acidity, heartburn, ulcers).", "cls": "ppi"},
    "rabeprazole": {"purpose": "Reduces stomach acid (acidity, heartburn, ulcers).", "cls": "ppi"},
    "domperidone": {"purpose": "Relieves nausea and bloating."},
    "ondansetron": {"purpose": "Prevents and treats nausea and vomiting."},
    "levothyroxine": {"purpose": "Replaces thyroid hormone in an underactive thyroid."},
    "cetirizine": {"purpose": "Relieves allergy symptoms such as sneezing and itching.", "max_mg": 10},
    "fexofenadine": {"purpose": "Relieves allergy symptoms such as sneezing and itching."},
    "montelukast": {"purpose": "Helps prevent asthma attacks and allergy symptoms.", "max_mg": 10},
    "salbutamol": {"purpose": "Quickly opens the airways in asthma and wheezing."},
    "theophylline": {"purpose": "Helps open the airways in asthma and chronic lung disease."},
    "etofylline": {"purpose": "Helps open the airways in asthma and chronic lung disease."},
    "prednisolone": {"purpose": "A steroid that reduces inflammation and allergic reactions."},
    "tramadol": {"purpose": "Relieves moderate to severe pain.", "max_mg": 400},
    "sertraline": {"purpose": "Treats depression and anxiety.", "cls": "ssri"},
    "methotrexate": {"purpose": "Treats certain autoimmune conditions and cancers (dosing is critical)."},
    "sildenafil": {"purpose": "Treats erectile dysfunction (and some lung blood pressure problems).", "cls": "pde5"},
    "tadalafil": {"purpose": "Treats erectile dysfunction and prostate symptoms.", "cls": "pde5"},
    "nitroglycerin": {"purpose": "Relieves or prevents chest pain (angina).", "cls": "nitrate"},
    "isosorbide mononitrate": {"purpose": "Prevents chest pain (angina).", "cls": "nitrate"},
    "isosorbide dinitrate": {"purpose": "Prevents chest pain (angina).", "cls": "nitrate"},
    "potassium chloride": {"purpose": "Replaces potassium when blood levels are low."},
    "calcium": {"purpose": "Calcium supplement for bones and teeth."},
    "iron": {"purpose": "Iron supplement to treat or prevent low iron (anaemia)."},
    "folic acid": {"purpose": "Vitamin B9; prevents and treats folate deficiency."},
    "cholecalciferol": {"purpose": "Vitamin D3 supplement for bones and muscles."},
    "methylcobalamin": {"purpose": "Vitamin B12 supplement for nerves and blood."},
    "ascorbic acid": {"purpose": "Vitamin C supplement."},
    "zinc": {"purpose": "Zinc supplement."},
    "vitamin b complex": {"purpose": "B-vitamin supplement."},
    "multivitamin": {"purpose": "Vitamin and mineral supplement."},
}

# Brand (as printed on Indian prescriptions) -> generic name(s). Matching ignores
# strengths such as "650", dosage forms such as "Tab." and case.
BRANDS: dict[str, list[str]] = {
    "dolo": ["paracetamol"], "crocin": ["paracetamol"], "calpol": ["paracetamol"],
    "pacimol": ["paracetamol"], "metacin": ["paracetamol"],
    "ecosprin": ["aspirin"], "disprin": ["aspirin"], "loprin": ["aspirin"],
    "brufen": ["ibuprofen"], "ibugesic": ["ibuprofen"], "combiflam": ["ibuprofen", "paracetamol"],
    "voveran": ["diclofenac"], "voltaren": ["diclofenac"], "zerodol": ["aceclofenac"],
    "augmentin": ["amoxicillin", "clavulanic acid"], "clavam": ["amoxicillin", "clavulanic acid"],
    "novamox": ["amoxicillin"], "mox": ["amoxicillin"], "amoxil": ["amoxicillin"],
    "azithral": ["azithromycin"], "azee": ["azithromycin"], "zithromax": ["azithromycin"],
    "claribid": ["clarithromycin"], "klacid": ["clarithromycin"],
    "taxim o": ["cefixime"], "zifi": ["cefixime"], "ciplox": ["ciprofloxacin"], "cifran": ["ciprofloxacin"],
    "metrogyl": ["metronidazole"], "flagyl": ["metronidazole"],
    "septran": ["sulfamethoxazole", "trimethoprim"], "bactrim": ["sulfamethoxazole", "trimethoprim"],
    "glycomet": ["metformin"], "glucophage": ["metformin"], "amaryl": ["glimepiride"],
    "atorva": ["atorvastatin"], "atorlip": ["atorvastatin"], "lipitor": ["atorvastatin"],
    "rosuvas": ["rosuvastatin"], "rozavel": ["rosuvastatin"], "zocor": ["simvastatin"],
    "amlong": ["amlodipine"], "amlokind": ["amlodipine"], "norvasc": ["amlodipine"],
    "telma": ["telmisartan"], "telmikind": ["telmisartan"], "losar": ["losartan"],
    "listril": ["lisinopril"], "plavix": ["clopidogrel"], "clopilet": ["clopidogrel"],
    "warf": ["warfarin"], "uniwarfin": ["warfarin"], "coumadin": ["warfarin"],
    "pan": ["pantoprazole"], "pantocid": ["pantoprazole"], "pan d": ["pantoprazole", "domperidone"],
    "omez": ["omeprazole"], "domstal": ["domperidone"], "ondem": ["ondansetron"], "emeset": ["ondansetron"],
    "eltroxin": ["levothyroxine"], "thyronorm": ["levothyroxine"],
    "cetzine": ["cetirizine"], "okacet": ["cetirizine"], "allegra": ["fexofenadine"],
    "montair": ["montelukast"], "montek": ["montelukast"], "asthalin": ["salbutamol"], "ventolin": ["salbutamol"],
    "deriphyllin": ["etofylline", "theophylline"], "wysolone": ["prednisolone"],
    "ultracet": ["tramadol", "paracetamol"], "tramazac": ["tramadol"],
    "serlift": ["sertraline"], "zoloft": ["sertraline"], "folitrax": ["methotrexate"],
    "viagra": ["sildenafil"], "nitrocontin": ["nitroglycerin"], "sorbitrate": ["isosorbide dinitrate"],
    "shelcal": ["calcium", "cholecalciferol"], "calcirol": ["cholecalciferol"], "uprise d3": ["cholecalciferol"],
    "limcee": ["ascorbic acid"], "becosules": ["vitamin b complex"], "zincovit": ["multivitamin"],
    "neurobion": ["vitamin b complex"], "autrin": ["iron"], "fefol": ["iron"],
}

# Words that are not part of a drug name.
FORM_WORDS = {
    "tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules", "syp", "sy", "syr", "syrup", "susp", "suspension",
    "inj", "injection", "drop", "drops", "oint", "ointment", "cream", "gel", "inhaler", "sachet",
    "mg", "mcg", "g", "ml", "iu", "sr", "er", "xl", "cr", "ds", "forte", "plus",
}

# Common spellings found on prescriptions -> catalogue generic names.
GENERIC_ALIASES = {
    "acetaminophen": "paracetamol", "paracetmol": "paracetamol", "asa": "aspirin",
    "acetylsalicylic acid": "aspirin", "amoxycillin": "amoxicillin", "amoxicilin": "amoxicillin",
    "vitamin d3": "cholecalciferol", "vitamin d": "cholecalciferol", "vitamin b12": "methylcobalamin",
    "vitamin c": "ascorbic acid", "kcl": "potassium chloride", "potassium": "potassium chloride",
    "ferrous sulphate": "iron", "ferrous sulfate": "iron", "ferrous ascorbate": "iron",
    "calcium carbonate": "calcium", "co trimoxazole": "sulfamethoxazole",
}

# ---------------------------------------------------------------- rule groups
NSAIDS = {"ibuprofen", "diclofenac", "naproxen", "ketorolac", "etoricoxib", "aceclofenac"}
ACEI = {"lisinopril", "enalapril", "ramipril"}
ARB = {"telmisartan", "losartan"}
NITRATES = {"nitroglycerin", "isosorbide mononitrate", "isosorbide dinitrate"}
PDE5 = {"sildenafil", "tadalafil"}
PENICILLINS = {"amoxicillin", "ampicillin"}

# Each rule: groups A and B (sets of generics), severity, texts.
# severity scale: critical > high > moderate > low
RULES: list[dict] = [
    {"id": "aspirin-warfarin", "a": {"aspirin"}, "b": {"warfarin"}, "severity": "critical",
     "title": "Severe Bleeding & Hemorrhage Risk",
     "description": "Combining Aspirin and Warfarin significantly increases the risk of major internal gastrointestinal bleeding because both are strong blood thinners.",
     "recommendation": "Do not take together unless specifically prescribed and monitored by a doctor. Frequent INR blood testing is required."},
    {"id": "warfarin-paracetamol", "a": {"warfarin"}, "b": {"paracetamol"}, "severity": "moderate",
     "title": "Enhanced Anticoagulant Effect",
     "description": "Regular doses of Paracetamol enhance the blood-thinning effects of Warfarin, increasing bleeding risk.",
     "recommendation": "Limit Paracetamol intake while taking Warfarin. Consult your doctor if pain persists."},
    {"id": "warfarin-nsaid", "a": {"warfarin"}, "b": NSAIDS, "severity": "high",
     "title": "Higher Bleeding Risk",
     "description": "Anti-inflammatory pain relievers (NSAIDs) irritate the stomach lining and add to the blood-thinning effect of Warfarin, raising the risk of serious bleeding.",
     "recommendation": "Avoid unless your doctor has specifically advised it. Ask about safer pain relief."},
    {"id": "warfarin-metronidazole", "a": {"warfarin"}, "b": {"metronidazole"}, "severity": "high",
     "title": "Warfarin Effect Increased",
     "description": "Metronidazole can strongly increase the blood-thinning effect of Warfarin and raise the INR, which increases bleeding risk.",
     "recommendation": "Tell your doctor; the Warfarin dose and INR checks may need to be adjusted."},
    {"id": "pde5-nitrate", "a": PDE5, "b": NITRATES, "severity": "critical",
     "title": "Dangerous Drop in Blood Pressure",
     "description": "Combining medicines for erectile dysfunction with nitrates can cause a sudden, life-threatening drop in blood pressure.",
     "recommendation": "Do not combine these medicines. Seek medical advice before taking either."},
    {"id": "aspirin-nsaid", "a": {"aspirin"}, "b": NSAIDS, "severity": "moderate",
     "title": "Stomach Bleeding Risk and Reduced Aspirin Protection",
     "description": "Taking Aspirin with another anti-inflammatory pain reliever raises the risk of stomach bleeding, and ibuprofen can reduce the heart-protective effect of low-dose Aspirin.",
     "recommendation": "Ask your doctor or pharmacist how to time or replace the pain reliever if you take Aspirin for your heart."},
    {"id": "aspirin-paracetamol", "a": {"aspirin"}, "b": {"paracetamol"}, "severity": "low",
     "title": "Usually Safe, Watch Total Dose",
     "description": "Aspirin and Paracetamol are often used together at normal doses. Long-term use of high doses of both can strain the stomach, liver and kidneys.",
     "recommendation": "Stay within the doses on the prescription and do not add other pain relievers without asking."},
    {"id": "penicillin-methotrexate", "a": PENICILLINS, "b": {"methotrexate"}, "severity": "high",
     "title": "Methotrexate Toxicity Risk",
     "description": "Penicillin-type antibiotics can reduce how quickly the body clears Methotrexate, leading to higher, toxic blood levels.",
     "recommendation": "Needs close medical monitoring and possibly a dose change. Speak to your doctor first."},
    {"id": "nsaid-methotrexate", "a": NSAIDS | {"aspirin"}, "b": {"methotrexate"}, "severity": "high",
     "title": "Methotrexate Toxicity Risk",
     "description": "Anti-inflammatory pain relievers can raise Methotrexate levels in the blood and increase the risk of serious side effects.",
     "recommendation": "Do not combine unless your specialist has advised it; blood tests are required."},
    {"id": "cipro-theophylline", "a": {"ciprofloxacin"}, "b": {"theophylline", "etofylline"}, "severity": "high",
     "title": "Theophylline Toxicity Warning",
     "description": "Ciprofloxacin slows the breakdown of Theophylline, which can raise its level and cause toxicity (fast heartbeat, tremor, seizures).",
     "recommendation": "Ask your doctor about monitoring Theophylline levels or choosing a different antibiotic."},
    {"id": "raas-potassium", "a": ACEI | ARB, "b": {"potassium chloride"}, "severity": "high",
     "title": "High Potassium Warning",
     "description": "Blood pressure medicines of this type (ACE inhibitors, ARBs) raise potassium. Adding a potassium supplement can make it dangerously high.",
     "recommendation": "Avoid potassium supplements unless your doctor prescribed them and monitors your blood levels."},
    {"id": "acei-arb", "a": ACEI, "b": ARB, "severity": "high",
     "title": "Two Similar Blood Pressure Medicines",
     "description": "Taking an ACE inhibitor together with an ARB can cause very low blood pressure, high potassium and kidney problems.",
     "recommendation": "This combination is normally avoided. Check with the prescriber that it is intended."},
    {"id": "simvastatin-clarithromycin", "a": {"simvastatin"}, "b": {"clarithromycin"}, "severity": "high",
     "title": "Muscle Damage Risk",
     "description": "Clarithromycin blocks the breakdown of Simvastatin, greatly increasing the risk of severe muscle damage (rhabdomyolysis).",
     "recommendation": "Simvastatin is usually paused during a Clarithromycin course. Ask your doctor."},
    {"id": "simvastatin-amlodipine", "a": {"simvastatin"}, "b": {"amlodipine"}, "severity": "moderate",
     "title": "Simvastatin Dose Limit",
     "description": "Amlodipine raises Simvastatin levels, so the Simvastatin dose is normally limited to reduce the risk of muscle problems.",
     "recommendation": "Check that the Simvastatin dose is within the limit your doctor intends."},
    {"id": "tramadol-sertraline", "a": {"tramadol"}, "b": {"sertraline"}, "severity": "critical",
     "title": "Serotonin Syndrome Risk",
     "description": "Combining Tramadol with an SSRI such as Sertraline increases the risk of serotonin syndrome and seizures, which can be fatal.",
     "recommendation": "Seek medical guidance about alternative pain relief before taking both."},
    {"id": "ssri-bleeding", "a": {"sertraline"}, "b": NSAIDS | {"aspirin"}, "severity": "moderate",
     "title": "Higher Bleeding Risk",
     "description": "SSRIs such as Sertraline combined with Aspirin or anti-inflammatory pain relievers increase the chance of bleeding, especially in the stomach.",
     "recommendation": "Ask whether a stomach-protecting medicine or a different pain reliever is advisable."},
    {"id": "clopidogrel-ppi", "a": {"clopidogrel"}, "b": {"omeprazole", "esomeprazole"}, "severity": "moderate",
     "title": "Reduced Clopidogrel Effect",
     "description": "Omeprazole and esomeprazole can reduce how well Clopidogrel works to prevent clots.",
     "recommendation": "Your doctor may prefer a different acid-reducing medicine such as Pantoprazole."},
    {"id": "levothyroxine-minerals", "a": {"levothyroxine"}, "b": {"calcium", "iron"}, "severity": "moderate",
     "title": "Thyroid Tablet Absorption",
     "description": "Calcium and iron supplements stop the body absorbing Levothyroxine properly if taken at the same time.",
     "recommendation": "Take Levothyroxine on an empty stomach and keep calcium or iron at least 4 hours apart."},
    {"id": "nsaid-raas", "a": NSAIDS, "b": ACEI | ARB, "severity": "moderate",
     "title": "Kidney and Blood Pressure Effects",
     "description": "Anti-inflammatory pain relievers can weaken the effect of blood pressure medicines and strain the kidneys when combined with them.",
     "recommendation": "Use the lowest dose for the shortest time and keep well hydrated; ask your doctor if pain relief is needed often."},
]

# Duplicate-therapy classes (same class from two different medicines).
DUPLICATE_CLASSES = {"nsaid", "statin", "ppi", "acei", "arb", "macrolide"}

# Allergy words typed on a profile -> generics they cover.
ALLERGY_GROUPS: dict[str, set[str]] = {
    "penicillin": PENICILLINS,
    "penicillins": PENICILLINS,
    "amoxicillin": {"amoxicillin"},
    "sulfa": {"sulfamethoxazole"},
    "sulpha": {"sulfamethoxazole"},
    "sulfonamide": {"sulfamethoxazole"},
    "cephalosporin": {"cefixime", "cefuroxime", "ceftriaxone"},
    "aspirin": {"aspirin"},
    "nsaid": NSAIDS | {"aspirin"},
    "nsaids": NSAIDS | {"aspirin"},
    "ibuprofen": {"ibuprofen"},
    "diclofenac": {"diclofenac"},
    "paracetamol": {"paracetamol"},
    "macrolide": {"azithromycin", "clarithromycin", "erythromycin"},
    "fluoroquinolone": {"ciprofloxacin", "levofloxacin"},
    "ciprofloxacin": {"ciprofloxacin"},
    "metronidazole": {"metronidazole"},
}

# Hindi and Marathi texts that shipped with the original project, keyed by the
# exact English wording above, so those two warnings work with no AI call.
STATIC_TRANSLATIONS: dict[str, dict[str, str]] = {
    "Severe Bleeding & Hemorrhage Risk": {
        "Marathi": "रक्तस्रावाचा गंभीर धोका (Severe Bleeding Risk)",
        "Hindi": "गंभीर रक्तस्राव का जोखिम (Severe Bleeding Risk)"},
    "Combining Aspirin and Warfarin significantly increases the risk of major internal gastrointestinal bleeding because both are strong blood thinners.": {
        "Marathi": "अ‍ॅस्पिरिन आणि वॉरफिरिन एकत्र घेतल्यास पोटात किंवा शरीरात गंभीर अंतर्गत रक्तस्राव होण्याचा धोका खूप वाढतो कारण दोन्ही औषधे रक्त पातळ करतात.",
        "Hindi": "एस्पिरिन और वारफेरिन को एक साथ लेने से गंभीर आंतरिक रक्तस्राव का खतरा काफी बढ़ जाता है क्योंकि दोनों दवाएं खून को पतला करती हैं।"},
    "Do not take together unless specifically prescribed and monitored by a doctor. Frequent INR blood testing is required.": {
        "Marathi": "डॉक्टरांच्या सल्ल्याशिवाय ही औषधे एकत्र घेऊ नका. नियमित रक्ताची तपासणी (INR Test) करणे आवश्यक आहे.",
        "Hindi": "डॉक्टर की सलाह के बिना इन्हें एक साथ न लें। नियमित रक्त जांच (INR टेस्ट) आवश्यक है।"},
    "Enhanced Anticoagulant Effect": {
        "Marathi": "रक्त पातळ होण्याचा धोका", "Hindi": "रक्त पतला होने का खतरा"},
    "Regular doses of Paracetamol enhance the blood-thinning effects of Warfarin, increasing bleeding risk.": {
        "Marathi": "पॅरासिटामॉलचे नियमित सेवन वॉरफिरिनचा प्रभाव वाढवून रक्त स्रावाचा धोका निर्माण करू शकते.",
        "Hindi": "पैरासिटामोल का नियमित सेवन वारफेरिन के प्रभाव को बढ़ाकर रक्तस्राव का जोखिम बढ़ा सकता है।"},
    "Limit Paracetamol intake while taking Warfarin. Consult your doctor if pain persists.": {
        "Marathi": "वॉरफिरिन सुरू असताना पॅरासिटामॉल कमी प्रमाणात घ्या. जास्त त्रास असल्यास डॉक्टरांशी संपर्क साधा.",
        "Hindi": "वारफेरिन लेते समय पैरासिटामोल का सेवन सीमित करें। दर्द बना रहने पर डॉक्टर से परामर्श करें।"},
}
