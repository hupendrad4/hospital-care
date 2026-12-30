// Accept a card and prepare the approval in one step, for a patient who is in the hospital. Then both print pages.
import {as,B,F} from "./b0.mjs";
await as("care-insurance",async(p,T,shot)=>{
  await p.goto(B+F+"/insurance/requests"); await p.getByRole("link",{name:/Bed Admission/}).first().click();
  await p.getByRole("button",{name:"Accept",exact:true}).click(); const d=p.getByRole("dialog"); await d.getByLabel(/^Member number/).waitFor();
  await d.getByLabel(/^Valid from/).fill("2026-06-01"); await d.getByLabel(/^Valid to/).fill("2027-05-31"); await d.getByLabel(/^Diagnosis/).fill("TEST knee"); await d.getByLabel(/^Requested amount/).fill("45000"); await shot("ins-accept-approval",true);
  await d.getByRole("button",{name:"Accept",exact:true}).click(); await p.waitForTimeout(2000); console.log(await T()); await p.getByRole("link",{name:/Policies, approvals/}).click(); await p.waitForTimeout(2000); console.log((await p.locator("main").last().innerText()).replace(/\n+/g," | ").slice(0,900));
});
await as("care-billing",async(q,T,shot)=>{ for(const [n,u] of [["one","/billing/invoice/cdbfbb28-f1f3-45ef-be49-71451265785f/print"],["many","/billing/invoices/cdbfbb28-f1f3-45ef-be49-71451265785f/print"]]){ await q.goto(B+F+u); await q.waitForTimeout(5000); await shot("print-"+n,true);} });
process.exit(0);
