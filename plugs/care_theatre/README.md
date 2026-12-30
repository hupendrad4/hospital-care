# CARE Theatre

An operating theatre plugin for [CARE](https://github.com/ohcnetwork/care):
bookings by room, a checklist gate before each step, signed operation and
anaesthesia notes, implants and consumables, an audit trail, and a charge item
for billing.

> **Not clinically validated.** This is a first version for development and
> evaluation. The checklist wording is original and no clinical body has reviewed
> it. Do not use it for patient care until your hospital has reviewed the wording
> and workflow, and tested it under its own clinical safety process.

## How a case moves

| From | To | Needs |
| --- | --- | --- |
| requested | scheduled | a room and times (the `schedule` action) |
| scheduled | ready | *Preparation for theatre* signed |
| ready | anaesthesia | *Before anaesthesia* signed |
| anaesthesia | in_progress | *Before incision* signed |
| in_progress | completed | *Before leaving theatre* signed |
| scheduled | requested | a reason; frees the slot |
| ready | scheduled | a reason; voids the sign-offs |
| any before in_progress | cancelled | a reason |

The server enforces all of this. Also:

- PostgreSQL exclusion constraints stop overlapping bookings of a room or a
  surgeon, even for simultaneous requests. The surgeon rule spans facilities.
- Only one patient can be under anaesthesia or in surgery in a room at a time.
- Rebooking, or changing the operation, side or surgeon, voids the preparation
  sign-off. Once the patient is ready, only the anaesthetist and team can change.
- Critical checklist items must be confirmed. Others can be marked not done,
  with an explanation, or not applicable.
- A signed note cannot be edited. A correction is a separate, signed amendment.

## Install for local development

These steps assume this layout, and Docker running:

```text
hospital-care/
  care/
  care_fe/
  plugs/care_theatre/
```

### Backend

From `hospital-care/care`:

```bash
docker compose -f docker-compose.yaml -f docker-compose.local.yaml \
  -f ../plugs/care_theatre/docker-compose.theatre.yaml up -d --wait
```

The override mounts `backend/` into the `backend` and `celery` containers, puts
it on `PYTHONPATH` and lists it in `ADDITIONAL_PLUGS`. CARE's celery container
then runs the migrations and `sync_permissions_roles` as it starts. To run them
yourself:

```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py sync_permissions_roles
```

Use the same three `-f` files whenever you recreate these containers. Plain
`make up` recreates them without the plugin.

**With `care_insurance` too.** `ADDITIONAL_PLUGS` and `PYTHONPATH` each hold one
value, so the last override file wins and would switch the other plugin off. Set
the combined values and put this plugin's file last:

```bash
export PLUGS_DIR="$(cd ../plugs && pwd)"
export CARE_PLUGS='[{"name":"care_theatre","package_name":"/plugs/care_theatre/backend","version":""},{"name":"care_insurance","package_name":"/plugs/care_insurance/backend","version":""}]'
export CARE_PLUGS_PYTHONPATH=/plugs/care_theatre/backend/src:/plugs/care_insurance/backend/src
docker compose -f docker-compose.yaml -f docker-compose.local.yaml \
  -f ../plugs/care_insurance/compose.example.yaml \
  -f ../plugs/care_theatre/docker-compose.theatre.yaml up -d --wait
```

**In an image.** Copy `backend/` into the build context and set the
`ADDITIONAL_PLUGS` build argument with `package_name` as that path. CARE's
`install_plugins.py` installs it with pip.

### Demo data

After `make load-fixtures`:

```bash
docker compose exec backend python manage.py load_theatre_demo
```

This adds two theatres and six cases marked `[DEMO]` to OHC General Hospital.
Use `--facility <id>` for another facility. Running it again adds nothing. It
refuses to run when `DEBUG` is off.

### Frontend

```bash
cd plugs/care_theatre/frontend
npm ci
npm run build
npm run preview      # http://localhost:4181
```

Add this to `care_fe/.env.local`, separating several plugins with commas, and
restart CARE's frontend:

```bash
REACT_ENABLED_APPS="care/care_theatre_fe@localhost:4181/assets/remoteEntry.js"
```

**Theatre** appears in the facility sidebar and as a tab on each encounter.

1. As a facility administrator, open **Theatre** > **Set up theatres** and add a
   CARE location.
2. Open a patient's encounter > **Theatre** > **Request surgery**.
3. Open the case and choose **Book theatre**.

For a deployment, serve `dist/` from CARE's own origin, for example
`care/care_theatre_fe@/plugs/care_theatre_fe/assets/remoteEntry.js`.

## Permissions

`sync_permissions_roles` gives CARE's built-in roles these permissions:

| Permission | Roles |
| --- | --- |
| `can_read_theatre_schedule` | Admin, Facility Admin, Administrator, Doctor, Nurse, Staff |
| `can_write_theatre_case` | Admin, Facility Admin, Doctor, Nurse |
| `can_progress_theatre_case` | Admin, Facility Admin, Doctor, Nurse |
| `can_sign_theatre_checklist` | Doctor, Nurse |
| `can_write_theatre_note` | Doctor |
| `can_manage_theatre_room` | Admin, Facility Admin |

Anyone who can read the schedule sees patient names, operations and times.
Opening a case also needs access to that encounter's clinical data, or being
named on the case. Requesting surgery needs clinical write access to an open
encounter. Billing uses CARE's `can_create_charge_item`.

## API

Under `/api/care_theatre/facility/{facility_id}/`:

| Method | Path | Use |
| --- | --- | --- |
| GET | `config/` | Your permissions and the checklist wording |
| GET | `clinicians/` | People who can be surgeon or anaesthetist |
| GET, POST | `rooms/` | List theatres; add one from `location` |
| GET, PUT | `rooms/{id}/` | Set `is_active` |
| GET, POST | `cases/` | List or request surgery |
| GET, PUT | `cases/{id}/` | Full record; edit the plan and team. Needs the `modified_date` you read |
| POST | `cases/{id}/schedule/` | `room`, `scheduled_start`, `scheduled_end` |
| POST | `cases/{id}/transition/` | `status`, `reason`, `occurred_at` |
| POST | `cases/{id}/checklists/` | Sign a `stage` with `responses` |
| POST | `cases/{id}/charge/` | `charge_item_definition` slug, `quantity` |
| POST | `cases/{id}/notes/` | Start an operation or anaesthesia note |
| PUT | `cases/{id}/notes/{id}/` | Edit a draft; needs its `revision` |
| POST | `cases/{id}/notes/{id}/sign/` | Sign that `revision` |
| POST | `cases/{id}/notes/{id}/amend/` | `reason` and corrected `content` |
| POST | `cases/{id}/items/` | Record an implant or consumable |
| POST | `cases/{id}/items/{id}/void/` | Remove it, with a `reason` |

`cases/` filters: `status`, `priority`, `room`, `surgeon`, `encounter`,
`patient`, and `window_start` with `window_end` for cases overlapping a period.
A clash or a step taken out of order returns 409.

## Known gaps

- Recording an item does not reduce CARE's stock.
- There is one charge item per case. Implants and consumables are not billed
  separately. CARE's charge item has no "surgery" resource type, so the link is
  stored on the case and the charge item does not point back to it.
- A case does not create a CARE Procedure or service request.
- Anaesthetist and team clashes are not checked, and there is no cleaning time
  between cases.
- The screens record the time of the click as the actual start or end. An
  earlier time can only be given through the API (`occurred_at`).
- Nothing stops a case being started on a different day from its booking.
- An overrunning case does not move later bookings, but the next one cannot
  start in that room until it ends.
- Signing uses the logged-in session. It is not a digital signature and does not
  ask for the password again.
- Signed notes and audit events are protected in the API and models. Someone with
  direct database access can still change them.
- Procedure codes can be stored through the API but not entered in the screens.
- The screens are in English; `npm run i18n` collects the text for translation.

## Tests

Tests need PostgreSQL and Redis. In a CARE container with the plugin installed:

```bash
python manage.py test care_theatre --settings=care_theatre.test_settings
```

Frontend: `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`.

## License

MIT, see [LICENSE](LICENSE). The frontend reuses MIT-licensed CARE components;
see [frontend/NOTICE](frontend/NOTICE).
