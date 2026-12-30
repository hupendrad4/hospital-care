# Putting the hospital app on a real server

The demo on your computer (`local/`) and this real server are fully separate: other data, other passwords.
Ask a person who has looked after a Linux server before to do this part with you.

## What you need

- A computer or rented server in India with Linux (Ubuntu 24.04 is fine), 4 processors, 16 GB memory, 200 GB SSD. This is a starting point, not a measured limit: watch it in the first weeks.
- Docker with Compose, from https://docs.docker.com/engine/install/ubuntu/
- A web address (domain) and two names pointing at the server, such as `app.myhospital.in` and `files.app.myhospital.in`.
- Ports 80 and 443 open. Nothing else needs to be open. Leave SSH open only to people who need it.
- A second place for backups, away from this server.

## Install

On the computer with this folder (use `linux/arm64` for an ARM server):

    server/build.sh linux/amd64 --save

This takes a while. It makes `hospital-images.tar.gz`, `plugs.env` and `www-apps.txt` in the `server` folder. All three are needed and hold no passwords. Copy the whole `server` folder to the server. It must not hold another installation's `stack.env`, `hospital.env`, `db.env`, `files.env`, `web.env` or `backup.env`. Then, on the server:

    gunzip -c hospital-images.tar.gz | docker load
    ./hospital.sh setup          # asks for the two addresses, makes all passwords
    ./hospital.sh start          # the first start takes some minutes
    ./hospital.sh new-hospital   # asks for the hospital's name and your own user name and password

Keep a copy of `backup.env` outside the server, in a safe place. **Without it nobody can open a backup, not even you.**

Then, in the app: add departments, wards and beds, prices, staff and their jobs, doctors' hours, medicines, and the UPI ID (Accounts, Accounts settings). Turn on two-step sign-in for administrators.

## Backups

A backup is made every night at 2, encrypted, opened again to check it, and only then are old ones removed (the newest 30 stay, and one for each month). They are in `backups/`.

    ./hospital.sh status        # also says when the last good backup was made
    ./hospital.sh backup        # one now
    ./hospital.sh try-restore   # proves the newest can be used; does not touch live data
    ./hospital.sh restore FILE  # puts one back; today's data is kept under another name

**A backup on the same server is lost with the server.** Send a copy elsewhere:

1. Make `backups/copy-to.conf` with `rclone config` (https://rclone.org/docs/), for example for an S3 bucket in India.
2. In `backup.env` set `BACKUP_COPY_TO=name:bucket/folder`, then `./hospital.sh start`.
3. `./hospital.sh status` now also complains when the copy is older than a day.

Run `try-restore` once a month.

### If the server is lost

You need the copy of the `backups` folder and of `backup.env`. On a new server, with the same version of the images:

1. Install as above up to `./hospital.sh setup`, with the same web addresses. Do not run `start` yet.
2. Replace the new `backup.env` with your kept one, and put the kept files into `backups/`.
3. `./hospital.sh start`. Do **not** run `new-hospital`.
4. `./hospital.sh backups`, then `./hospital.sh restore FILE` with the newest one.
5. Sign in with the old user names and passwords, and open a patient and a document.

## SMS

Until this is done patients cannot sign in and online booking is hidden. The hospital's own work is not affected.

India allows only registered wording from registered senders (DLT). You need:

1. A DLT registration as a business with a telecom company, with a sender name (header) of 6 letters.
2. An account at Fast2SMS with that header and these wordings approved. The values must be in this order.

| Setting | Wording to register (`{#var#}` is filled in by the app) |
|---|---|
| `SMS_ID_LOGIN` | {#var#} is your code to sign in at *Hospital name*. Do not share it with anyone. |
| `SMS_ID_RESET` | {#var#} is your code to change your password at *Hospital name*. Do not share it with anyone. |
| `SMS_ID_BOOKED` | {#var#}: your appointment is on {#var#} with {#var#}. |
| `SMS_ID_CANCELLED` | {#var#}: your appointment on {#var#} with {#var#} is cancelled. |
| `SMS_ID_REMINDER` | {#var#}: reminder, your appointment is on {#var#} with {#var#}. |

The three values of the last ones are hospital, day and time, doctor. Each is cut at 30 letters.

3. In `hospital.env` fill in `FAST2SMS_KEY`, `SMS_SENDER` and the message number of each wording (Fast2SMS calls it Message ID), and set `USE_SMS=True`. A wording without a number is simply not sent.
4. `./hospital.sh start`, then `./hospital.sh try-sms 9XXXXXXXXX` with your own number. Check that every SMS **arrives**.
5. Only then set `REACT_DISABLE_PATIENT_LOGIN=false` in `web.env` and run `./hospital.sh start`.

**The SMS part was written from Fast2SMS's own page and tested against a stand-in, never against the real service.** Step 4 is the first real test.

## UPI and WhatsApp

- UPI: the QR code on a bill fills in the amount. The app is **not told** when the money arrives: staff check the hospital's phone or bank message and record the payment. Pay ₹1 yourself first.
- WhatsApp: the button in Today's OPD opens WhatsApp with the text ready, and a person presses send. Messages that go out by themselves need a WhatsApp Business account approved by Meta, and are not built.

## Online payment (Cashfree)

The patient pays from **Bills** in their own account, or scans the code from **Pay online** on a bill at the desk. The app asks Cashfree and records the payment on the bill by itself. Until the keys are there, the buttons do not appear.

1. Make a merchant account at Cashfree in the hospital's name. Try everything first in **Test Mode**: it needs no papers.
2. In Cashfree: Developers, API Keys, Payment Gateway. Make a key.
3. In `hospital.env` fill in `CASHFREE_ID` and `CASHFREE_SECRET`, leave `CASHFREE_MODE=test`, and set `CASHFREE_TEST_ON_SERVER=true`. Then `./hospital.sh start`.
4. Make a small bill and pay it with the test UPI ID `testsuccess@gocash`. Check that the bill becomes paid.
   While test keys are on, a test payment marks a real bill as paid. Do this before the hospital starts using the app.
5. For real money: Cashfree must approve the hospital. Then put the **live** key in, set `CASHFREE_MODE=live` and `CASHFREE_TEST_ON_SERVER=false`, and `./hospital.sh start`. Pay ₹1 yourself first.

Patients can only sign in after SMS works (see above). Until then, use **Pay online** at the desk.

Nothing has to be set under Webhooks: each payment tells Cashfree where to answer. If your server cannot be reached from the internet, the app asks Cashfree every two minutes instead.

**This was written from Cashfree's documents and tested against a stand-in, never against the real service.** Step 4 is the first real test.

When Cashfree sends the money to your bank, less its charges, an administrator enters that, with the accountant, under Accounts, Full accounts, Accountant's entries. To use another company later, only `plugs/care_books/backend/src/care_books/cashfree.py` has to be written again.

## GST and accounts

Under Accounts, GST an administrator enters the hospital's GSTIN and, with the accountant, the tax of each price. GST needs bill numbers of at most 16 letters, digits, `-` and `/`. A new hospital starts with `INV/26/1`, `INV/26/2` and so on; you can change it under the hospital's settings. The app makes the figures and files; **your accountant checks them and files the returns**.

## The provider's panel

If you sell the app to several hospitals, your panel decides which parts each one has (see `docs/PLANS.md`). Add the hospital there, copy its connection code, and on this server run `./hospital.sh connect` and paste it. The parts change within a minute or two. Without a connection code every part is on.

## Updating

Build and load the new images as above, then `./hospital.sh update`. It makes a backup first.

## Things to know

- `*.env` hold every password. Only the owner of the folder can read them. Never send them by mail or chat.
- Looking up international medical codes (SNOMED) uses an address outside your server, set by `SNOWSTORM_DEPLOYMENT_URL`. Only the words typed in the search go there. For your own copy, or to stop it, change that setting.
- Never run `docker compose down -v`: it deletes the hospital's data.
- Health records fall under India's data protection law (DPDP Act). Ask a lawyer what your hospital must do about consent, storage time and reporting a leak.
