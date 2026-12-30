// Reception admits a patient into a bed. node c1.mjs <patient id> <birth year> <last phone digit> <bed>
import {as,B,F} from "./b0.mjs"; const [,,ID,Y,P,BED]=process.argv;
await as("care-reception",async(q,T,shot)=>{
 await q.goto(`${B}${F}/patients/home?phone_number=%2B91900000000${P}&year_of_birth=${Y}&partial_id=${ID.slice(0,5)}`);await q.waitForTimeout(2500);await shot("desk-home-"+P);
 console.log("home:",(await q.locator("main").innerText()).replace(/\n+/g," | ").slice(0,700));
 await q.goto(`${B}${F}/patients/admission?phone_number=%2B91900000000${P}&year_of_birth=${Y}&partial_id=${ID.slice(0,5)}`);
 await q.getByRole("button",{name:/select bed/i}).click();const d=q.getByRole("dialog");await d.getByRole("button",{name:new RegExp("^"+BED)}).first().click();await d.getByRole("button",{name:"Use this bed"}).click();await d.waitFor({state:"detached"});
 console.log("care team row shown:",await q.getByText("Care team",{exact:true}).count());
 await q.locator("select",{has:q.locator("option",{hasText:"General Medicine"})}).first().selectOption({label:"General Medicine"});await q.waitForTimeout(500);await shot("desk-form-"+P);
 const o=q.getByRole("radio",{name:/System Default/}).first();if(await o.count())await o.click();
 await q.locator("main button").last().click();await q.waitForURL(/encounter\//,{timeout:15000});await q.waitForTimeout(3500);await shot("desk-after-"+P);
 console.log("admitted:",await T(),q.url().slice(21));console.log("page:",(await q.locator("main").innerText()).replace(/\n+/g," | ").slice(0,900));
 console.log("buttons:",(await q.locator("main button").allInnerTexts()).filter(Boolean).slice(0,30).join(", "));
});
process.exit(0);
