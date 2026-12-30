import {open,dump,ENC} from "./step.mjs"; const {p,bad}=await open(); const toast=async()=>console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts()); try{
for(const [n,v] of Object.entries({Hemoglobin:"14.2",Hematocrit:"42",Erythrocytes:"4.9",Leukocytes:"11.8",Platelets:"250"})) await p.getByRole("textbox",{name:n,exact:true}).pressSequentially(v,{delay:50});
await p.getByRole("button",{name:"Save Results"}).click(); await p.waitForTimeout(3000); await toast();
const x=p.getByRole("button",{name:/^Expand CBC panel/}); if(await x.count()) await x.last().click(); await p.waitForTimeout(1200);
await p.getByRole("button",{name:"Approve Results",exact:true}).click(); await p.waitForTimeout(1200); const d=p.locator("[role=alertdialog],[role=dialog]"); if(await d.count()){console.log("confirm:",(await d.last().innerText()).slice(0,250)); await d.last().getByRole("button",{name:/^Approve(?:\s|$)/}).click();}
await p.waitForTimeout(3000); await toast(); await p.screenshot({path:"../../docs/screenshots/journey-17-lab-approved.png"});
await p.goto(ENC+"/diagnostic_reports"); await p.waitForTimeout(2500);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"17-lab-result-in-chart",bad); process.exit(0);
