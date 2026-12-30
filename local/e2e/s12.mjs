import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{ const d=p.getByRole("dialog",{name:"Collect Payment"});
await d.getByRole("radio",{name:"payment-method-cash"}).click(); await d.getByRole("button",{name:/Record Payment/}).click(); await p.waitForTimeout(3500);
console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(),"dialog open:",await d.count());
if(!(await d.count())){const c=p.getByRole("button",{name:/Complete Dispense|Complete/}); console.log("complete buttons",await c.allInnerTexts());}
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"12-paid",bad); process.exit(0);
