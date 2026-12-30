# OPD today and the waiting room TV

Add-on: `plugs/care_opd`.

1. The patient books at `/facility/<hospital id>` with a phone number and a code, or comes to the reception.
2. Reception opens **OPD today**: *Patient has come* gives a token. *New token* is for a patient without a booking.
3. *Call patient* shows the token on the TV and speaks it. *Done* takes it off the TV. Closing the visit in the patient's file does the same.
4. An administrator makes TV links under *TV and rooms*. Open the link in the browser of any TV, tablet or computer and press the sound button once. Whoever has the link can see the screen; *New link* stops the old one.

- The TV shows token numbers, not names, unless names are switched on for that screen.
- The voice needs a Hindi, Marathi or English voice in the TV's browser. Without one the TV only plays a chime.
- Codes to patients need an SMS provider. On this computer the code is always the test code.

Two changes in CARE itself, originals in `local/backups/core-before-opd/`:
`availability.py` (opening one day twice at the same moment made every time twice; check: `local/run/slots_race.py <doctor id> <date>`) and
`otp_based_flow.py` (address and area are optional when patients register themselves).
