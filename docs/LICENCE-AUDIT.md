# Licence, copyright and trademark audit

Date: 28 December 2026. Assumed country: India.

**This is not legal advice.** It is a technical review of files and published terms. No audit can show zero risk. Before you sell this, have an Indian IP lawyer check the "Sell" column below.

"Upstream" means the original code: care `fdba830`, care_fe `db2dfd2`, care_imaging `1049513`, care_odoo_be `fb6d296`. `care_fe` was being rebranded by someone else during this audit, so its state may have moved on. Section 2 says what was already fixed when checked.

## 1. Verdict

- **Using it inside your own hospital: yes, after setup changes.** All four repositories are MIT licensed. First, stop it contacting other people's servers (section 3) and get the free SNOMED CT licence (section 5).
- **Customising it: yes.** MIT allows it. Your changes can stay private.
- **Selling it as closed source: yes for the main code, but not as it ships today.** Clear these first:
  1. Remove the CARE, Open Healthcare Network (OHC) and Digital Public Goods branding.
  2. Keep the MIT notices and include the licence texts of the bundled packages.
  3. Get a SNOMED CT licence and sublicense each customer.
  4. Replace the `silo` storage server and Redis 8, or meet their licence terms.
  5. If you use imaging, keep Orthanc as a separate, unmodified program and meet its terms.

I found no AGPL, SSPL or commercial-only package among the listed Python and npm dependencies of the main application. The strong-copyleft items are separate programs that run beside it.

## 2. Item table

"Sell" means giving a copy to a customer. If you only host it and customers use a browser, you distribute much less: mainly the web frontend.

| Item | Licence | Use internally | Sell | Action |
|---|---|---|---|---|
| care, care_fe, care_imaging, care_odoo_be | MIT (`LICENSE` in each) | Yes | Yes | Keep every copyright line. The names and years differ, so keep all four. |
| Our add-ons in `plugs/` (`care_beds`, `care_theatre`, `care_insurance`, `care_reports`, `care_shifts` and others) | MIT (`LICENSE` in each); they include CARE UI code, also MIT | Yes | Yes | Keep `LICENSE`, `frontend/NOTICE` and `frontend/CARE-UI-LICENSE` in each. They add no Python packages. |
| CARE UI and shadcn code inside care_imaging | MIT (`frontend/CARE-UI-LICENSE`, `frontend/NOTICE`) | Yes | Yes | Keep both files. |
| Most Python and npm packages | MIT, BSD, ISC, Apache-2.0 and similar | Yes | Yes | Include the licence texts. List: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). |
| `psycopg`, `psycopg-c` | LGPL-3.0 | Yes | Yes, with conditions | Do not modify. Include the licence, offer its source, and let customers replace it. |
| `pycountry` | LGPL-2.1 | Yes | Yes, with conditions | As above. |
| `care_fe/public/data/user-languages.json` | LGPL-2.1 (from pycountry) | Yes | Yes, with conditions | Sent to every browser, so this applies to hosted use too. Keep `user-languages.LICENSE.txt` beside it. |
| `pyphen` | GPL-2+, LGPL-2+ or MPL-1.1 | Yes | Yes | Record that you choose LGPL or MPL. |
| `text-unidecode` | Artistic or GPL | Yes | Yes | Record that you choose Artistic. |
| `certifi`, `pywebpush`, `py-vapid`, `lightningcss` | MPL-2.0 | Yes | Yes | If you edit their files, publish those files. |
| `dompurify` | MPL-2.0 or Apache-2.0 | Yes | Yes | Choose Apache-2.0. |
| `python-magic` | MIT; comes from OHC's own GitHub build | Yes | Yes | Also include the notice of the bundled libmagic (not verified). |
| npm `format` 0.2.2 | Missing in the lock file; registry says MIT | Yes | Yes | None. |
| `silo` storage server, `care/docker-compose.yaml:39` | AGPL-3.0-or-later; a MinIO fork | Yes, unmodified | Conditions | Include licence, notices and matching source, or replace it (below). |
| `redis:8-alpine`, `care/docker-compose.yaml:25`; also `docker-compose.coolify.yaml:53` | Your choice of RSALv2, SSPLv1 or AGPLv3 | Yes, unmodified | Conditions | Meet the terms of the one you choose, or use Valkey. |
| `postgres:17-alpine` | PostgreSQL licence (permissive) | Yes | Yes | Include the notice. |
| Linux base images (`python:3.13-slim-bookworm`, `nginx`, `node`, alpine) and packages such as gettext, wget, gnupg, pango | Mixed, including GPL and LGPL | Yes | Conditions | Handing over a Docker image distributes these too. Provide licence texts and a way to get source. |
| Orthanc, `care_imaging/edge/deploy/compose.yaml` | Server GPL-3+; several plugins AGPL-3+ | Yes, unmodified | Conditions | Talk to it only over its network interface. Do not write closed plugins for it. |
| OHIF image viewer, downloaded by `care_imaging/viewer/upstream-build/build.sh` | MIT | Yes | Yes | Its roughly 1,400 locked packages were **not** audited. Scan before selling imaging. |
| Odoo (only if you use care_odoo_be) | Community is LGPL-3. Enterprise is commercial. | Yes | Conditions | care_odoo_be is only a connector. Check any Odoo add-on separately. |
| Figtree, Geist and Libre Barcode fonts | SIL OFL 1.1 | Yes | Yes | Keep the `OFL-*.txt` files. Do not sell the fonts on their own. |
| Unicons, `care_fe/src/CAREUI/icons/UniconPaths.json` | IconScout Simple License | Yes | Probably | It forbids adding different terms. Exclude the icons from your closed licence, or switch to `lucide`, which is already used. |

### Running versus distributing

- **Running unmodified `silo`, Redis or Orthanc yourself:** no duty to publish your own code.
- **Modifying an AGPL program and letting people use it over a network:** you must offer them your modified source.
- **Giving customers a copy:** you must pass on the licence, notices and matching source, even if you changed nothing.
- **Your own code:** my judgement is that it stays separate, because it talks to these programs over a network. The Orthanc project says the same about its own software.

### Permissive replacements

| Now | Replacement | Note |
|---|---|---|
| Redis 8 | [Valkey](https://github.com/valkey-io/valkey), BSD-3-Clause | Close to a drop-in. Not tested here. Start with an empty data volume. |
| `silo` | [SeaweedFS](https://github.com/seaweedfs/seaweedfs) or [RustFS](https://github.com/rustfs/rustfs), both Apache-2.0; or a cloud S3 service | Not a drop-in: `care/docker/minio/entrypoint.sh` runs `silo server`. Test uploads and backups. |

Garage is another S3 server, but it is also AGPL. The original MinIO repository is AGPL and archived.

No compose files were changed.

## 3. External calls: fix before entering real patient data

These are privacy problems more than copyright ones, and they are the most urgent.

| What | Where | What leaves | Action |
|---|---|---|---|
| **Main API address** | `care_fe/.env`: `REACT_CARE_API_URL=https://careapi.ohc.network` | **Logins and all patient data**, if you build without an override | Set your own address in every build. |
| **Medical code search** | `care/config/settings/base.py:764`: `SNOWSTORM_DEPLOYMENT_URL`, default `http://165.22.211.144/fhir` | What staff type when searching diagnoses, medicines and tests, plus codes. **Not encrypted.** The code adds no patient name or ID. | Run your own server and set the variable. |
| Sentry error reports | `care_fe/care.config.ts`: built-in upstream address, active in production builds | Error details, web addresses, browser data | Upstream ignores a blank `REACT_SENTRY_DSN`. The working copy now has the default removed. Keep that change. |
| Place search | `care_fe/src/components/Common/GeoLocationPicker.tsx:24` (hardcoded) | Facility location searches | Remove or self-host. It searches as you type, which [OpenStreetMap's policy](https://operations.osmfoundation.org/policies/nominatim/) forbids. |
| App store | `REACT_APP_STORE_API_URL` in `care_fe/.env` | Request to OHC. Installed apps run code in users' browsers. | Set it blank; that turns it off. |
| Licence page | `REACT_SBOM_BASE_URL` | Request to OHC | Set your own address. Blank falls back to OHC. |
| reCAPTCHA | `REACT_RECAPTCHA_SITE_KEY` in `care_fe/.env` (OHC's key); `care/care/templates/base.html`; `care/config/ratelimit.py` | Browser data to Google | Blank it, or use your own key with `GOOGLE_RECAPTCHA_SECRET_KEY`. Remove the script from `base.html`. |
| Style sheet | `care/care/templates/base.html` (unpkg.com) | Visitor address | Host the file yourself. |
| Report logo | `care/data/template_fixtures.json` (raw.githubusercontent.com) | Request to GitHub when a report is made | Use your own logo. |
| Allowed image hosts | `care_fe/vite.config.mts`, `care_fe/nginx/nginx.conf` | Nothing by itself; lists OHC and "10bedicu" storage | Set `REACT_CDN_URLS` and edit both files. |
| Backend Sentry | `SENTRY_DSN` | Nothing by default | None. |
| SMS and email | `SMS_BACKEND` (Amazon SNS outside local mode), `EMAIL_HOST` | Phone numbers, login codes | Use a provider you have a contract with. |

`care_fe/.env.local` now overrides several of these for local use. Git ignores that file, so **a fresh clone or a build server goes back to the OHC addresses in `.env`.** Change `.env` or set the variables in the build.

The terminology address belongs to DigitalOcean's range. I could not confirm who runs the server, or whether you may use it.

## 4. Trademarks and branding

The MIT licence covers code, not names or logos. Assume CARE, OHC and Digital Public Goods marks are not yours to use. I did not search the Indian trademark register.

You may state the fact "based on CARE by Open Healthcare Network, MIT licence". Do not suggest they endorse you.

**Variables to set:** `REACT_APP_TITLE`, `REACT_APP_META_DESCRIPTION`, `REACT_APP_COVER_IMAGE`, `REACT_PUBLIC_URL`, `REACT_MAIN_LOGO`, `REACT_CUSTOM_LOGO_ALT`, `EMAIL_FROM`, `DJANGO_EMAIL_SUBJECT_PREFIX`, `OTP_SMS_LOGIN_CONTENT`, `OTP_SMS_RESET_PASSWORD_CONTENT`. Upstream also has `REACT_OHCN_URL`.

The default `REACT_APP_META_DESCRIPTION` claims recognition by the United Nations. Your product must not make that claim.

**Variables are not enough. These files hold the branding directly:**

- Frontend images: `care_fe/public/images/care_*.svg`, `ohc_logo_light.svg`, `icons/*`, and `care_fe/public/favicon.ico`.
- Frontend code using them: `AuthLayout.tsx`, `AuthCard.tsx`, `app-sidebar.tsx`, `sidebar-toggle.tsx`, `PatientPhoneHeader.tsx`, `PatientShell.tsx`, `TokenCard.tsx`, `PrintableQRCodeArea.tsx`, `ServiceRequestSpecimenWorkflow.tsx`, `MultiQRCodePrintSheet.tsx`.
- Frontend text: `care_fe/public/locale/*.json`, `index.html`, and the app manifest in `vite.config.mts`.
- Backend pages: `care/care/templates/base.html`, `templates/pages/home.html`, `templates/email/*`, and `templates/sms/otp_sms.txt`, which says "Kerala Care Login" and could look like a government service.
- Backend images: `care/care/static/images/logos/*` (including `dpg-logo.svg`) and `images/favicons/favicon.ico`.
- Backend data: `care/care/contrib/sites/migrations/0003_set_site_domain_and_name.py` sets the site to `ohc.network`. Change the site record in the database, not the old migration.
- Demo hospitals named "OHC ...": `care/care/fixtures/scripts/profiles.py`.
- Image viewer title: `care_imaging/viewer/upstream-build/index.html`.

When checked, the working copy of `care_fe` had replaced the logos and icons, removed the OHC footer logo, and added an MIT credit on the licences page. The backend items were unchanged.

**Update, 28 December 2026:** the backend pages, emails and SMS text now say "Hospital Manager", with a small MIT credit to CARE on the backend home page. The email and SMS variables above are set in `local/compose.override.yaml`; `EMAIL_FROM` is a placeholder address. "OHC" was replaced with "Demo" in the running demo database. Still to do: the demo data scripts and report template files still contain the old names, so reloading demo data brings them back; the backend logo files were not reviewed.

**Do not rename** `http://ohc.network/codes/...` or `system.care.ohc.network/...`. They are data identifiers used by both halves of the system. Changing them can break billing and patient lookup.

**Government emblems:** a file-name and text search found no Indian state or national emblem. Do not add one. `REACT_STATE_LOGO` exists for this and is empty by default. Indian law restricts official emblems.

**Illustrations:** `404.svg`, `no_facilities.svg` and `session_expired.svg` look like stock artwork (unDraw style). Nothing records their source. Replacing them is cheap.

**Test images:** `care_fe/tests/fixtures/images/sample_img1.png` and `sample_img2.png` show the Cypress logo, and `avatar.jpg` looks like a stock photo. Leave the `tests` folder out of what you ship.

## 5. Medical terminology

| Standard | Where it is used | Position | Action |
|---|---|---|---|
| **SNOMED CT** | Diagnoses, symptoms, medicines, allergies, body sites. Value sets in `care/care/emr/resources/*/valueset.py`; some codes in `care/care/fixtures/` | India has been a member [since March 2014](https://www.snomed.org/members/india). Use in India is free, **but you still need an Affiliate Licence.** | Register on [MLDS](https://mlds.ihtsdotools.org/#/landing/IN). |
| **LOINC** | Lab tests and vital signs; `care_fe/public/config/plots.json` | Free, including commercial use, with a required notice. You may not build a rival standard from it. Some codes carry third-party copyright. | Add the notice from [loinc.org/license](https://loinc.org/license/). |
| **UCUM** (units) | Units throughout | [Free, including in commercial software](https://ucum.org/license). You may not change it. Notice needed if you distribute the whole work. | Keep the codes unchanged. |
| **ICD-11** | Only an example label, `care/care/emr/reports/context_builder/types.py` | [CC BY-ND 3.0 IGO](https://icd.who.int/en/docs/ICD11-license.pdf). WHO allows use in software if code, title and URI are kept. Mappings need WHO's written agreement. | Nothing now. ICD-10 needs a separate check with WHO. |
| **NEWS2** (warning score ranges) | `care_fe/public/config/plots.json` | [No copyright restriction](https://www.rcp.ac.uk/resources/national-early-warning-score-news-2/), if you credit the Royal College of Physicians and do not alter it. No credit found in the code. | Add the credit, or stop calling the ranges NEWS2. |
| **CVX** (vaccine codes) | `care/care/fixtures/scripts/clinical.py` | US CDC code list. Terms not checked. | Low concern. Check if you load the full list. |
| Drug databases (MIMS, First Databank, DrugBank, RxNorm) | None found | Not applicable | Check the terms before adding one. Several need a paid licence. |

**SNOMED CT when you sell**, from India's release centre ([NRCeS FAQ](https://www.nrces.in/faqs)):

- One licence covers vendors, developers and users.
- You may sell anywhere in India if each customer gets a sublicence. Each deployment needs one.
- You must send usage reports.
- Use outside India needs separate licensing.

**Running your own terminology server:** Snowstorm is Apache-2.0, but its setup uses Elasticsearch, which has its own licence. Check that before giving it to customers.

**Questionnaires:** a search for well-known protected forms (PHQ-9, GAD-7, MMSE, Braden, Barthel and others) found none in the code or data. `care/data/questionnaire_fixtures.json` includes "NCG" forms, probably from the National Cancer Grid. They are short and generic, but their origin is not recorded, so remove or rewrite them. Check copyright before staff add new scoring forms.

## 6. Demo data

**It is synthetic, as far as I can tell.**

- `care/care/fixtures/scripts/profiles.py` describes its people and places as fictional. Its phone numbers come from ranges reserved in the UK for drama use.
- `care/care/fixtures/fixtures.md` calls the patients fictional, and imaging tests use generated scans.
- Searches of the fixtures found no real-looking email addresses, Aadhaar numbers or patient documents.

**One risk:** `generate_phone_number()` in `care/care/fixtures/base.py:69` makes random, valid-looking +91 mobile numbers when a script gives none. These could belong to real people. Never turn on SMS or WhatsApp in a system holding demo data.

Demo accounts use published passwords, such as `admin` / `admin`. Never load demo data on a live system.

## 7. What I could not verify

- LOINC's own licence page blocked automated access. The terms above come from search summaries and [HL7's copy](https://terminology.hl7.org/7.1.0/en/ECS_MR-v3-loinc.html).
- Who runs `165.22.211.144`.
- Whether CARE or OHC are registered trademarks, and the rules for the Digital Public Goods logo.
- Where the illustrations came from, and which licence version applied when the Unicons were copied.
- Whether every contributor had the right to contribute. The clones have no history.
- Licences of OHIF's packages and of system packages inside container images.
- Licence names come from package registries, not from reading each package's source.

This audit does not cover health regulation, medical device rules, or India's data protection law (DPDP Act). Those need separate advice before you store real patient data.

## 8. Before you sell: checklist

1. Finish the rebranding in section 4, backend included.
2. Fix every row in section 3 and confirm with a network capture.
3. Get the SNOMED licence and put a sublicence clause in your customer contract.
4. Swap Redis for Valkey, and replace `silo` or prepare its source offer.
5. Scan the final container images with a tool such as Syft, and ship the full licence texts.
6. Exclude third-party parts from your closed licence, naming Unicons, fonts, LGPL and MPL packages.
7. Have a lawyer review the result.

To refresh the package list, run `python3 -I docs/tools/generate_notices.py`. It takes a few seconds.
