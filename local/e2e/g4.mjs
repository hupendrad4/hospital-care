// Accept as a new policy, prepare an approval, take the text for the insurer.
import {as,B,F} from "./b0.mjs";
await as("care-insurance",async(p,T,shot)=>{
  if(process.argv[2]!=="text"){
  await p.goto(B+F+"/insurance/requests"); await p.getByRole("link",{name:/Sita/}).first().click();
  await p.getByRole("button",{name:"Accept",exact:true}).click(); const d=p.getByRole("dialog"); await d.getByLabel("Member number").waitFor(); await p.waitForTimeout(900); await shot("ins-accept",true);
  console.log((await d.innerText()).replace(/\n+/g," | "));
  await d.getByLabel(/^Valid from/).fill("2026-06-01"); await d.getByLabel(/^Valid to/).fill("2027-05-31"); await d.getByLabel(/^Sum insured/).fill("500000");
  const dia=d.getByLabel(/^Diagnosis/); if(await dia.count()){await dia.fill("Inguinal hernia");await d.getByLabel(/^Requested amount/).fill("45000");}
  await d.getByLabel(/^Message to the patient/).fill("Your card is fine. Bring the original.");
  await d.getByRole("button",{name:"Accept",exact:true}).click(); await p.waitForTimeout(2500); await shot("ins-accepted",true); console.log(await T(),(await p.locator("main").last().innerText()).replace(/\n+/g," | "));
  }
  await p.goto(B+F+"/insurance/preauthorizations"); await p.waitForTimeout(1500); await p.locator("main tr,main li").filter({hasText:/Draft|Submitted|Asked/}).locator("a[href*='preauthorizations/']").first().click(); await p.waitForTimeout(1500);
  await p.getByRole("button",{name:"Text to send"}).click(); await p.waitForTimeout(1500); await shot("ins-text",true); console.log(p.url(),(await p.getByRole("dialog").innerText()).replace(/\n+/g," | "),"\nTEXT",await p.getByRole("dialog").locator("textarea").inputValue());
});
process.exit(0);
