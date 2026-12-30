import { createRequire } from "module"; const root=new URL("../../",import.meta.url).pathname;
const { chromium }=createRequire(root+"care_fe/package.json")("@playwright/test"); const b=await chromium.launch(); const F="/facility/0b375f8c-d6f9-476c-8255-117f24de3b73",B="http://localhost:4000";
const run=async([u,pw])=>{const p=await(await b.newContext({viewport:{width:1440,height:900}})).newPage(); const bad=[];p.on("response",r=>r.status()>=400&&bad.push(r.status()+" "+r.url()));
await p.goto(B+"/login");await p.getByRole("textbox",{name:/username/i}).fill(u);await p.getByLabel(/^password$/i).fill(pw);await p.getByRole("button",{name:/^sign in$/i}).click();await p.waitForURL(x=>!x.pathname.includes("login"));
await p.goto(B+F+"/patients");const i=p.locator('input[placeholder="Phone or ID"], input[role=combobox]').first();await i.click();await p.keyboard.type("9000000001",{delay:40});await p.waitForTimeout(3500);
console.log(u,"value=",await i.inputValue().catch(e=>e.message.slice(0,80)),"found=",await p.getByText("Ravi Testpatient").count(),bad);await p.screenshot({path:root+`docs/screenshots/search-${u}.png`})};
await Promise.all([["admin","admin"],["care-reception","Ohcn@123"]].map(x=>run(x).catch(e=>console.log(x[0],e.message.slice(0,200)))));await b.close();
