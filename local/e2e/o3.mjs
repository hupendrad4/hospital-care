// Continues o2: already signed in. Finds the all-day doctor and books today.
import {open,root,B,F} from "./step.mjs"; const {b}=await open(); const c=await b.newContext({viewport:{width:390,height:844},storageState:"/private/tmp/claude-501/s/145023131473/scratchpad/patient.json"}); const q=await c.newPage(); q.setDefaultTimeout(8000);
const bad=[];q.on("response",async r=>{if(r.status()>=400)bad.push(r.status()+" "+r.url().slice(21,120)+" "+(await r.text().catch(()=>"")).slice(0,200))});
let i=5; const show=async n=>{await q.waitForTimeout(900);await q.screenshot({path:`${root}docs/screenshots/opd-patient-${++i}.png`});console.log(`\n[${i} ${n}]`,q.url().slice(70),"|",(await q.locator("body").innerText()).replace(/\n+/g," | ").slice(0,650))};
try{
 await q.goto(B+F);const card=q.locator("div,li,article").filter({hasText:"Anjana Varma"}).filter({has:q.getByText(/book appointment/i)}).last();await card.getByText(/book appointment/i).first().click();await show("doctor");
 const slots=q.getByRole("button",{name:/\d{1,2}:\d{2}/}).or(q.getByRole("radio",{name:/\d{1,2}:\d{2}/}));console.log("slots",await slots.count());await slots.last().click();await q.getByRole("button",{name:/^continue/i}).click();await show("patient");
 const add=q.getByRole("button",{name:/add|new|register/i}).or(q.getByRole("link",{name:/add|new|register/i})).first();if(await add.isVisible().catch(()=>false)){await add.click();await show("add")}
 console.log((await q.locator("main,form,[role=dialog]").first().ariaSnapshot()).slice(0,2500));
}catch(e){console.log("STOP",e.message.slice(0,300));await show("stop")}
console.log("PROBLEMS",bad);process.exit(0);
