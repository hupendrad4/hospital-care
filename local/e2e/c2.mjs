// The reports, as the administrator, accounts, the store manager, and people without access.
import {as,B,F} from "./b0.mjs"; const go=async(q,w)=>{await q.goto(B+F+"/reports");await q.getByRole("heading",{name:"Reports"}).waitFor();if(w)await q.getByText(w).first().waitFor();await q.waitForTimeout(700)};
const text=async q=>(await q.locator("main").innerText()).replace(/\n+/g," | ");
await Promise.all([
as("care-admin",async(q,T,shot)=>{await go(q,"Beds in use now");await shot("report-hospital",true);console.log("hospital:",(await text(q)).slice(0,600));
 await q.getByRole("listitem",{name:/Admissions \d+, Discharges/}).last().hover();await q.waitForTimeout(300);await shot("report-hover");
 await q.getByRole("button",{name:"Money"}).click();await q.getByText("Who paid").waitFor();await q.waitForTimeout(500);await shot("report-money",true);
 await q.getByRole("button",{name:"Last 12 months"}).click();await q.waitForTimeout(2000);await shot("report-money-year",true);
 const [dl]=await Promise.all([q.waitForEvent("download"),q.getByRole("button",{name:"Download for Excel"}).click()]);console.log("file:",dl.suggestedFilename());
 await q.getByRole("button",{name:"Stock"}).click();await q.getByText("Items to order").waitFor();await q.waitForTimeout(500);await q.getByRole("searchbox").fill("bone screw");await q.getByRole("button",{name:/^Set low level/}).first().click();await q.getByLabel(/Show as low/).fill("50");await q.getByRole("button",{name:"Save",exact:true}).click();await q.waitForTimeout(1200);console.log("level:",await T());await q.getByRole("searchbox").fill("");await q.waitForTimeout(400);await shot("report-stock",true);console.log("stock:",(await text(q)).slice(0,700));}),
as("care-accounts",async q=>{await go(q,"Beds in use now");console.log("accounts tabs:",await q.getByRole("group",{name:"Report"}).innerText())}),
as("care-store",async q=>{await go(q,"Items to order");console.log("store tabs:",await q.getByRole("group",{name:"Report"}).innerText())}),
as("care-nurse",async(q,T,shot)=>{await q.goto(B+F+"/reports");await q.waitForTimeout(3000);await shot("report-refused");console.log("nurse:",(await text(q)).slice(0,300))})]);
process.exit(0);
