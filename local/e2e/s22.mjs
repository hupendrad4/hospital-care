import {open,dump} from "./step.mjs"; const {p,bad}=await open(); const m=p.locator("main"); const status=async()=>(await m.innerText()).match(/\n(Requested|Scheduled|Ready for theatre|In anaesthesia[^\n]*|Anaesthesia[^\n]*|In theatre|Operating|In progress|Recovery|Completed|In surgery)[^\n]*/i)?.[0].trim();
const next=()=>m.getByRole("region",{name:"Next step"}); const T0=Date.now();
try{ for(let i=0;i<9&&Date.now()-T0<75000;i++){
 const signs=m.getByRole("button",{name:/^Sign/}); 
 for(const c of await m.getByRole("checkbox",{name:"Confirmed"}).all()) if(await c.isEnabled()&&!(await c.isChecked())) await c.click();
 for(const c of await m.getByRole("radio",{name:"Confirmed"}).all()) if(await c.isEnabled()&&!(await c.isChecked())) await c.click();
 console.log(i,"status:",await status(),"| next:",(await next().innerText().catch(()=>"none")).replace(/\n/g," | "),"| sign buttons:",await signs.evaluateAll(b=>b.map(x=>x.innerText+(x.disabled?"(off)":""))));
 let did=false; for(const s of await signs.all()) if(await s.isEnabled()){await s.click();did=true;break}
 await p.waitForTimeout(1300); let d=p.locator("[role=dialog],[role=alertdialog]"); if(await d.count()){console.log("  dialog:",(await d.last().innerText()).replace(/\n/g," | ").slice(0,250)); await d.last().getByRole("button").filter({hasText:/^(Sign|Confirm|Yes|Continue)/}).last().click(); await p.waitForTimeout(1300)}
 const n=next().getByRole("button").filter({hasNotText:/cancel|release|return|back/i}); let moved=false; for(const b of await n.all()) if(await b.isEnabled()){console.log("  click:",await b.innerText()); await b.click(); moved=true; await p.waitForTimeout(1300); d=p.locator("[role=dialog],[role=alertdialog]"); if(await d.count()){console.log("  dialog:",(await d.last().innerText()).replace(/\n/g," | ").slice(0,250)); await d.last().getByRole("button").filter({hasNotText:/cancel|back|close/i}).last().click(); await p.waitForTimeout(1300)} break}
 if(!did&&!moved) break; }
}catch(e){console.log("FAIL",e.message.slice(0,400))} await p.screenshot({path:"../../docs/screenshots/journey-22-theatre.png",fullPage:true}); console.log("END",await status()); console.log("PROBLEMS",bad); console.log((await m.innerText()).slice(-1500)); process.exit(0);
