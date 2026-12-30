import {open,dump} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(7000); try{ 
console.log("account options:",await p.getByRole("radio").evaluateAll(x=>x.map(e=>(e.parentElement?.innerText||"").replace(/\n/g," ").slice(0,90)+(e.getAttribute("aria-disabled")==="true"?" [off]":"")+(e.getAttribute("aria-checked")==="true"?" [chosen]":""))));
await p.getByRole("button",{name:"Admit Patient",exact:true}).click(); await p.waitForTimeout(4000); console.log("toast",await p.locator("[data-sonner-toast]").allInnerTexts(),p.url());
}catch(e){console.log("FAIL",e.message.slice(0,300))} if(bad.length)console.log(bad); await p.screenshot({path:"../../docs/screenshots/journey-r3-doctor-admitted.png"}); process.exit(0);
