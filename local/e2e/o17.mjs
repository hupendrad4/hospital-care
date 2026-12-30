// Opens the page of a record that does not exist, for every kind of record.
import {as,B,F} from "./b0.mjs"; const N="00000000-0000-4000-8000-000000000000";
const pages=["patient/N/encounter/N/updates","patient/N/appointments/N","resource/N","resource/N/update","patient/N/update","billing/invoices/N"];
const half=pages.length/2|0; const run=(u,list)=>as(u,async q=>{for(const p of list){await q.goto(`${B}${F}/${p.replaceAll("N",N)}`);await q.waitForTimeout(2800);const m=(await q.locator("[data-cui-page]").last().innerText().catch(()=>"(no page area)")).replace(/\n+/g," | ").slice(0,170);const s=(await q.locator("[data-sonner-toast]").allInnerTexts()).join(" / ").slice(0,90);console.log(`${p} -> ${q.url().slice(-32)}\n    PAGE ${m}\n    POPUP ${s}`)}});
await Promise.all([run("admin",pages.slice(0,half)),run("admin",pages.slice(half)),run("care-reception",pages.slice(0,half))]);process.exit(0);
