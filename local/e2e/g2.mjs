// A patient sees the bill, pays online, and sends the insurance card. On a phone.
import {open,root,B} from "./step.mjs"; const {b}=await open(); const c=await b.newContext({viewport:{width:390,height:844},hasTouch:true}); const q=await c.newPage(); q.setDefaultTimeout(12000);
const bad=[];q.on("pageerror",e=>bad.push("CRASH "+e.message.slice(0,200)));q.on("response",async r=>{if(r.status()>=400)bad.push(r.status()+" "+r.url().slice(21,130)+" "+(await r.text().catch(()=>"")).slice(0,200))});
let i=0; const show=async n=>{await q.waitForTimeout(1300);await q.screenshot({path:`${root}docs/screenshots/patient-pay-${++i}.png`,fullPage:true});console.log(`\n[${i} ${n}]`,q.url().slice(21),"|",(await q.locator("body").innerText()).replace(/\n+/g," | ").slice(0,900));console.log("too wide",await q.evaluate(()=>document.documentElement.scrollWidth>innerWidth))};
try{
  await q.goto(B+"/login"); await show("login");
  const tab=q.getByRole("tab",{name:/patient/i}).or(q.getByRole("button",{name:/patient/i})).first(); if(await tab.count())await tab.click();
  const phone=q.locator("input[type=tel]").first(); await phone.click(); await phone.pressSequentially("9000000002",{delay:40});
  await q.getByRole("button",{name:/otp|send|continue|next/i}).first().click(); await q.waitForTimeout(1500);
  await q.getByLabel(/5-digit code/).first().click(); await q.keyboard.type("45612",{delay:80}); await q.waitForTimeout(600);
  const v=q.getByRole("button",{name:/verify|login|sign in|continue/i}).first(); if(await v.isVisible().catch(()=>false)&&await v.isEnabled().catch(()=>false))await v.click();
  await show("signed in");
  await q.goto(B+"/patient/bills"); await show("bills");
  if(process.argv[2]!=="ins"){
    await q.goto(B+"/patient/bills/3fe17ac6-24a8-4805-b383-fff3d30027b1"); await show("bill");
    await q.getByRole("button",{name:/pay/i}).first().click(); await q.waitForURL(/4199/); await show("payment company");
    await q.getByRole("link",{name:"Pay"}).click(); await q.getByText("Payment done").waitFor(); await q.goto(B+"/patient/bills/3fe17ac6-24a8-4805-b383-fff3d30027b1"); await q.waitForTimeout(5000); await show("back");
    await q.goto(B+"/patient/bills");
  }
  await q.getByRole("button",{name:/insurance/i}).or(q.getByRole("tab",{name:/insurance/i})).first().click(); await show("insurance");
}catch(e){console.log("STOP",e.message.slice(0,400));await show("stop")}
console.log("PROBLEMS",bad);await c.storageState({path:"/private/tmp/claude-501/s/145023131473/scratchpad/patient.json"});process.exit(0);
