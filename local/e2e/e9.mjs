// Blood bank: the page of one request, and what the give-out and bedside boxes ask.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs"; const W=(q,n=1200)=>q.waitForTimeout(n); const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/new-blood-${n}.png`,fullPage:true});
const flat=async l=>(await l.innerText()).replace(/\n+/g," | "); const main=q=>q.locator("main").last();
await as("care-blood",async q=>{await q.goto(B+F+"/blood-bank");for(const n of ["Given out","Donors","Report"]){await q.getByRole("button",{name:n,exact:true}).first().click();await W(q);await pic(q,n.toLowerCase().replace(" ","-"))}
 await q.getByRole("button",{name:"Requests",exact:true}).first().click();await W(q);await q.locator("main a").filter({hasText:"Red cells"}).first().click();await W(q,2000);console.log("URL",q.url());const m=await flat(main(q));console.log(m.slice(m.indexOf("Red cells")).slice(0,2200));await pic(q,"request");
 console.log("buttons:",(await q.locator("main button").allInnerTexts()).join(" ; "));
 const g=q.getByRole("button",{name:"Give out",exact:true}).first();if(await g.count()&&await g.isEnabled()){await g.click();await W(q);console.log("give box:",await flat(q.getByRole("dialog")));await pic(q,"give")}});process.exit(0);
