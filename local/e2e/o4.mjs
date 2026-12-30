// The journey: phone books, tablet marks arrival, TV shows and speaks, doctor calls and finishes.
import {as,B,F} from "./b0.mjs"; import {open,root} from "./step.mjs"; const {b}=await open(); const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/opd-${n}.png`});
const NAME="Sunita Demo "+["Rose","Lily","Maya","Tara","Uma","Usha"][Date.now()%6]; const L=(...a)=>console.log(...a);
const c=await b.newContext({viewport:{width:390,height:844},storageState:"/private/tmp/claude-501/s/145023131473/scratchpad/patient.json"}); const q=await c.newPage(); q.setDefaultTimeout(8000);
const bad=[];q.on("response",async r=>{if(r.status()>=400)bad.push(r.status()+" "+r.url().slice(21,120)+" "+(await r.text().catch(()=>"")).slice(0,200))});
const tvc=await b.newContext({viewport:{width:1920,height:1080}});const tv=await tvc.newPage();await tv.addInitScript(()=>{window.said=[];const v=[{lang:"hi-IN",name:"t"}];speechSynthesis.getVoices=()=>v;window.SpeechSynthesisUtterance=function(t){this.text=t};speechSynthesis.speak=u=>{said.push(u.text);setTimeout(()=>u.onend&&u.onend(),50)}});
try{
 await q.goto(B+F);const card=q.locator("div,li,article").filter({hasText:"Anjana Varma"}).filter({has:q.getByText(/book appointment/i)}).last();await card.getByText(/book appointment/i).first().click();
 const slots=q.getByRole("button",{name:/\d{1,2}:\d{2}/}).or(q.getByRole("radio",{name:/\d{1,2}:\d{2}/}));await slots.first().waitFor();await pic(q,"book-time");await slots.last().click();await q.getByRole("button",{name:/^continue/i}).click();
 await q.getByRole("button",{name:/add.*patient|add.*member|new patient/i}).or(q.getByRole("link",{name:/add.*patient|add.*member|new patient/i})).first().click();
 await q.getByRole("textbox",{name:/name/i}).fill(NAME);await q.getByText("Female",{exact:true}).click();await q.getByRole("spinbutton").or(q.getByRole("textbox",{name:/^age/i})).last().fill("46");await pic(q,"book-new");
 await q.getByRole("button",{name:/register patient/i}).click();await q.waitForURL(/confirm/);await q.waitForTimeout(800);await pic(q,"book-confirm");
 await q.getByRole("button",{name:/confirm|book/i}).last().click();await q.waitForURL(/success/);await q.waitForTimeout(800);await pic(q,"book-done");L("BOOKED",(await q.locator("body").innerText()).replace(/\n+/g," | ").slice(0,300));
}catch(e){L("PHONE STOP",e.message.slice(0,250),q.url());await pic(q,"stop")}
L("phone problems",bad);
await tv.goto(process.argv[2]);await tv.waitForTimeout(1500);await tv.locator("#sound").click();
await as("care-reception",async r=>{await r.setViewportSize({width:820,height:1180});await r.goto(B+F+"/opd");const card=()=>r.getByRole("listitem").filter({hasText:NAME});
 await card().waitFor();L("RECEPTION sees:",(await card().innerText()).replace(/\n+/g," | "));await pic(r,"reception-1");
 await card().getByRole("button",{name:"Patient has come"}).click();await card().getByRole("button",{name:"Call patient"}).waitFor();const label=(await card().innerText()).split("\n")[0];L("TOKEN",label);
 await tv.waitForTimeout(4500);L("TV next has token:",(await tv.locator(".board",{hasText:"Anjana"}).innerText()).includes(label));
 await card().getByRole("button",{name:"Call patient"}).click();const d=r.getByRole("dialog");await d.waitFor();L("ASKS",(await d.innerText()).replace(/\n+/g," | "));await pic(r,"reception-ask");await d.getByRole("button",{name:/yes/i}).click();await card().getByRole("button",{name:"Done"}).waitFor();
 await tv.waitForTimeout(5500);await pic(tv,"tv-called");L("TV now:",(await tv.locator(".board",{hasText:"Anjana"}).innerText()).replace(/\n+/g," | "),"| highlighted:",await tv.locator(".called").count(),"| said:",await tv.evaluate(()=>said));
 await card().getByRole("button",{name:"Done",exact:true}).click();await card().waitFor({state:"detached"});await tv.waitForTimeout(4500);L("TV after done has token:",(await tv.locator(".board",{hasText:"Anjana"}).innerText().catch(()=>"")).split("\n").includes(label));
 await r.getByRole("button",{name:/finished/i}).click();L("FINISHED list has patient:",await card().count());
 // walk-in without booking
 await r.getByRole("button",{name:"New token"}).click();const w=r.getByRole("dialog");await w.getByRole("textbox").fill("9000077001");await w.getByRole("button",{name:"Next"}).click();await w.getByRole("button",{name:NAME}).waitFor();await pic(r,"walk-1");await w.getByRole("button",{name:NAME}).click();await w.getByRole("button",{name:/Binu/}).click();await w.getByText("Token number").first().waitFor();await pic(r,"walk-2");L("WALK-IN",(await w.innerText()).replace(/\n+/g," | "));
});
process.exit(0);
