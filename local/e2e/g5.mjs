// The billing desk shows the patient a code to pay online.
import {as,B,F} from "./b0.mjs";
await as("care-billing",async(q,T,shot)=>{
  await q.goto(B+F+"/billing/invoices/9a2fba41-705f-410a-9b4b-3934db8a42fc"); const p=q.getByRole("button",{name:"Pay online"}).first(); await p.waitFor({timeout:20000}); await shot("bill-online");
  await p.click(); const d=q.getByRole("dialog"); await d.waitFor(); await q.waitForTimeout(2500); await shot("bill-online-code"); console.log((await d.innerText()).replace(/\n+/g," | "));
  const link=await d.getByRole("link").first().getAttribute("href"); console.log(link);
  const n=await q.context().newPage(); await n.goto(link+"/done"); await n.close();
  await q.waitForTimeout(9000); await shot("bill-online-paid"); console.log((await d.innerText().catch(()=>"closed")).replace(/\n+/g," | ")); console.log((await q.locator("main").last().innerText()).replace(/\n+/g," | ").slice(0,900));
});
process.exit(0);
