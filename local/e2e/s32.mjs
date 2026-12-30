import {open,dump,B,F} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(7000); const d=p.getByRole("dialog"); const m=p.locator("main");
const say=async t=>console.log(t,"| toast",await p.locator("[data-sonner-toast]").allInnerTexts(),"| dialog open",await d.count(),"|",(await m.innerText()).match(/CLM-\d+\s+([^\n]+)/)?.[1]);
try{
await d.getByRole("button",{name:"Record approval"}).click(); await p.waitForTimeout(2500); await say("APPROVE");
await m.getByRole("button",{name:/settlement|payment/i}).first().click(); await p.waitForTimeout(800); console.log(await d.ariaSnapshot());
await d.getByRole("textbox",{name:"Bank or payment reference"}).fill("TEST-NEFT-001"); await d.getByRole("button").filter({hasText:/record|save/i}).last().click(); await p.waitForTimeout(3000); await say("SETTLE");
if(await d.count()) console.log((await d.innerText()).slice(-300)); console.log((await m.innerText()).match(/Amounts[\s\S]*?Document checklist/)?.[0].replace(/\n+/g," | "));
await p.screenshot({path:"../../docs/screenshots/journey-32-claim-settled.png",fullPage:true});
}catch(e){console.log("FAIL",e.message.slice(0,500))} if(bad.length)console.log("PROBLEMS",bad); process.exit(0);
