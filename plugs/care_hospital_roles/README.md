# Hospital roles for CARE

Adds these job-specific roles. CARE's own roles are not changed.

| Role | Does | Cannot | Give it in |
|---|---|---|---|
| Receptionist | Registers and admits patients, gives a first bed, books, runs queues, takes ambulance calls. Sees what a patient owes | See clinical data, take payments, move or discharge patients | Top level, or the departments of the doctors they book for |
| Billing | Bills, patient payments | See clinical data, do insurance work | Top level |
| Insurance Desk | Prepares claims, records the insurer's decision | Record money received | Top level |
| Accounts | Records money from insurers, enters expenses, counts the cash. Sees the hospital and money reports | Prepare claims, record decisions | Top level |
| Lab Technician | Collects samples, enters and approves reports | Order tests, close orders, see bills | Laboratory |
| Store Manager | Requests and receives stock, adds batches. Sees the stock report and sets low levels | See clinical data or bills | Top level |
| Duty Manager | Plans the duty roster, decides leave, marks attendance, sets shift times and ward minimums | See clinical data or bills, decide their own leave | Any department, such as a Nursing Office. For a head nurse, a second department next to their Nurse role |
| Payroll Officer | Sets salaries, makes monthly pay final, records payments | See clinical data, bills or reasons for leave, mark attendance, change their own pay | Top level |
| Kitchen Staff | Sees the meal list, marks meals | Change diets, see any other clinical data | Kitchen |
| Ambulance Desk | Takes ambulance calls, sends vehicles, adds a trip to the bill | See clinical data, take payments | Top level |
| Accounts Approver | Approves large expenses, confirms the cash count | Enter expenses, see clinical data | Top level |
| Blood Bank Technician | Receives, tests, matches and gives out blood | Confirm their own work, ask for blood | Laboratory |

"Top level" is the hospital's root department, called Administration in the demo. The department
matters: CARE hides doctors' bookings, payment locations and new batches from people placed lower.

The permissions are in `backend/src/care_hospital_roles/roles.py`.

## Commands

    python manage.py apply_hospital_roles          # create or repair the roles, safe to repeat
    python manage.py apply_hospital_roles --reset  # also remove permissions added in the app
    python manage.py load_hospital_roles_demo      # local only: one demo login per role

Run `apply_hospital_roles` after installing and after each upgrade, once `sync_permissions_roles`
has finished. Needs the `care_insurance`, `care_beds`, `care_reports`, `care_shifts`, `care_payroll`, `care_kitchen`, `care_ambulance`, `care_books` and `care_bloodbank` plugs, which own some of the permissions.

## Tests

    DJANGO_SETTINGS_MODULE=care_hospital_roles.test_settings python manage.py test care_hospital_roles

## Limits that come from CARE

- One role per person at the top level. For someone doing two jobs, create a combined role in
  Admin > Roles. Adding a role to someone who still has Staff takes nothing away from them.
- CARE has one permission for recording any payment. Billing and Accounts can both take patient
  payments and issue refunds, and Billing can record a payment marked as from an insurer.
- A receptionist cannot reopen a patient's full record to correct it, because CARE ties that to
  clinical data. `PATIENT_GLOBAL_EDIT_ACCESS_ENABLED` lifts this, but then every signed-in user
  can open any patient's basic details.
- Any signed-in user can find a patient by phone number and open their basic details (name, address,
  date of birth, blood group). CARE has no permission for this, so no role can prevent it.
- A lab technician cannot press "Mark as Complete" on an order. CARE has one permission for closing
  and placing orders, so a doctor or nurse closes it.
- Insurance Desk and Accounts can read the diagnosis and procedure written on a pre-authorisation.
- CARE shows red "Access Denied" messages on the lab order page and the receptionist's appointment
  page, because it also asks for charges those roles cannot see. The work itself is not affected.
- `AUDIT_LOG_ENABLED` records changes, not views, and writes patient names and addresses as text.
  It goes to the container's output, which is lost when the container is recreated.
