import {open,login,dump,ENC} from "./step.mjs"; const {p,bad}=await open(); try{
await p.goto(ENC+"/questionnaire/service_request?return_page=handover"); await p.waitForTimeout(2500);
if(p.url().includes("/login")){console.log("needed login");await login(p,"admin","admin");await p.goto(ENC+"/questionnaire/service_request?return_page=handover");}
await p.getByRole("button",{name:"Select activity definition"}).click(); await p.getByRole("combobox",{name:"Search activity definitions",exact:true}).pressSequentially("Complete Blood",{delay:60}); await p.waitForTimeout(2000);
await p.getByRole("tree").getByRole("checkbox",{name:/Complete Blood Count/}).first().click(); await p.waitForTimeout(500);
}catch(e){console.log("FAIL",e.message.slice(0,400))} await dump(p,"5-lab-order",bad); process.exit(0);
