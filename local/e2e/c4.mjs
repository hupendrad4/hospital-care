// A nurse uses a mesh from the theatre store, then removes it; more than the stock is refused.
import {as,B,F} from "./b0.mjs"; const [,,C]=process.argv;
await as("care-nurse",async(q,T,shot)=>{await q.goto(`${B}${F}/theatre/cases/${C}`);const add=q.getByRole("button",{name:"Record item"});await add.waitFor();
 const open=async()=>{await add.click();await q.getByRole("searchbox",{name:/Search stock/}).fill("mesh");const r=q.getByRole("radio",{name:/Hernia mesh/});await r.waitFor();await q.waitForTimeout(700);const label=(await q.locator("label",{hasText:"Hernia mesh"}).innerText()).replace(/\n+/g," / ");await r.check();return label};
 console.log("before:",await open());await q.getByLabel("Quantity").fill("13");await q.waitForTimeout(300);console.log("13 asked:",await q.getByRole("alert").allInnerTexts(),"save enabled:",await q.getByRole("button",{name:"Save item"}).isEnabled());
 await q.getByLabel("Quantity").fill("2");await q.getByLabel("Quantity").scrollIntoViewIfNeeded();await shot("surgery-stock");await q.getByRole("button",{name:"Save item"}).click();await q.waitForTimeout(1500);
 const row=q.getByRole("row",{name:/Hernia mesh/}).last();console.log("recorded:",(await row.innerText()).replace(/\s+/g," "));await row.scrollIntoViewIfNeeded();await shot("surgery-item");
 console.log("after using 2:",await open());await q.getByRole("button",{name:"Discard changes"}).click();
 await row.getByRole("button",{name:"Remove item"}).click();const d=q.locator("[role=dialog],[role=alertdialog]").last();await d.getByRole("textbox").fill("Test: opened but not used");await d.getByRole("button",{name:"Remove item"}).click();await q.waitForTimeout(1500);console.log("removed:",await T(),(await q.getByRole("row",{name:/Hernia mesh/}).last().innerText()).replace(/\s+/g," "));console.log("after removing:",await open());});
process.exit(0);
