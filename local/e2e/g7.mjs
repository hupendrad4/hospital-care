// The printed bill with GST.
import {as,B,F} from "./b0.mjs";
await as("care-billing",async(q,T,shot)=>{ q.on("response",async r=>{if(/upi/.test(r.url()))console.log(r.status(),r.url().slice(21),(await r.text()).slice(0,150))}); await q.goto(B+F+"/billing/invoices/7561a2af-2915-4cc1-b377-da71d7e4112c/print"); await q.waitForTimeout(6000); console.log((await q.locator("svg text, .typst-text").allInnerTexts().catch(()=>[])).join("|").slice(0,500)); await shot("bill-gst-print",true); });
process.exit(0);
