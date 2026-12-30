// Reception books a bed, two people race for another, dates are respected.
import {as,B,F} from "./b0.mjs";
const board=async q=>{await q.goto(B+F+"/beds");await q.getByRole("button",{name:/DLX-01/}).waitFor();await q.waitForTimeout(600)};
const tile=(q,n)=>q.getByRole("button",{name:new RegExp("^"+n)}).first();
const fill=async(q,n,ph)=>{await tile(q,n[0]).click();const d=q.getByRole("dialog");await d.waitFor();const s=d.getByRole("button",{name:"Book for these dates"});if(await s.count())await s.click();await d.getByLabel("Patient's name").fill(n[1]);await d.getByLabel("Phone number").fill(ph);return d};
await as("care-reception",async(q,T,shot)=>{await board(q);await shot("board-reception");const d=await fill(q,["DLX-01","Sita Testpatient"],"9000000002");await shot("booking-form");await d.getByRole("button",{name:"Book this bed"}).click();await d.waitFor({state:"detached"});await q.waitForTimeout(700);console.log("booked:",await T(),"| tile:",(await tile(q,"DLX-01").innerText()).replace(/\n/g," / "),"| can press:",await tile(q,"DLX-01").isEnabled());await tile(q,"DLX-01").scrollIntoViewIfNeeded();await shot("board-booked");
 await q.getByLabel("From").fill("2027-01-10");await q.waitForTimeout(1500);console.log("10 Jan DLX-01:",(await tile(q,"DLX-01").innerText()).replace(/\n/g," / "),await tile(q,"DLX-01").isEnabled());});
const wait={};const gate=new Promise(r=>wait.go=r);let n=0;
const racer=u=>as(u,async(q,T)=>{await board(q);const d=await fill(q,["DLX-02","Race "+u],"9000000099");if(++n===2)wait.go();await Promise.race([gate,q.waitForTimeout(25000)]);await d.getByRole("button",{name:"Book this bed"}).click();await q.waitForTimeout(2000);console.log(u,"->",await T());});
await Promise.all([racer("care-reception"),racer("care-nurse")]);
process.exit(0);
