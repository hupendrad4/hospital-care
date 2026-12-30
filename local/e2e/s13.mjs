import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{ const d=p.getByRole("dialog",{name:"Collect Payment"});
await d.getByRole("button",{name:"Select location"}).click(); await p.waitForTimeout(1500); await p.keyboard.type("Pharmacy",{delay:60}); await p.waitForTimeout(2000);
const o=p.locator('[role=treeitem],[role=option],[role=radio]').filter({hasText:/^\W*Pharmacy/}); console.log("choices",await o.allInnerTexts()); await o.first().click(); await p.waitForTimeout(700);
const done=p.getByRole("button",{name:"Done"}); if(await done.count()) await done.last().click();
await d.getByRole("button",{name:/Record Payment/}).click(); await p.waitForTimeout(3500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(),"dialog open:",await d.count());
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"13-paid",bad); process.exit(0);
