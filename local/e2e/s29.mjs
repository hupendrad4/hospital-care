import {open,dump} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(7000); const d=p.getByRole("dialog"); const m=p.locator("main");
const say=async t=>console.log(t,"| toast",await p.locator("[data-sonner-toast]").allInnerTexts(),"| dialog open",await d.count(),"|",(await m.innerText()).match(/CLM-\d+\s+([^\n]+)/)?.[1]);
try{
await m.getByRole("button",{name:"Mark as submitted"}).click(); await p.waitForTimeout(700); await d.getByRole("button",{name:"Mark as submitted"}).click(); await p.waitForTimeout(2500); await say("SUBMIT");
await m.getByRole("button",{name:"Record approval"}).click(); await p.waitForTimeout(800); console.log("form:",(await d.innerText()).replace(/\n+/g," | "));
await d.getByRole("textbox",{name:/^Approved on/}).fill("450"); await p.waitForTimeout(300);
await d.getByRole("button",{name:"Record approval"}).click(); await p.waitForTimeout(1500); await say("APPROVE WITHOUT EXPLAINING ₹3"); 
if(await d.count()){ console.log("message:",(await d.innerText()).replace(/\n+/g," | ").slice(-350)); await d.getByRole("button",{name:"Add deduction"}).click(); await p.waitForTimeout(600); }
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"29-claim-approval",bad); process.exit(0);
