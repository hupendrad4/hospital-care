import {open,dump} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(8000);
try{
await p.getByPlaceholder("Enter the discharge summary advice").fill("Test advice: rest for 5 days. Fictional patient.");
await p.getByRole("combobox").filter({hasText:"Select discharge disposition"}).click(); await p.getByRole("option",{name:"Home",exact:true}).click();
await p.getByRole("button",{name:"Save Changes"}).click(); await p.waitForTimeout(4000); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts());
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"34-discharged",bad); process.exit(0);
