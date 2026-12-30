import {open,dump,B,F,ENC} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("dialog").getByRole("button",{name:"Close"}).last().click(); await p.waitForTimeout(1500);
const c=p.getByRole("button",{name:/Complete Dispense/}); console.log("complete:",await c.count()); await c.first().click(); await p.waitForTimeout(2000);
const dl=p.locator("[role=dialog],[role=alertdialog]"); if(await dl.count()){console.log("confirm:",(await dl.last().innerText()).slice(0,300)); await dl.last().getByRole("button",{name:/confirm|complete|continue/i}).last().click(); await p.waitForTimeout(2500);}
console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts()); await p.screenshot({path:"../../docs/screenshots/journey-14-dispensed.png"});
}catch(e){console.log("FAIL",e.message.slice(0,400)); console.log((await p.locator("main").innerText()).slice(0,900))}
const {id}=await (async()=>({id:process.argv[2]}))(); await p.goto(ENC.replace(/\/patient.*/,"")+`/services/f255a59e-7061-4bc7-93e1-3b2d521abf85/requests/${id}`); await p.waitForTimeout(3000);
await dump(p,"14-lab-request",bad); process.exit(0);
