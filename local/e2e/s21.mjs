import {open,dump} from "./step.mjs"; const {p,bad}=await open(); const d=p.getByRole("dialog",{name:"Book theatre"}); const act=async()=>{await d.getByRole("button",{name:"Book theatre"}).click(); await p.waitForTimeout(2500)};
try{ await d.getByRole("combobox",{name:"Theatre"}).click(); await p.waitForTimeout(500); await p.getByRole("option",{name:"Operation Theatre"}).click();
await d.getByLabel("Start").fill("2026-12-28T13:30"); await d.getByLabel("End").fill("2026-12-28T14:00"); await act(); console.log("SURGEON CLASH ->",await d.count()?(await d.innerText()).replace(/\n/g," | ").slice(-220):"BOOKED (bug)");
if(await d.count()){await d.getByLabel("Start").fill("2026-12-28T11:30"); await d.getByLabel("End").fill("2026-12-28T12:00"); await act(); console.log("ROOM CLASH ->",await d.count()?(await d.innerText()).replace(/\n/g," | ").slice(-220):"BOOKED (bug)");}
if(await d.count()){await d.getByLabel("Start").fill("2026-12-28T18:20"); await d.getByLabel("End").fill("2026-12-28T19:00"); await act(); console.log("FREE SLOT dialog open:",await d.count());}
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"21-booked",bad); process.exit(0);
