"""Fixed lists and the numbers behind the rules, each with its source.

Sources, read on 28 December 2026:
RULES  Drugs Rules, 1945, Schedule F Part XII-B (CDSCO copy)
       https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2022/drug_rules/Drugs%20Rules,%201945.pdf
NBTC   Standards for Blood Centres and Blood Transfusion Services, 2nd edition 2022
       https://clinicalestablishments.mohfw.gov.in/sites/default/files/2022-07/1491_1.pdf
NIB    Good Blood Transfusion Practices, National Institute of Biologicals, 2022
       https://www.nib.gov.in/media/Good%20Blood%20Transfusion%20Practices%20Guidance.pdf
DGHS   Blood For Life newsletter, January to March 2025, page 12
       https://www.dghs.mohfw.gov.in/uploads/assets/i5ZJV8Wouib8GsS4CHBkDzzPJBiDBKjxarlU9z93.pdf
"""

from datetime import timedelta

WHOLE, RED, PLASMA = "whole_blood", "red_cells", "plasma"
PLATELETS, CRYO = "platelets", "cryo"
COMPONENTS = {
    WHOLE: "Whole blood",
    RED: "Red cells",
    PLASMA: "Plasma (FFP)",
    PLATELETS: "Platelets",
    CRYO: "Cryoprecipitate",
}
GROUPS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")

# RULES part I item K (2) and (3) and part III (D); NBTC 8.9.1 to 8.9.5. Every
# donation needs all five. A hospital can add tests but never remove one of these.
MANDATORY_TESTS = {
    "hiv": "HIV 1 and 2",
    "hbsag": "Hepatitis B (HBsAg)",
    "hcv": "Hepatitis C",
    "syphilis": "Syphilis",
    "malaria": "Malaria",
}

# The longest life of each component: NBTC 8.18 and RULES part III (E). The day of
# collection is day zero and the last day counts to its midnight (NBTC 8.18.2.1).
# Many bags last less, so staff always enter the date printed on the bag.
LONGEST_LIFE = {WHOLE: 35, RED: 42, PLATELETS: 5, PLASMA: 365, CRYO: 365}

# How long a sample is good for a cross-match. NBTC 8.11.4 says 48 hours after an
# earlier transfusion, NBTC 8.15.2.3 says 72, and NIB (blood samples) says 72 hours
# from taking the sample. We count from taking the sample: 48 meets all three.
CROSSMATCH_HOURS, CROSSMATCH_HOURS_MOST = 48, 72
# NBTC 8.19.7: a bag back after 30 minutes should not be used again. It allows more
# only with a proven cold chain, which this add-on cannot prove.
RETURN_MINUTES = 30
# NBTC 11.2 asks for the bedside check immediately before the transfusion. The source
# gives no number of minutes; this one is ours.
CHECK_WINDOW = timedelta(minutes=30)
# NBTC annexure 4, item 4: 90 days for men and 120 for women after whole blood.
DONATION_GAP_MEN, DONATION_GAP_OTHERS = timedelta(days=90), timedelta(days=120)
# The special rules for newborns (NBTC 8.14) are not built in, so warn. The source
# gives no age; this wide limit is ours.
VERY_YOUNG = timedelta(days=120)

# Kinds named in NIB, chapter on transfusion reactions.
REACTIONS = {
    "febrile": "Fever or chills",
    "allergic": "Allergy: rash or itching",
    "anaphylaxis": "Severe allergy (anaphylaxis)",
    "acute_haemolytic": "Red cells breaking down (acute haemolytic)",
    "delayed_haemolytic": "Red cells breaking down, days later",
    "trali": "Lung injury (TRALI)",
    "taco": "Too much fluid (TACO)",
    "septic": "Infection from the bag",
    "hypotensive": "Low blood pressure",
    "other": "Other or not known yet",
}
