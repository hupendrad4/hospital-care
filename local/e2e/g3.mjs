// The patient sends the insurance card; the insurance desk accepts it and gets the text for the insurer.
import {readFileSync} from "fs"; import {open,root,B,F} from "./step.mjs"; import {as} from "./b0.mjs";
const S="/private/tmp/claude-501/s/145023131473/scratchpad/"; const {b}=await open();
const c=await b.newContext({viewport:{width:390,height:844},hasTouch:true,storageState:S+"patient.json"}); const q=await c.newPage(); q.setDefaultTimeout(9000);
const bad=[];q.on("pageerror",e=>bad.push("CRASH "+e.message.slice(0,200)));q.on("response",async r=>{if(r.status()>=400)bad.push(r.status()+" "+r.url().slice(21,130)+" "+(await r.text().catch(()=>"")).slice(0,300))});
const show=async n=>{await q.waitForTimeout(1200);await q.screenshot({path:`${root}docs/screenshots/patient-ins-${n}.png`,fullPage:true});console.log(`\n[${n}]`,(await q.locator("body").innerText()).replace(/\n+/g," | ").slice(0,1100));console.log("too wide",await q.evaluate(()=>document.documentElement.scrollWidth>innerWidth))};
try{
  await q.goto(B+"/patient/bills"); await q.getByRole("tab",{name:"Insurance"}).or(q.getByRole("button",{name:"Insurance"})).first().click();
  await q.getByRole("button",{name:/Use my insurance/}).click(); await show("form");
  await q.locator("#insurance-card").setInputFiles({name:"card.jpg",mimeType:"image/jpeg",buffer:readFileSync(S+"card.jpg")});
  await q.locator("#insurance-member_number").fill("BANYAN-900100"); await q.locator("#insurance-reason").fill("Hernia operation"); await q.locator("#insurance-planned_on").fill("2027-01-12");
  await q.getByRole("checkbox").click(); await q.locator("form button[type=submit]").click(); await show("sent");
}catch(e){console.log("STOP",e.message.slice(0,300));await show("stop")}
console.log("PROBLEMS",bad); await c.close();
await as("care-insurance",async(p,T,shot)=>{
  await p.goto(B+F+"/insurance/requests"); await p.getByRole("link",{name:/Sita/}).first().waitFor(); await shot("ins-requests"); console.log((await p.locator("main").last().innerText()).replace(/\n+/g," | "));
  await p.getByRole("link",{name:/Sita/}).first().click(); await p.getByText("Member number").waitFor(); await p.waitForTimeout(800); await shot("ins-request",true);
  console.log(p.url(),(await p.locator("main").last().innerText()).replace(/\n+/g," | "));
  const card=await p.getByRole("link",{name:/photo of the card/}).getAttribute("href"); console.log("card",(await p.request.get(card)).status());
  await p.getByRole("button",{name:"Accept",exact:true}).click(); await p.waitForTimeout(800); await shot("ins-accept",true); console.log((await p.getByRole("dialog").innerText()).replace(/\n+/g," | "));
});
process.exit(0);
