// GST, full accounts and online payments, as the accountant sees them.
import {as,B,F} from "./b0.mjs";
await as("care-accounts",async(q,T,shot)=>{
  await q.goto(B+F+"/books");
  for(const name of ["Full accounts","GST","Online payments"]){
    await q.getByRole("button",{name,exact:true}).or(q.getByRole("tab",{name,exact:true})).first().click(); await q.waitForTimeout(2500);
    await shot("books-"+name.split(" ")[0].toLowerCase(),true);
    console.log(`\n[${name}]`,(await q.locator("main").last().innerText()).replace(/\n+/g," | ").slice(0,3000));
    await q.setViewportSize({width:390,height:844}); await q.waitForTimeout(500); await shot("books-phone-"+name.split(" ")[0].toLowerCase(),true);
    console.log("too wide",await q.evaluate(()=>document.documentElement.scrollWidth>innerWidth)); await q.setViewportSize({width:1380,height:850});
  }
});
process.exit(0);
