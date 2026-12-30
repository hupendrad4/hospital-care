// Pictures of the main screens in the present look. Usage: node t1.mjs <prefix>
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; const pre=process.argv[2]||"look"; const W=(q,n)=>q.waitForTimeout(n);
const P="685d6a56-51d5-4d38-96e1-2cec2d688b15",E="4131f654-7643-43ae-8f6b-78c2d3e01af3";
const see=async(q,n,u,o={})=>{await q.goto(B+F+u);await q.waitForLoadState("networkidle",{timeout:5000}).catch(()=>{});await W(q,700);if(o.click){await q.getByRole("button",{name:o.click}).first().click().catch(()=>console.log("no",o.click));await W(q,1000)}await q.screenshot({path:`${root}docs/screenshots/${pre}-${n}.png`})};
const list={admin:[["overview","/overview"],["beds","/beds"],["reports","/reports"],["books","/books"],["blood","/blood-bank"],["theatre","/theatre"]],
"care-nurse":[["patient",`/patient/${P}/encounter/${E}/updates`],["encounters","/encounters/patients/all"],["appointments","/appointments"],["duty","/staff-duty"],["tab-overview","/overview"],["search","/patients"]],
"care-kitchen":[["kitchen","/kitchen"]],"care-billing":[["billing","/billing/account"],["insurance","/insurance"]]};
await Promise.all(Object.entries(list).map(([u,l])=>as(u,async q=>{for(const [n,x,o] of l)await see(q,n,x,o)})));process.exit(0);
