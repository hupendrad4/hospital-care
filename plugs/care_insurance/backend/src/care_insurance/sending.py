"""What goes to an insurer when approval is asked for.

Today staff send it: by email or in the insurer's own web page. When the hospital is on
the government's National Health Claims Exchange (NHCX), a function here can send the
same facts by itself, and the rest of the add-on stays as it is. See
docs/INSURANCE-ONLINE.md.
"""

from .specs import money


def facts(preauth):
    """In the order the usual pre-authorisation form asks for them."""
    policy, patient = preauth.policy, preauth.patient
    admitted = str((preauth.encounter.period or {}).get("start") or "")
    known = patient.date_of_birth or patient.year_of_birth
    age = f"{patient.get_age()}, " if known else ""
    return [
        ("Hospital", preauth.facility.name),
        ("Hospital phone", preauth.facility.phone_number),
        ("Patient", patient.name),
        ("Age and gender", f"{age}{patient.gender or ''}"),
        ("Phone", patient.phone_number),
        ("Insurance company", policy.payer.name),
        ("TPA", policy.administrator.name if policy.administrator else ""),
        ("Member number", policy.member_number),
        ("Policy number", policy.policy_number),
        ("Policyholder", policy.policyholder_name),
        ("Relationship", policy.relationship.replace("_", " ")),
        ("Valid", f"{policy.valid_from:%d-%m-%Y} to {policy.valid_to:%d-%m-%Y}"),
        ("Admitted on", "-".join(reversed(admitted[:10].split("-")))),
        ("Diagnosis", preauth.diagnosis),
        ("Planned treatment", preauth.procedure),
        ("Amount requested", f"Rs {money(preauth.requested_amount)}"),
        ("Note", preauth.note),
    ]


def message(preauth):
    payer = preauth.policy.administrator or preauth.policy.payer
    more = " for more money" if preauth.parent_id else ""
    return {
        "to": payer.email or "",
        "name": payer.name,
        "phone": payer.phone_number or "",
        # A subject is seen by many, so it has the number and not the illness.
        "subject": f"Request for cashless approval{more}, "
        f"member {preauth.policy.member_number}",
        "text": "\n".join(
            [
                f"We request cashless approval{more} for this patient.",
                "",
                *(f"{name}: {value}" for name, value in facts(preauth) if value),
                "",
                "Please send the decision, the approved amount and your reference "
                "number.",
            ]
        ),
    }
