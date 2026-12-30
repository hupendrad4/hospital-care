// A patient books on a phone, step by step. Fictional number.
import {open,root,B,F} from "./step.mjs"; const {b}=await open(); const c=await b.newContext({viewport:{width:390,height:844},hasTouch:true}); const q=await c.newPage(); q.setDefaultTimeout(9000);
const bad=[];q.on("response",async r=>{if(r.status()>=400)bad.push(r.status()+" "+r.url().slice(21,120)+" "+(await r.text().catch(()=>"")).slice(0,160))});
let i=0; const show=async n=>{await q.waitForTimeout(1100);await q.screenshot({path:`${root}docs/screenshots/opd-patient-${++i}.png`});console.log(`\n[${i} ${n}]`,q.url().slice(21),"|",(await q.locator("body").innerText()).replace(/\n+/g," | ").slice(0,520))};
try{
 await q.goto(B+F);await q.getByText("Demo General Hospital").first().waitFor({timeout:20000});await show("hospital");
 await q.getByRole("link",{name:/book/i}).or(q.getByRole("button",{name:/book/i})).first().click();await show("after book");
 const phone=q.locator("input[type=tel]").first(); if(await phone.count()){await phone.click();await phone.pressSequentially("9000077001",{delay:40});await q.getByRole("button",{name:/otp|send|continue|next/i}).first().click();await show("code");
  const otp=q.locator("input").last();await otp.click();await q.keyboard.type("45612",{delay:80});await show("typed code");const v=q.getByRole("button",{name:/verify|login|sign in|continue/i}).first();if(await v.isVisible().catch(()=>false)&&await v.isEnabled().catch(()=>false))await v.click();await show("signed in")}
}catch(e){console.log("STOP",e.message.slice(0,300));await show("stop")}
console.log("PROBLEMS",bad);await c.storageState({path:"/private/tmp/claude-501/s/145023131473/scratchpad/patient.json"});process.exit(0);
