// What the administrator can do: tax on prices, the four account pages, the list of online payments, Hindi.
import {as,B,F} from "./b0.mjs";
await as("admin",async(q,T,shot)=>{
  const tab=async(n)=>{await q.getByRole("button",{name:n,exact:true}).first().click();await q.waitForTimeout(1500)}; const say=async(n,k=1200)=>console.log(`\n[${n}]`,(await q.locator("main").last().innerText()).replace(/\n+/g," | ").slice(150,150+k));
  await q.goto(B+F+"/books"); await tab("GST"); await tab("Tax on our prices"); await shot("gst-items",true); await say("items");
  await q.getByRole("checkbox").nth(1).click(); await q.getByRole("button",{name:/Set tax for/}).click(); await q.waitForTimeout(900); await shot("gst-set"); console.log((await q.getByRole("dialog").innerText()).replace(/\n+/g," | ")); await q.keyboard.press("Escape");
  await tab("Full accounts"); for(const n of ["What we own and owe","All accounts","Accountant's entries","Closed months"]){await tab(n);await shot("acc-"+n.split(" ")[0].toLowerCase().replace("'",""),true);await say(n,1500)}
  await tab("Online payments"); await shot("online-list",true); await say("online");
  await q.goto(B+F+"/billing/invoices/9a2fba41-705f-410a-9b4b-3934db8a42fc"); await q.getByText("INV-208").first().waitFor(); await q.waitForTimeout(1500); await shot("bill-head"); await say("bill",500);
  await q.evaluate(()=>{for(const k of Object.keys(localStorage))if(/i18n|lang/i.test(k))console.log(k)}); await q.evaluate(()=>localStorage.setItem("i18nextLng","hi")); await q.goto(B+F+"/books"); await q.waitForTimeout(2500); await q.getByRole("button",{name:"GST"}).first().click(); await q.waitForTimeout(1500); await shot("gst-hi",true); await say("hindi",900);
});
process.exit(0);
