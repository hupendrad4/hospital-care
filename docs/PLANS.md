# Plans and features: one app for clinics and big hospitals

Every customer gets the same app. You, the provider, switch its parts on and off from your own panel.

## Two administrators

| | Your panel | The hospital's administrator |
|---|---|---|
| Sees | All hospitals, their parts, last contact, history | Only their own hospital |
| Can | Switch parts on and off, pick a package | See what is on, and ask for more (Settings, Plan and features) |
| Patient records | Never | According to their role |

## Try it on this computer

| | Address | Sign in |
|---|---|---|
| Your panel | http://localhost:4300 | `provider` / `Ohcn@12345` |
| Demo hospital | http://localhost:4000 | `admin` / `admin` |
| Demo clinic | http://localhost:4100 | `clinic` / `Ohcn@12345` |

Start and stop: `panel/run.sh start|stop`, `local/clinic.sh start|stop`. The clinic needs the demo hospital running, because it borrows its database program (its data is separate). To disconnect the demo hospital from the panel, delete `local/panel.env` and run `local/dc.sh up -d --wait`: then every part is on.

## Packages

- **Clinic:** OPD queue and TV, Reports.
- **Small hospital:** also Accounts/GST/online payment, Laboratory, Pharmacy, Beds and admission, Insurance.
- **Big hospital:** also Operation theatre, Staff duty, Salary.
- Kitchen, Ambulance and Blood bank are extras. Any part can be switched for any hospital.

Always on: patients, appointments, visits, prescriptions, billing, settings. The list is in one file, `plugs/care_features/backend/src/care_features/catalogue.py`.

Some parts need another: Salary needs Staff duty, Kitchen needs Beds, Operation theatre needs Pharmacy. The panel switches those together and says so.

## What "off" means

- The menu, buttons and pages go away, also in a page that is already open. The server refuses the part too, so an old link does not get around it.
- **Nothing is deleted.** Switch it on again and the old records are there.
- Work already under way is finished: a payment on its way is still recorded, and a patient already in a bed can still be treated and discharged.
- Bills keep showing the hospital's GST number.
- Laboratory, Pharmacy and Beds are parts of CARE itself: new samples, reports, dispensing and admissions are refused, and old records can still be read.

## How it travels

The hospital's server asks your panel every minute. Nobody has to reach into the hospital's network. It sends which list it has and which parts it asked for: nothing about patients or staff. The answer is signed, and the hospital keeps it, so everything goes on without internet. A list that was changed, belongs to another hospital or is older is refused.

The signature stops the hospital's staff and administrators. Someone who fully controls their own server could still change the program. For customers where that matters, host the app yourself.

## Your panel on a real server

It needs its own small server (not a hospital's), an address such as `panel.mycompany.in`, and ports 80 and 443.

1. Here: `server/build.sh linux/amd64`, then `panel/build.sh linux/amd64 --save`.
2. Copy the folder `panel/server` there, and load the image: `docker load -i panel-image.tar.gz`.
3. `./panel.sh setup panel.mycompany.in` makes the panel and your sign-in.
4. `./panel.sh backup` after every new hospital, and keep the file somewhere else. **It holds the signing key.** Without it every hospital must be connected again; whoever has it can switch parts on.

## Not built yet

Prices, payment and expiry of subscriptions, counts of staff/beds/patients, whether backups work, and making a new hospital's copy from the panel.
