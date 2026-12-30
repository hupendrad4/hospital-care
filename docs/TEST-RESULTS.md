# Test results, 28 December 2026

All patients are fictional. Screenshots are in `docs/screenshots/`.

## Full patient journey (Ravi Testpatient)
Registered by reception, everything after that done as `admin`: admit to a bed, lab order, sample, result, approval, prescription, pharmacy bill and payment, dispensing, surgery request, booking, four safety checklists, policy, claim, insurer payment, final payment, discharge, bed freed. Final account: 477 billed, 477 paid, 0 due.
Known error in this run: the test script picked dose "1-1-1/4", so 12 tablets were given instead of 15. This led to the dosage list fix below.

## Each role with its own login (Sita Testpatient)
| Login | What was done | Result |
| --- | --- | --- |
| care-reception | Register patient (through the server, not the screen) | Pass |
| care-doctor | Admit, prescribe, order lab test, request and book surgery, discharge, complete | Pass |
| care-nurse | Sign the preparation checklist | Pass |
| care-lab | Collect sample, enter and approve results | Pass |
| care-test-pharmacist | Bill, take payment, dispense 15 tablets; stock 114 to 99 | Pass |
| care-billing | Create and issue invoice | Pass |
| care-insurance | Add policy, create a draft claim (not submitted in this run) | Pass |
| care-accounts | Record a part payment | Pass |

## Refused as they should be
Double-booked surgeon, double-booked theatre, payment above the amount due, claim without documents, unexplained claim shortfall, lab results before a sample, surgery steps before their checklist.

## Fixed during testing
- Surgeon and anaesthetist could be the same person.
- Typing dose "1-1-1" listed "1-1-1/4" first. The exact match now comes first.
- No bed or surgery prices. Sample prices were added; the amounts are placeholders.

## Beds, added 28 December 2026
New "Beds" screen: categories with price and free count, every bed by ward, and a state for each one (Free, Occupied, Booked, Cleaning, Out of use). Only free beds can be pressed.

| Check, in the browser | Login | Result |
| --- | --- | --- |
| Book a bed ahead by name and phone; it turns yellow and cannot be pressed | care-reception | Pass |
| Two people book the same bed at the same moment: one gets it, one is told it is booked | care-reception, care-nurse | Pass |
| Admission form shows the same map; a patient can use only their own booking | care-doctor | Pass |
| First day's charge (6,500 rupees) added to the bill on admission | care-doctor | Pass |
| Move to another bed; the old one shows Cleaning until marked ready | care-nurse | Pass |
| Take a bed out of use with a reason, and put it back | care-nurse | Pass |
| "Discharged" releases the bed to Cleaning and cancels surgery not yet started | care-doctor | Pass |
| Can look at beds and prices but not book | care-billing | Pass |
| No access to the bed board | care-insurance | Pass |
| "Received" cannot be chosen for a claim document without a file | care-insurance | Pass |

Automatic tests: 182 of 182 pass for the four add-ons. In 453 of CARE's own bed, visit and billing tests, two tests fail; both failed before this work.
Tested by automatic tests only, not in the browser: closing a surgery without signed notes, and charges on later days of a stay.

How bed charges work: the first day is charged when the bed is given, then one day for each midnight the patient is still in a bed. The day of leaving is free. A job checks every hour (seen starting by itself at 19:05) and never charges a day twice. Nothing before the prices were set up is charged.

Bookings run until 10 in the morning of the last day. The bed then becomes free if nobody has come.

Fixed during this round:
- A one-night booking stopped holding the bed at midnight. It now lasts until 10 in the morning.
- The charge job first billed 12 stays that began earlier the same day, before the feature existed. Those charges were removed and the rule corrected.

## Surgery stock, reception admission and reports, added 28 December 2026

| Check, in the browser | Login | Result |
| --- | --- | --- |
| Use 2 meshes from the Theatre Store in a surgery: stock 12 to 10, 9,000 rupees charged | care-nurse | Pass |
| Ask for 13 when 12 are left: cannot be saved | care-nurse | Pass |
| Remove the item: stock back to 12, charge cancelled | care-nurse | Pass |
| Admit a new patient into a bed | care-reception | Pass |
| Admit a returning patient into a bed | care-reception | Pass |
| Discharge buttons are hidden, and the server refuses a discharge | care-reception | Pass |
| Reports: Hospital, Money and Stock, dates, Excel download, set a low level | care-admin | Pass |
| Reports show only the allowed parts: Accounts (Hospital, Money), Store (Stock) | care-accounts, care-store | Pass |
| Reports refused | care-nurse in the browser; care-billing, care-reception, care-lab, care-insurance through the server | Pass |

Report totals: 10 totals for 1 to 28 December matched separate SQL queries (`local/run/check_reports.py`).

Automatic tests: 209 of 209 pass for the five add-ons, including two surgeries using the last item at the same moment. In 573 of CARE's own tests for the parts touched, one fails (`test_change_account_reads_requested_items_in_bulk`); it failed before this work too.
Tested by automatic tests only: refusing to remove a surgery item that is already on a final bill.

How the reports count:
- Billed: final bills only, by bill date. Collected: payments less refunds, by payment date. Moving money between a patient's own accounts is not income.
- Unpaid, not billed yet, and beds in use are for this moment, not the chosen dates.
- A discharge is counted once, on the day the patient left.
- Stock: all batches of an item in one store count together; expired batches do not count.

Changes in CARE itself: a separate "may give a bed" check (`location.py`, `authorization/encounter.py`), the care team row hidden for people who cannot save it (`AdmissionForm.tsx`), and editing and discharge buttons hidden from people who may not update a visit (`EncounterProvider.tsx`).

Demo data added: a Theatre Store with 6 items and sample prices, a low level of 50 on bone screws, and the patient Meera Testpatient. The two admission tests left one day's bed charge on each test patient.

## Staff duty, added 28 December 2026

| Check, in the browser | Login | Result |
| --- | --- | --- |
| See own shifts, ask for leave | care-nurse | Pass |
| Give two shifts, publish them, approve leave and remove the clashing shift | care-duty | Pass |
| Look at the roster; no buttons to change it | care-reception | Pass |

Automatic tests: 240 of 240 pass for the six add-ons, including two managers giving one person a shift at the same moment.
Later also passed in the browser: copying a week, refusing and cancelling leave, ward minimums, adding and stopping a shift type.

## Attendance and pay, Kitchen, Ambulance and Accounts, added 28 December 2026

| Check, in the browser | Login | Result |
| --- | --- | --- |
| Correct a staff member's attendance, with a reason | care-duty | Pass |
| Look at a finished month; open and print a payslip | care-payroll, care-nurse | Pass (print position fixed) |
| Set a patient's diet; the kitchen marks the tray as prepared | care-nurse, care-kitchen | Pass |
| Change the diet after the tray is ready: red warning, cannot be delivered until corrected | care-nurse, care-kitchen | Pass |
| Print the meal list and tray labels | care-kitchen | Pass |
| Ambulance: new call, vehicle and driver, every step to the end, price from distance | care-ambulance | Pass |
| Ambulance: a busy vehicle is not free, a wrong odometer reading is refused | care-ambulance | Pass |
| Accounts: a 60,000 rupee bill waits for approval; the person who entered it cannot approve it | care-accounts | Pass |
| Accounts: approve that bill as a second person, then pay it | care-approver, care-accounts | Pass |
| Accounts: count the cash 10 rupees short; a reason is needed and a second person confirms | care-accounts, care-approver | Pass |
| Accounts: download the accountant's file | care-accounts | Pass |
| Accounts refused | care-reception | Pass |

Money received in Accounts and Collected in Reports are both 51,785 rupees for 1 to 28 December.

Tested by automatic tests only: making a month's pay final, opening it again, pay and ambulance downloads, visitor meals, nothing by mouth orders, adding an ambulance trip to a bill.
Opening a closed cash day again passed in the browser (care-admin).

Who can read what, checked through the server with 11 logins (`local/run/access.py`): people outside the ambulance desk and reception see only the kind, urgency, status and times of trips, no names, phones, addresses or reasons. Nurse, duty manager and reception are refused the monthly pay. Everyone sees only their own payslips. The meal list is only for kitchen and nurses. Donors are only for the blood bank.

## Blood bank, added 28 December 2026

| Check, in the browser | Login | Result |
| --- | --- | --- |
| Stock by group and kind, low stock warnings, requests, donors, report | care-blood | Pass |
| Give out a kept bag; typing another bag's number is stopped | care-blood | Pass |
| Bedside check with the wrong bag: "STOP", cannot be saved | care-nurse | Pass |
| Start is possible only after two different people checked; start and end | care-nurse, care-doctor | Pass |
| Enter the screening tests; the same person cannot confirm them | care-blood | Pass |
| Second person enters a different group: stopped. The right group: bag is ready | care-blood2 | Pass |
| Emergency box: locked until filled in. It was opened, nothing was given out | care-blood | Pass |
| Blood bank refused | care-reception | Pass |

All 64 combinations of bag and patient group for red cells, whole blood and plasma were also compared with a separate calculation: no difference.
Tested by automatic tests only: adding bags, confirming a patient's blood group, entering a cross-match, emergency release, reactions, returned bags, charges, downloads.
A qualified blood bank officer must approve the rules before real use.

All eleven add-ons together: 561 of 561 tests pass.
One earlier run of ten add-ons (458 tests) had 3 errors whose details were not kept. Six later full runs had none, so the cause is not known. `local/run/test.sh` now keeps its full output in `local/run/last-test.log`.

CARE's own tests for the parts touched: 590 run, 2 tests fail. The same 2 fail with none of our add-ons installed (our small changes inside CARE were still in). `test_change_account_reads_requested_items_in_bulk` fails only when CARE's change log (`AUDIT_LOG_ENABLED`) is on, because the log reads each item once more; it passes with all eleven add-ons when the log is off. `test_shared_category_refreshes_its_missing_parent_cache_once` fails in the large run only. `local/run/plain.sh` repeats this comparison.

## Server, SMS, UPI, languages (29 December 2026)

Tried on a complete copy of the real server with an empty database, over HTTPS. `local/run/server_journey.py` and `local/e2e/o12.mjs` repeat it.

| What | Result |
|---|---|
| Make the first hospital; a second one is refused | Pass |
| Whole visit: staff added, patient registered, booked, token, TV, document, bill, UPI payment, done | Pass, 0 problems on the final images |
| The server is lost: a new one is set up from the backup folder and `backup.env` alone | Old user name and password work, patient there, document opens |
| A patient who booked by phone, with no address: reception opens a visit, then adds the address | Pass. **Before this day it was not possible**: reception was refused, and the form asked for a second phone number |
| 8 people book one place at once | One succeeds. **Before this day two could**: a fault in CARE, now fixed |
| 8 receptions give one patient a token at once | One succeeds |
| Patient sign-in without SMS; the demo's fixed code and password | Refused |
| Documents without their signed link; list of pictures | Refused (the list was open, now closed) |
| Backup, restore into a test database, full restore after damaging every patient's name | All 8 patients back |
| A deleted document brought back from the backup | Pass |
| 14 sections in English and Marathi in the browser | All open; no address outside the server was called |
| UPI code read back from screen and from the printed bill, in three languages | Right amount. A blank code on paper was found and fixed |
| 18 sections in Marathi at three screen sizes | Nothing runs off the side |

Tests: 1,275 of 1,275 for the add-ons and the parts of CARE that were changed or that bills depend on. After the last small changes the accounts, insurance and roles add-ons were run again: 179 of 179. All of CARE's own, run before the last changes to patients and bookings: 3,130 run, 4 tests do not pass, none a fault in the app: two are named above; `test_password_reset_during_mfa...` passes with CARE's own test settings; `test_duplicates_are_consolidated...` undoes a database change that the bed and theatre add-ons rely on.

**Not tested: a real SMS, a real UPI payment, the images on a linux/amd64 server, an automatic HTTPS certificate, a copy of the backup to another place, many people at once.**

## Known gaps
- Hindi and Marathi cover the daily screens and all add-ons (2,564 of 6,943 texts of the main program). Setup screens, month names, messages from the server, and lists of medical codes stay English. Nobody who speaks them as a first language has checked the words; the medical and blood bank ones need a doctor or nurse.
- SMS go out in English, for booking, cancelling and the evening before. WhatsApp needs a person to press send.
- The plain UPI code on a bill does not tell the app when money arrives. "Pay online" does.
- Approved leave does not move a doctor's patient appointments. The person approving sees how many there are.
- Ward minimums count everyone together, not nurses and doctors separately.
- Reception can admit, but for a returning patient with an open bill only "System Default" can be chosen as the account. Someone with billing rights must change it.
- Older test claims made before the new rule still show "Received" with no file; they need a file before they can be sent again.
- Bed and surgery item prices are samples.
- An accountant must confirm the PF, ESI, professional tax and income tax rules before real pay.
- Accounts and GST make figures and files, but send no returns. Not included: tax the hospital pays for the supplier (reverse charge), a ready file for Tally, item codes on the printed bill. Closing the cash needs two people.
- The Ambulance Desk role can add any charge to a bill, because CARE has no narrower permission.
- Ambulance has no live map (GPS) and no link to 108 or 112.
- Blood bank: if the second person's group does not match, they can try again with another group; the wrong try is not kept.
- Blood bank has no newborn rules, only a warning. Demo bags expire and are not replaced.
- For a patient who booked by phone, reception must open a visit before the address can be added. After the visit is closed only someone with more rights can change it.
- When several people book with one doctor, or register patients, in the same instant, some see "try again". Nothing is lost or doubled.
- Left in the demo hospital from testing: the made-up UPI ID `demo.hospital@example`, patients named "Asha Demo Check", an open visit of "Sunita Demo Uma", 64 unpublished shifts for 4 to 9 January, expense E-10, the ambulance trip of "Test Caller 5864", one attendance correction, Maya Das's diet, Suresh Balan's transfusion.
- Not included: India's ABDM health ID link (see `ABDM-PLAN.md`).

## Error messages (29 December 2026)

Each failure was caused on purpose in the browser (`local/e2e/o16.mjs`, `o17.mjs`, `o18.mjs`).

| What goes wrong | What the person sees |
|---|---|
| Wrong or old link | "Page not found", with Go back and Go to home page. English, Hindi, Marathi, and phone size |
| Record missing or not allowed | "Record not found". Before, a visit, an appointment and a request to another hospital showed "Loading" for ever, and a missing patient opened an empty edit form |
| No internet | "Cannot reach the hospital server. Check the internet or Wi-Fi, then try again." |
| Server fault, or server restarting | Says so, and what to do. Never the raw error |
| One page breaks | That page says so; the menu still works. Before, every page stayed broken until a reload |
| The whole screen breaks | The same plain page. Before, raw programmer text |

The wording is in one place: `care_fe/src/Utils/request/errorText.ts`. Add-ons use it too.
Messages the server writes for one special case (for example why a bed cannot be booked) are still in English.

## Salary, accounts, GST, online payment, insurance requests (29 December 2026)

| Checked in the browser | Result |
|---|---|
| Pay with PF, ESI, professional tax and income tax, up to the payslip and the files for the offices (`p1.mjs`) | Works |
| Full accounts: profit, what we own and owe, all accounts. Debit and credit are the same in total (`g1.mjs`, `g6.mjs`) | Works |
| GST of a month and tax on prices; a taxed sale of Rs 7,600 splits into 7,238.10 + 180.95 + 180.95 | Works |
| A patient pays a bill on the phone; it is recorded on the bill by itself (`g2.mjs`) | Works, **against a stand-in for Cashfree** |
| The desk shows a code to pay online, and the page changes when paid (`g5.mjs`) | Works, **against the same stand-in** |
| A patient sends the insurance card; the desk opens it, accepts it as a new policy and answers (`g3.mjs`, `g4.mjs`) | Works |
| The text for the insurer is written out (`g4.mjs text`) | Works. Staff send it by hand |

**Not tested: the real Cashfree, real money, sending to any insurer.** The rates come from public pages, not from an accountant.

| Checked on a fresh copy of the real server | Result |
|---|---|
| The whole visit again, with GST, accounts, insurance requests and the patient's own bills (`local/run/server_journey.py`) | No problems |
| Without Cashfree keys, paying online stays off | Pass |
| Another patient cannot see, open or pay a bill, or see the insurance | Pass |
| The first bill of a new hospital is numbered `INV/26/1`. Before, bills had no number | Fixed |
| 14 sections in English and Marathi | All open |

Also found and fixed: an admitted patient paid 5% less for a medicine priced with the tax inside; the printed bill had no GSTIN on one of its two pages; every bill was headed "Tax Invoice", also without tax.

| Also checked on the demo | Result |
|---|---|
| A payment is recorded when the patient closes the phone after paying: the timer asks every two minutes | Pass, against the stand-in |
| A bill on an open insurance claim shows "With the insurance company" and no pay button (`g10.mjs`) | Pass |

Left in the demo from this: a made-up GSTIN and tax settings, bills INV/26/215 and INV/26/216, one claim and one approval draft, two test insurance requests with their policies, three pretend online payments.

## Parts switched on and off per customer (29 and 30 December 2026)

| Check, in the browser | Login | Result |
|---|---|---|
| Two customers side by side: the hospital with its wards, the clinic with six tiles and no bed, ward or surgery | `admin`, `clinic` | Works |
| Theatre switched off in the panel: the hospital's server followed at the next minute, the open theatre page turned into "not switched on", the clinic did not change | `provider` | Works |
| Theatre switched on again: the waiting case was still there | `provider` | Works |
| The hospital's administrator sees the package, cannot switch, and asks for a part; the panel shows it | `admin` | Works |
| Clinic: register a patient, give a token, call the patient, open the visit | `clinic` | Works |
| Plan page on a phone in English, Hindi and Marathi (`g11.mjs`) | `admin` | Works |

| Check, by program | Result |
|---|---|
| All 254 addresses of the add-ons on the clinic: every part that is off refuses, except the two left open for money on its way (`local/clinic_demo.py`) | Pass |
| A clinic visit from registration to a paid bill; admission is refused (`local/clinic_demo.py --visit`) | Pass |
| Panel off and the clinic restarted: its parts stay as they were | Pass |
| Tests of the switches, of the panel | 23 and 10 pass |

| Fresh practice server: a hospital connected with `./hospital.sh connect` got the clinic package, then followed a change to the big package by itself, over https | Pass |
| The panel's backup puts back a changed hospital, with the same signing key | Pass |
| The whole visit on a fresh server (`local/run/server_journey.py`) | No problems |

Found and fixed on the practice server: on a slow computer the first backup ran while the database was still being made, and both failed; a first start had only 10 minutes and now has 30; `connect` blamed the code when the hospital was not running. In both demos the health checks piled up and slowed the computer.

Found and fixed: the visit page of a clinic still offered location, discharge and dispensing; the panel redrew itself every 5 seconds and could swallow a click; package names were not translated.

**Open:** 5 of CARE's own tests fail since `care/care/security/authorization/patient.py` was changed on 29 December at 16:37. Staff can now open a patient's record after the visit is completed; the tests expect a refusal. The owner must decide which is right.
