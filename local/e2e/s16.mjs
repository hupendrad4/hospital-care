import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByPlaceholder("Scan specimen ID").fill("RAVI-CBC-001"); const q=p.getByRole("spinbutton",{name:"Quantity"}); if(!(await q.inputValue())) await q.fill("3");
await p.getByRole("button",{name:"Collect",exact:true}).click(); await p.waitForTimeout(3500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts());
const c=p.getByRole("button",{name:"Create Report",exact:true}); await c.click(); await p.waitForTimeout(3500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts());
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"16-lab-report",bad); process.exit(0);
