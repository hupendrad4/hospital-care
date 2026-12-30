// Overview per role, dark mode, phone size. Part a or b.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs";
const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/look-${n}.png`});
const go=async(q,u,n)=>{await q.goto(B+F+u);await q.waitForLoadState("networkidle",{timeout:4000}).catch(()=>{});await q.waitForTimeout(700);await pic(q,n)};
if(process.argv[2]==="a") await as("admin",async q=>{await go(q,"/overview","ov-admin");
 await q.evaluate(()=>document.documentElement.classList.add("dark"));await q.waitForTimeout(400);await pic(q,"ov-dark");
 await q.evaluate(()=>document.documentElement.classList.remove("dark"));
 await q.setViewportSize({width:390,height:844});await q.waitForTimeout(800);console.log("phone overflow px:",await q.evaluate(()=>document.documentElement.scrollWidth-innerWidth));await pic(q,"ov-phone")});
else {await as("care-nurse",async q=>{await go(q,"/overview","ov-nurse");console.log("nurse sees money or bed figures:",await q.getByText("Collected").count()+await q.getByText("beds are free").count());await go(q,"/duty","duty")});
 await as("care-accounts",async q=>go(q,"/overview","ov-accounts"))}
process.exit(0);
