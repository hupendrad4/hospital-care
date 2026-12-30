# CARE Insurance

Insurance and TPA (third-party administrator) records for [CARE](https://github.com/ohcnetwork/care):
payers, patient policies, pre-authorisations, claims, deductions and settlements.

**It does not connect to any insurer, TPA or NHCX.** Staff send requests through the payer's own
portal or email, then record in CARE what was sent and what came back.

- `backend/`: Django app `care_insurance`. It adds no Python packages.
- `frontend/`: a Module Federation app for `care_fe`.

## How it works

1. **Payers**: add the insurers, TPAs, government schemes and companies that pay for patients.
2. **Policy**: on the patient's page choose **Insurance** and add the policy.
3. **Pre-authorisation**: on the encounter's **Insurance** tab, draft a request. After sending it
   to the payer, mark it as submitted and record the reply. "Request more" drafts an enhancement.
4. **Claim**: once the CARE invoice is issued, create a claim from the patient's Insurance page.
   Clear the document checklist, send the claim to the payer, then mark it as submitted.
5. **Decision**: record the approved amount per invoice and a deduction for every rupee refused.
6. **Settlement**: record money received. CARE also gets an insurer payment against the invoice.

The server refuses invalid status changes, a second active claim on an invoice, claims above an
invoice's unpaid amount and settlements above the approved amount. Submitted figures cannot be
edited; each submission is kept as a numbered version and every action is in the history.

## Install the backend (local development)

Paths below assume `care` and `plugs/care_insurance` share a parent folder. In that folder:

```sh
export PLUGS_DIR="$PWD/plugs"
docker compose --project-directory care \
  -f care/docker-compose.yaml -f care/docker-compose.local.yaml \
  -f plugs/care_insurance/compose.example.yaml up -d --wait
```

If you already pass other `-f` files, keep them and add the last one at the end. The celery
container then applies the migration and adds the permissions to CARE's roles. To do it by hand:

```sh
docker exec care-celery-1 python manage.py migrate care_insurance
docker exec care-celery-1 python manage.py sync_permissions_roles
```

**With other plugins:** `ADDITIONAL_PLUGS` is a single list, so two override files that both set it
overwrite each other. Use one file with every plugin. For example, with `care_theatre`:

```yaml
ADDITIONAL_PLUGS: '[{"name":"care_insurance","package_name":"/plugs/care_insurance/backend","version":""},{"name":"care_theatre","package_name":"/plugs/care_theatre/backend","version":""}]'
PYTHONPATH: /plugs/care_insurance/backend/src:/plugs/care_theatre/backend/src
```

Mount both folders too.

**Built images:** copy `backend/` into the image and list it in `ADDITIONAL_PLUGS` at build time as
well as run time. Keep `"version": ""`, or CARE adds `@main` to the path. This route is untested.

### Demo data

After CARE's `load_fixtures`:

```sh
docker exec care-backend-1 python manage.py load_insurance_demo
```

It adds clearly fictional payers, policies, pre-authorisations and claims at the facility with the
most issued invoices (or `--facility <id>`). It needs `DEBUG` on and does nothing the second time.

## Install the frontend (local development)

Needs Node 24 or later.

```sh
cd plugs/care_insurance/frontend
npm ci
npm run build
npm run preview        # http://localhost:4182
```

In `care_fe/.env.local`, then restart `care_fe`:

```sh
REACT_ENABLED_APPS="local/care_insurance_fe@localhost:4182/assets/remoteEntry.js"
```

Separate several apps with commas. For production, serve `dist/` from the same site as CARE.

## Permissions

| Permission | Allows | Roles by default |
| --- | --- | --- |
| `can_read_insurance` | See everything here | Facility Admin, Admin, Staff, Administrator, Doctor |
| `can_write_insurance` | Policies, drafts, submissions, documents, cancellations | Facility Admin, Admin, Staff |
| `can_decide_insurance` | Record queries, approvals and rejections | Facility Admin, Admin, Staff |
| `can_settle_insurance` | Record and reverse settlements | Facility Admin, Admin, Staff |
| `can_manage_insurance_payer` | Add and edit payers | Facility Admin, Admin |

`can_read_insurance` covers the whole facility, like a billing desk: holders see patient names,
diagnoses and amounts on every insurance record there, even for patients whose chart CARE hides from
them. Remove the permission from a role in CARE if that is too wide.

CARE's own permissions still apply: reading invoices to create a claim, writing payments to settle,
and cancelling payments to reverse a settlement.

## API

Base: `/api/care_insurance/facility/{facility_id}/`

| Path | Methods |
| --- | --- |
| `config/` | GET: what the signed-in user may do |
| `payer/`, `payer/{id}/` | GET, POST, PATCH |
| `policy/`, `policy/{id}/` | GET, POST, PATCH |
| `preauthorization/`, `preauthorization/{id}/` | GET, POST, PATCH (drafts only) |
| `preauthorization/{id}/{action}/` | POST: `submit`, `query`, `respond`, `approve`, `reject`, `cancel`, `enhance` |
| `claim/`, `claim/{id}/` | GET, POST, PATCH (drafts only) |
| `claim/{id}/{action}/` | POST: `submit`, `query`, `respond`, `approve`, `reject`, `resubmit`, `revise_decision`, `settle`, `reverse_settlement`, `cancel`, `add_document`, `update_document` |
| `claim/eligible_invoices/?patient=` | GET |
| `claim/summary/` | GET: totals by status and ageing |

Lists take `limit`, `offset`, `ordering`, `search_text`, and filters such as `status` (comma-separated),
`patient`, `payer` and `ageing` (`0-30`, `31-60`, `61-90`, `90+`). Amounts are decimal strings. A 423 answer means someone else is changing the same account; retry.

## Money and CARE billing

- A settlement creates one CARE payment (payment reconciliation) per invoice, issued by "insurer",
  through CARE's own payment code. Reversing it marks that payment as entered in error.
- If the invoice no longer has enough unpaid, the settlement is refused, so money is not counted twice.
  Record it without posting to CARE only when CARE already holds the payment; a note is required.
- While a claim is active, CARE cannot cancel its invoice. A payment made by a settlement can only be
  changed by reversing the settlement.

## Known limits

- No connection to insurers, TPAs or NHCX, and no claim form printing.
- Tax deducted by the payer (TDS) is not modelled. Record the gross amount.
- Money the hospital writes off is recorded on the claim but does not change the invoice. Add a
  discount or credit note in CARE.
- Advances paid to an account without choosing an invoice are not subtracted from what can be claimed.
- CARE has no file type for claims, so checklist files are stored with the patient's files and follow
  those permissions.
- Going over the sum insured shows a warning. It does not block the request.
- History and submissions are protected in the application, not by database triggers.

## Tests

In a CARE container with this plugin mounted and on `PYTHONPATH`:

```sh
DJANGO_SETTINGS_MODULE=care_insurance.test_settings python manage.py test care_insurance
```

Frontend: `npm run lint`, `npm test`, `npm run build`.

## Licence

MIT. The frontend includes MIT-licensed CARE UI components; see `frontend/NOTICE`.
