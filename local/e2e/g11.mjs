// Clinic: no page speaks of parts that are off. Then the plan page on a phone in three languages.
import {open,root} from "./step.mjs"; const {b}=await open();
const C="http://localhost:4100",F="/facility/2e7ae53a-46cc-4b10-859e-f484606b53d0",H="http://localhost:4000",HF="/facility/0b375f8c-d6f9-476c-8255-117f24de3b73";
const enter=async(base,u,p,o)=>{const c=await b.newContext(o); const q=await c.newPage(); q.setDefaultTimeout(20000); q.bad=[]; q.on("pageerror",e=>q.bad.push(String(e).slice(0,150))); q.on("response",r=>{if(r.status()>=500||r.status()==403)q.bad.push(r.status()+" "+r.url().replace(/\?.*/,"").slice(21))});
 await q.goto(base+"/login"); await q.getByLabel("Username").fill(u); await q.getByLabel("Password",{exact:true}).fill(p); await q.getByRole("button",{name:/^sign in$/i}).click(); await q.waitForURL(x=>!x.pathname.includes("login")); return q};
const words=/\b(wards?|beds?|admissions?|admit(ted)?|discharged?|dispens\w*|pharmacy|specimens?|kitchen|theatre|ambulance|blood bank|insurance|location)\b/gi;
const visit=F+"/patient/2d17d1a6-6a8d-4ba0-9b01-220f14f33988/encounter/3b819cfb-6cea-422a-8537-9a4d450f87bf";
const pages=["updates","medicines","service_requests","files"].map(x=>visit+"/"+x);
const scan=async(who,list)=>{const q=await enter(C,who,who=="clinic"?"Ohcn@12345":"Ohcn@123",{viewport:{width:1366,height:850}});
 const menu=async()=>{for(const x of await q.locator("nav button[aria-expanded=false],[data-sidebar=menu-button][aria-expanded=false],[data-sidebar=menu-button][data-state=closed]").all())await x.click({timeout:1500}).catch(()=>{}); return q.evaluate(()=>[...document.querySelectorAll("a[href]")].map(a=>new URL(a.href).pathname))};
 const links=new Set(); for(const u of [F+"/overview",F+"/settings/general"]){await q.goto(C+u); await q.waitForLoadState("networkidle").catch(()=>{}); (await menu()).filter(x=>x.startsWith(F)).forEach(x=>links.add(x))}
 list=[...links,...list]; console.log(who,list.length,"pages");
 for(const u of list){q.bad.length=0; await q.goto(C+u); await q.waitForLoadState("networkidle").catch(()=>{}); await q.waitForTimeout(700); const t=await q.locator("body").innerText(); const w=[...new Set((t.match(words)||[]).map(x=>x.toLowerCase()))]; console.log(who,u.replace(F,"").replace(/patient\/.*encounter\/[^/]*/,"VISIT"),"|",/not found|went wrong/i.test(t)?"BROKEN ":"",w.join(","),"|",[...new Set(q.bad)].join(" ; "))}};
const phone=async()=>{const q=await enter(H,"admin","admin",{viewport:{width:390,height:844},hasTouch:true});
 for(const l of ["en","hi","mr"]){await q.evaluate(x=>localStorage.setItem("i18nextLng",x),l); await q.goto(H+HF+"/settings/plan"); await q.waitForLoadState("networkidle").catch(()=>{}); await q.waitForTimeout(1200); await q.screenshot({path:`${root}docs/screenshots/plan-phone-${l}.png`}); console.log("phone",l,"wider than screen:",await q.evaluate(()=>document.documentElement.scrollWidth>innerWidth),(await q.locator("main").first().innerText()).replace(/\n+/g," | ").slice(0,260))}};
await Promise.all([scan("clinic",pages),scan("clinic-doctor",pages),phone()]); process.exit(0);
