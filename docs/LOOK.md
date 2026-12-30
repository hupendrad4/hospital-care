# The look of the app

Changed on 28 December 2026 to a plain look for hospital staff who seldom use a computer.

- Colours, font, text sizes and corners: `care_fe/src/style/hospital-theme.css`. Changing it changes every screen and add-on.
- Font: Noto Sans and Noto Sans Devanagari (Hindi, Marathi). Free under OFL-1.1, also in a product that is sold.
- Large buttons on Overview: `care_fe/src/pages/Facility/overview.tsx`. Each person sees only what they may open.
- Plain words: `care_fe/public/locale/en.json` (Encounter is Visit, Practitioner is Doctor, Facility is Hospital, Service point is Room). Only the texts changed, not their keys. Check this file again after taking a new CARE version.
- Short registration form: `REACT_ENABLE_MINIMAL_PATIENT_REGISTRATION=true` in `care_fe/.env.local`. Remove it for the long form with address and state. Patients who register themselves get the short form too.
- Chart colours: `Charts.tsx` in the add-ons care_reports and care_books. Rebuild the add-on after a change.
- Sign-in picture: `care_fe/public/images/login-hospital.jpg`, placed by `care_fe/src/components/Auth/AuthPanel.tsx`. Made with ChatGPT on 30 December 2026; the people shown do not exist. To change it, replace the file (portrait, about 1024 x 1536, faces in the upper half).
- Name, kind, city and logo of the hospital on the sign-in page: `REACT_HOSPITAL_NAME`, `REACT_HOSPITAL_KIND`, `REACT_HOSPITAL_CITY`, `REACT_MAIN_LOGO` (full web address) in `web.env` on a server.
- Open-source licences: in the menu under the user's name. Keep this link, the licences ask for the notices to come with the software.
- Earlier looks: `local/backups/look-serif-20261228/` (serif letters) and `local/backups/look-before-20261228/` (CARE's own).
