import {open,dump,B,F,ENC} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(8000); const d=p.getByRole("dialog",{name:"Collect Payment"});
try{
await p.goto(`${B}${F}/billing/invoices/7d8ceaad-5864-4d26-acf1-0a90bd0d92aa/pay`); await d.waitFor(); await p.waitForTimeout(1500); console.log("due:",(await d.innerText()).match(/Amount Due\s+(\S+)/)?.[1]);
await d.getByRole("radio",{name:"payment-method-cash"}).click(); 
const amt=d.getByRole("textbox",{name:"Amount Paid"}); await amt.fill("50"); const rec=d.getByRole("textbox",{name:"Amount Received"}); if(await rec.count()) await rec.fill("50");
if(!/Selected/.test(await d.innerText().catch(()=>""))&&await d.getByRole("button",{name:"Remove Pharmacy"}).count()===0){await d.getByRole("button",{name:"Select location"}).click(); await p.waitForTimeout(1200); await p.keyboard.type("Pharmacy",{delay:50}); await p.waitForTimeout(1500); await p.locator('[role=treeitem],[role=option],[role=radio]').filter({hasText:/^\W*Pharmacy/}).first().click();}
await d.getByRole("button",{name:/Record Payment/}).click(); await p.waitForTimeout(2000); const t=await d.innerText(); console.log("OVERPAY ₹50:",/Successfully/.test(t)?"ACCEPTED (bug)":"refused","|",await p.locator("[data-sonner-toast]").allInnerTexts(),"|",t.match(/[^\n]*(exceed|more than|cannot|due)[^\n]*/gi));
if(!/Successfully/.test(t)){await amt.fill("3"); if(await rec.count()) await rec.fill("3"); await d.getByRole("button",{name:/Record Payment/}).click(); await p.waitForTimeout(3000); console.log("PAY ₹3:",/Successfully/.test(await d.innerText())?"recorded":"NOT recorded");}
await p.goto(ENC+"/updates"); await p.waitForTimeout(2000); await p.getByRole("button",{name:/Mark for discharge/i}).first().click(); await p.waitForTimeout(2500);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"33-discharge-form",bad); process.exit(0);
