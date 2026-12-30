import {open,dump,B,F,PID} from "./step.mjs"; const {p,bad}=await open(); const toast=async t=>console.log(t,await p.locator("[data-sonner-toast]").allInnerTexts()); try{ const d=p.getByRole("dialog",{name:"Add policy"});
await d.getByRole("combobox",{name:"Payer"}).click(); await p.getByRole("option",{name:/Banyan/}).click();
for(const [l,v] of [["Member number","TEST-MEM-001"],["Policy number","TEST-POL-001"],["Policyholder's name","Ravi Testpatient"],["Valid from","2026-01-01"],["Valid to","2027-12-31"],["Sum insured","100000"]]) await d.getByRole("textbox",{name:l,exact:true}).fill(v);
await d.getByRole("button",{name:"Save"}).click(); await p.waitForTimeout(2500); await toast("policy"); console.log("dialog open:",await d.count());
await p.goto(`${B}${F}/billing/account/c1650eee-b952-4df1-adcd-6f0f9804b76c/invoices/create`); await p.getByRole("button",{name:/^Create Invoice/}).click(); await p.waitForTimeout(4000); await toast("invoice"); console.log(p.url());
const i=p.getByRole("button",{name:/^Issue/}); if(await i.count()){await i.first().click(); await p.waitForTimeout(2500); await toast("issue"); const x=p.locator("[role=alertdialog]"); if(await x.count()) await x.getByRole("button",{name:/issue|confirm/i}).last().click(); await p.waitForTimeout(2000);}
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"26-invoice",bad); process.exit(0);
