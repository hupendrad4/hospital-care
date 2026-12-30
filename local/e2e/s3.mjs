import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{ const d=p.getByRole("dialog",{name:"Select Bed"});
await d.locator('[role=radio]:not([aria-disabled=true])').first().click(); await p.waitForTimeout(700); console.log((await d.innerText()).slice(-260));
await d.getByRole("button",{name:"Done"}).click(); await p.getByRole("radio",{name:"Create New Account"}).click(); await p.waitForTimeout(800);
await p.screenshot({path:"../../docs/screenshots/journey-3-ready-to-admit.png"});
await p.getByRole("button",{name:"Admit Patient",exact:true}).click(); await p.waitForTimeout(3500);}catch(e){console.log("FAIL",e.message.slice(0,300))} await dump(p,"4-admitted",bad); process.exit(0);
