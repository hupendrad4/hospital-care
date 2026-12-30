import {open} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(6000); const m=p.locator("main");
try{ await m.locator("select").filter({has:p.locator("option",{hasText:"General Medicine"})}).first().selectOption({label:"General Medicine"}); await p.waitForTimeout(700);
await p.getByRole("button",{name:"Admit Patient",exact:true}).click(); await p.waitForTimeout(4500); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(),p.url()); if(/admission/.test(p.url())) console.log((await m.innerText()).match(/[^\n]*(required|Choose what)[^\n]*/g));
}catch(e){console.log("FAIL",e.message.slice(0,400))} if(bad.length)console.log(bad); await p.screenshot({path:"../../docs/screenshots/journey-r6-doctor-admitted.png"}); process.exit(0);
