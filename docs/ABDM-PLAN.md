# Connecting the hospital system to ABDM (ABHA health ID)

Checked on 28 December 2026. We read code and documents only: nothing was installed, run or registered.

## Short answer

**Yes, it can be connected, but not now and not by software alone.** Free add-ons exist. The slow part is government approval, which only the owner can apply for. ABDM is [voluntary (2021 guide)][guide], so the hospital system can be used without it.

**Recommendation:** do not install an add-on yet. For now, record the ABHA number as "not verified". Meanwhile, settle which company will apply, and request sandbox (test) access.

## The add-ons

| | Older pair (10BedICU) | New pair (Open Healthcare Network) |
|---|---|---|
| Where | [server][old-be], [screens][old-fe] | [server][new-be], [screens][new-fe] |
| Age and activity | Server since 2024; both had a CARE 3.1 release branch merged on 18 Dec 2026 | Published Dec 2026; last code change 21 Dec 2026 |
| Fit with our copy | **Looks compatible** | Server looks compatible. **Screens need work first:** 15 files use a page-navigation library that CARE has removed |
| Licence | Server: MIT (sale allowed). **Screens: labelled "ISC" but no licence text; ask before selling** | MIT for both (sale allowed) |

"Looks compatible" means the parts they need exist in our copy. Only a test installation can prove it. The older pair also has a known gap: it sends an empty value where NHA requires a checksum (an error-detecting code) on shared records. Fix that before official testing. A third project, [care-abdm][exp], calls itself an experiment; do not use it.

## Steps only the owner or hospital can do, in order

NHA is the National Health Authority, which runs ABDM.

1. **Choose the applicant.** If the software will be sold, this is probably the software company, not the hospital. A **GSTIN certificate** is required at the end.
2. **Request sandbox access** on the [NHA portal][portal]. After approval you receive a client ID and secret (a test username and password). *The 2021 guide says 2–3 working days.*
3. **Register the people and the hospital.** One person needs a Healthcare Professional ID with facility-manager rights. That person then registers the hospital in the [Health Facility Registry][registries]. Doctors need their own IDs. *Hospital check: "usually" 15 working days (2021 guide); the [June 2024 rules for verifiers][sop] say within 30 days.*
4. **Provide a public HTTPS web address** that is always on. ABDM sends its answers there. A hospital-only network is not enough for M2 and M3.
5. **Build and test the milestones** (developer work):
   - **M1:** create and check ABHA numbers.
   - **M2:** share our records with patient consent.
   - **M3:** read other hospitals' records with consent.
   - **M4:** register hospitals and doctors from inside the software. NHA's page lists M4 as "Required", but also says many products register by hand and never build it. Ask NHA.
6. **Functional testing** by an NHA-listed agency, then an NHA review and demo.
7. **Security audit (WASA)** by an STQC-approved or CERT-In-listed agency, on a test copy. The first audit covers the whole application, and server changes need a new one. **Finish the product first.**
8. **Submit the exit form:** test report, "Safe to Host" certificate, GSTIN certificate and signed undertaking (also by post).
9. **Present to the Health Tech Committee.** If approved, NHA emails the live credentials.

Sources: [getting access][sandbox], [milestones][milestones], [going live][golive], [security audit][audit]. The 2021 guide listed test design 4 weeks, assessment 3, testing up to 12 and evaluation 4. The current pages we read give no durations or fees for steps 6–9, so get written quotes.

## What we can do now, without credentials

- Add an optional field, **"ABHA number (not verified)"**, that accepts 14 digits. CARE's settings already support this.
- With a little code, warn about typing mistakes. NHA's documents name the [Luhn check][luhn] for ABHA numbers. Warn, don't block: a pass does not prove the number is real or belongs to the patient.
- **Do not collect Aadhaar numbers.**

**Do not claim:** "ABDM compliant", "ABDM certified", "ABDM integrated" or "ABHA verified", and do not use the ABDM or ABHA logo, before written NHA approval. This is our caution, not a quoted rule: we could not open NHA's sandbox terms, which may contain rules on this. Read them before accepting.

**Safe wording:** "Records the ABHA number given by the patient. Not verified. Not connected to ABDM."

## Main risks

- **Patient data leaves the hospital.** Once set up, the add-ons can link visits to ABDM automatically. The older one also asks ABDM to text patients by default. Review these settings, staff access and patient consent with a privacy adviser first.
- **Stored data.** The add-ons keep ABDM details in our database. The older one also saves records from other hospitals as files, without encrypting them itself. Storage and backups must be encrypted.
- **Changing rules and code.** NHA's portal is new, and the add-ons changed this month.
- **Sale.** We could not find whether approval passes to a buyer.

## Next steps

| # | Who | Action | Effort |
|---|---|---|---|
| 1 | Owner | Decide the applicant; confirm GST registration | Decision |
| 2 | Owner | Ask NHA (integration.support@nha.gov.in): Is M4 needed? Does approval pass to a buyer? What are the logo rules? | One email |
| 3 | Developer | Add the "not verified" field | Small |
| 4 | Developer | Ask Open Healthcare Network which pair it supports, and for a licence file for the older screens | One message |
| 5 | Owner | Request sandbox access; start the registrations | Forms, then waiting |
| 6 | Developer | Try the older pair on a separate test copy with made-up patients | Medium |
| 7 | Both | Freeze the product, then testing, audit and exit form | Large; outside costs |

[guide]: https://abdm.gov.in/strapicms/uploads/ABDM_Building_Blocks_v8_3_External_Version_eabbc5c0f3_4_a96f40c645_5716a684de_b344369144.pdf
[old-be]: https://github.com/10bedicu/care_abdm
[old-fe]: https://github.com/10bedicu/care_abdm_fe
[new-be]: https://gitlab.com/ohcnetwork/plugs/abdm/abdm-be
[new-fe]: https://github.com/ohcnetwork/care_abdm_fe
[exp]: https://github.com/ohcnetwork/care-abdm
[portal]: https://sbxai.abdm.gov.in/
[registries]: https://docs.abdm.gov.in/docs/hiecm/v3/registries
[sop]: https://abdm.gov.in/strapicms/uploads/HFR_SOP_for_verifiers_2697480f8a_2_fc7c967615_4_51f1289d5c.pdf
[sandbox]: https://docs.abdm.gov.in/docs/hiecm/v3/getting-started/sandbox
[milestones]: https://docs.abdm.gov.in/docs/hiecm/v3/milestones
[golive]: https://docs.abdm.gov.in/docs/hiecm/v3/getting-started/going-live
[audit]: https://docs.abdm.gov.in/docs/hiecm/v3/getting-started/security-audit
[luhn]: https://docs.abdm.gov.in/docs/hiecm/v3/concepts/hip-hiu
