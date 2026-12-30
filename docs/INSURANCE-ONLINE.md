# Insurance: what works now, and sending claims online

## Works now

1. The patient opens **Bills, Insurance** in their own account, sends a photo of the card and agrees to sharing.
2. The insurance desk sees it under **Insurance, From patients**, checks the card, and accepts it as a policy or refuses it with a reason. If the patient is in the hospital, the request for approval can be prepared in the same step.
3. The hospital can also start by itself, from the patient's page or from Pre-authorisations.
4. **Text to send** writes the request out. Staff send it by email or paste it in the insurer's or TPA's web page, add the papers, and record the answer.
5. The patient sees each step in their account.

On a real server patients can sign in only after SMS is set up (see `server/README.md`). Until then, the desk enters the policy.

While a bill is on an open claim, the patient is not asked to pay it. The desk can still take the patient's share.

**The app does not send anything to an insurer by itself.**

## Sending by itself: NHCX

India has one shared network for this, the National Health Claims Exchange (NHCX). Insurers and TPAs do not offer open connections that any hospital program may use, so NHCX is the way. As far as we could find it is not compulsory for hospitals (September 2026).

Only the hospital's owner can start it:

| Step | Who |
|---|---|
| 1. Register the hospital in the Health Facility Registry (HFR) and get its ID | Hospital |
| 2. Do the ABHA number part of ABDM first. See `ABDM-PLAN.md` | Hospital and developer |
| 3. Ask for the NHCX test system | Hospital |
| 4. Build the messages (FHIR format, encrypted) in `plugs/care_insurance/backend/src/care_insurance/sending.py` | Developer |
| 5. Pass the tests of the National Health Authority | Both |
| 6. Ask each insurer and TPA whether they already take requests through NHCX | Hospital |

One software company says steps 3 to 5 take 8 to 12 weeks of building and 4 to 8 weeks of approval. We have not checked that ourselves.

Another way is a paid company that already is connected to insurers. That needs a contract, and then only `sending.py` changes.
