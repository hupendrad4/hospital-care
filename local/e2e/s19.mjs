import {open,dump} from "./step.mjs"; const {p,bad}=await open(); const pick=async(l,re)=>{await p.getByRole("combobox",{name:l,exact:true}).click();await p.waitForTimeout(700);const o=p.getByRole("option");const t=await o.allInnerTexts();console.log(l,t.slice(0,8));await (re?o.filter({hasText:re}):o).first().click();await p.waitForTimeout(400)};
try{ await p.getByRole("textbox",{name:"Planned operation"}).pressSequentially("Appendix removal (test)",{delay:30}); await pick("Side",/not applicable|none|n\/a/i); await p.getByRole("textbox",{name:"Reason for surgery"}).pressSequentially("Fictional test case",{delay:30});
await pick("Surgeon",/Varma|Menon|Ashraf/); await pick("Anaesthetist",/^(?!Not).*/);
await p.getByRole("button",{name:"Request surgery"}).click(); await p.waitForTimeout(3500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts());
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"19-surgery-requested",bad); process.exit(0);
