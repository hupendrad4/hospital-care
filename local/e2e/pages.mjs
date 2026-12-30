// View-only browser check. Usage: node pages.mjs   (logs in as three demo roles in parallel)
import { createRequire } from "module"; import fs from "fs";
const root = new URL("../../", import.meta.url).pathname;
const { chromium } = createRequire(root + "care_fe/package.json")("@playwright/test");
const F="/facility/0b375f8c-d6f9-476c-8255-117f24de3b73", M="36eda95f-e8ec-4d50-b704-b1b91a680bbb", N="b0977158-912f-4e31-9318-3b02d7924061";
const extra={
 "chart-maya":`${F}/patient/${M}/encounter/539e3f6d-1956-49ea-9966-a64885db7407/updates`,
 "chart-nila-inpatient":`${F}/patient/${N}/encounter/0c67a09b-e42c-46d0-b0cf-569fe1e027f8/updates`,
 "invoice":`${F}/billing/invoices/91006ddc-1380-4121-aeec-794ef0cb6d5c`,
 "theatre-case":`${F}/theatre/cases/217b1395-0dfe-5ef5-b90c-8ac1117370ea`,
 "insurance-claim":`${F}/insurance/claims/f8dc8746-eddd-49b0-8ac0-942b0c87ab84`,
 "theatre":`${F}/theatre`, "insurance":`${F}/insurance`,
};
const users={admin:["admin","admin"],doctor:["care-doctor","Ohcn@123"],nurse:["care-nurse","Ohcn@123"]};
const out=root+"docs/screenshots/"; const base="http://localhost:4000";
const b=await chromium.launch(); const report={};
async function role(r){
  const ctx=await b.newContext({viewport:{width:1440,height:900}}); const p=await ctx.newPage(); const rows=report[r]=[]; let ev=[];
  p.on("console",m=>m.type()==="error"&&ev.push("console: "+m.text().slice(0,200)));
  p.on("pageerror",e=>ev.push("CRASH: "+e.message.slice(0,200)));
  p.on("response",x=>x.status()>=400&&ev.push(`${x.status()} ${x.request().method()} ${x.url().slice(0,170)}`));
  p.on("request",q=>{const h=new URL(q.url()).hostname; if(!["localhost","127.0.0.1",""].includes(h)) ev.push("EXTERNAL "+h)});
  const visit=async(name,url)=>{ev=[];let err="";try{await p.goto(base+url,{waitUntil:"domcontentloaded",timeout:20000});await p.waitForLoadState("networkidle",{timeout:7000}).catch(()=>{});await p.waitForTimeout(500)}catch(e){err=e.message.slice(0,150)}
    const t=await p.locator("body").innerText().catch(()=>"" ); await p.screenshot({path:`${out}${r}-${name}.png`}).catch(()=>{});
    rows.push({name,url:p.url().replace(base,""),chars:t.length,bad:(t.match(/page not found|something went wrong|error loading|permission[^\n]{0,40}|\bOHC\b|Open Healthcare/gi)||[]).slice(0,3),err,ev:[...new Set(ev)].slice(0,6)})};
  await p.goto(base+"/login"); await p.waitForTimeout(1500); if(r==="admin") await p.screenshot({path:out+"login.png"});
  await p.getByRole("textbox",{name:/username/i}).fill(users[r][0]); await p.getByLabel(/^password$/i).fill(users[r][1]); await p.getByRole("button",{name:/^sign in$/i}).click();
  await p.waitForURL(u=>!u.pathname.includes("login"),{timeout:20000}); rows.push({name:"LOGIN",url:p.url().replace(base,""),chars:1,bad:[],err:"",ev:[...new Set(ev)]});
  await visit("home",F+"/overview");
  for(const x of await p.locator('[data-sidebar="menu-button"][aria-expanded="false"], [data-sidebar="menu-button"][data-state="closed"]').all()) await x.click({timeout:1500}).catch(()=>{});
  await p.waitForTimeout(400); await p.keyboard.press("Escape");
  const links=[...new Set(await p.locator("a[href]").evaluateAll(a=>a.map(x=>x.getAttribute("href"))))].filter(h=>h.startsWith("/facility/")&&!h.endsWith("/overview"));
  rows[0].links=links; const seen=new Set(Object.values(extra));
  for(const [n,u] of Object.entries(extra)) await visit(n,u);
  for(const l of links.filter(l=>!seen.has(l)).slice(0,22)) await visit("menu-"+l.replace(F,"").replace(/[^a-z0-9]+/gi,"_").slice(0,50),l);
  await ctx.close();
}
await Promise.all(Object.keys(users).map(r=>role(r).catch(e=>{(report[r]??=[]).push({name:"ABORT",url:"",chars:0,bad:[],err:e.message.slice(0,300),ev:[]})})));
await b.close(); fs.writeFileSync(root+"local/e2e/report.json",JSON.stringify(report,null,1));
for(const [r,rows] of Object.entries(report)){console.log(`\n## ${r}`);for(const x of rows)console.log(`${x.name} | ${x.url.replace(F,"F")} | ${x.chars}ch${x.bad.length?" | TEXT "+x.bad.join(";"):""}${x.err?" | ERR "+x.err:""}${x.ev.length?"\n    "+x.ev.join("\n    "):""}`)}
