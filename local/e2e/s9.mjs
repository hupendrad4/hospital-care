import {open,dump,B,F,PID} from "./step.mjs"; const {p,bad}=await open(); try{
await p.locator('button[role="combobox"]').filter({hasText:"eg. 1-0-1"}).click(); await p.getByPlaceholder("Type eg. 1-0-1").pressSequentially("1-1-1",{delay:80}); await p.waitForTimeout(700);
console.log("freq",await p.getByRole("option").allInnerTexts()); await p.getByRole("option").first().click();
const d=p.getByRole("textbox",{name:"Duration"}); await d.click(); await d.fill("5 days"); await p.locator('[data-slot="popover-content"]').getByRole("button",{name:"5 days",exact:true}).click(); await p.waitForTimeout(400);
await p.screenshot({path:"../../docs/screenshots/journey-9-prescription.png"});
await p.getByRole("button",{name:"Save Changes"}).click(); await p.waitForTimeout(3500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(), p.url().split("/").pop());
}catch(e){console.log("FAIL",e.message.slice(0,400))} if(bad.length)console.log(bad); process.exit(0);
