import {open,dump} from "./step.mjs"; const {p,bad}=await open(); p.setDefaultTimeout(7000); const d=p.getByRole("dialog"); const m=p.locator("main"); const T=()=>p.locator("[data-sonner-toast]").allInnerTexts();
const say=async t=>console.log(t,"| toast",await T(),"| dialog open",await d.count(),"|",(await m.innerText()).match(/CLM-\d+\s+([^\n]+)/)?.[1]);
try{
const small=await p.screenshot({clip:{x:300,y:100,width:400,height:200}});
await p.locator('input[type=file][aria-label="File for Claim form"]').setInputFiles({name:"test-claim-form.png",mimeType:"image/png",buffer:small}); await p.waitForTimeout(3000); console.log("UPLOAD",await T(),"open link:",await m.getByRole("button",{name:/^Open /}).allInnerTexts());
for(const n of ["Identity proof","Policy card","Discharge summary","Final bill"]){await m.getByRole("combobox",{name:"Status of "+n}).click(); await p.getByRole("option",{name:/received/i}).click(); await p.waitForTimeout(1000);}
console.log("statuses",await m.getByRole("combobox",{name:/^Status of/}).allInnerTexts());
await m.getByRole("button",{name:"Mark as submitted"}).click(); await p.waitForTimeout(600); await d.getByRole("button",{name:"Mark as submitted"}).click(); await p.waitForTimeout(2500); await say("SUBMIT");
await m.getByRole("button",{name:"Record approval"}).click(); await p.waitForTimeout(800); 
await d.getByRole("textbox",{name:/^Approved on/}).fill("450"); await d.getByRole("button",{name:"Record approval"}).click(); await p.waitForTimeout(1500); await say("APPROVE, SHORTFALL UNEXPLAINED");
if(await d.count()) await d.getByRole("button",{name:"Add deduction"}).click(); await p.waitForTimeout(600);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"31-claim-approval",bad); process.exit(0);
