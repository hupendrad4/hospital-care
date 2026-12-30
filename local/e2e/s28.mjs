import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{ const d=p.getByRole("dialog",{name:"New claim"});
await d.getByRole("checkbox").first().click(); await p.waitForTimeout(500); console.log((await d.innerText()).match(/Total to claim[^\n]*/)?.[0]);
await d.getByRole("button",{name:"Create draft"}).click(); await p.waitForTimeout(3000); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(),"dialog open",await d.count());
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"28-claim-draft",bad); process.exit(0);
