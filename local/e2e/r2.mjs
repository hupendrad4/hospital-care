import {open,dump} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(7000); try{ const d=p.getByRole("dialog",{name:"Select Bed"});
await d.getByText("Surgical Ward",{exact:true}).click(); await p.waitForTimeout(2000); const r=d.locator('[role=radio]:not([aria-disabled=true])'); console.log("free beds",await r.count()); await r.first().click(); await p.waitForTimeout(600); await d.getByRole("button",{name:"Done"}).click(); await p.waitForTimeout(500);
const acc=p.getByRole("radio",{name:"Create New Account"}); console.log("doctor may create account:",await acc.count()); if(await acc.count()) await acc.click(); await p.waitForTimeout(500);
await p.getByRole("button",{name:"Admit Patient",exact:true}).click(); await p.waitForTimeout(4000); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts());
}catch(e){console.log("FAIL",e.message.slice(0,300))} await dump(p,"r2-doctor-admitted",bad); process.exit(0);
