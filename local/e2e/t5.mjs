// Other screens, colour modes, print view and text contrast. Part a or b.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs";
const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/look-${n}.png`});
// Contrast of every visible text against the nearest solid background behind it.
const low=()=>{const c=document.createElement("canvas").getContext("2d",{willReadFrequently:true});const rgb=v=>{c.clearRect(0,0,1,1);c.fillStyle=v;c.fillRect(0,0,1,1);return [...c.getImageData(0,0,1,1).data]};const L=p=>{const [r,g,b]=p.map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};const out={};
for(const e of document.querySelectorAll("body *")){const s=[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join("");if(!s||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest(":disabled,[aria-disabled=true],[aria-hidden=true]"))continue;const cs=getComputedStyle(e);const f=rgb(cs.color);let p=e,b;while(p&&(b=rgb(getComputedStyle(p).backgroundColor))[3]<250)p=p.parentElement;if(!p)b=[255,255,255];const x=L(f.slice(0,3)),y=L(b.slice(0,3)),r=(Math.max(x,y)+.05)/(Math.min(x,y)+.05);const big=parseFloat(cs.fontSize)>=24;if(f[3]>250&&r<(big?3:4.5))out[s.slice(0,30)]=+r.toFixed(2)}return out};
const go=async(q,u,n)=>{await q.goto(B+F+u);await q.waitForLoadState("networkidle",{timeout:4000}).catch(()=>{});await q.waitForTimeout(600);await pic(q,n);console.log(n,"low contrast:",JSON.stringify(await q.evaluate(low)))};
if(process.argv[2]==="a") await as("admin",async q=>{for(const u of ["theatre","insurance","payroll","ambulance","blood-bank"])await go(q,"/"+u,u)});
else await as("admin",async q=>{await go(q,"/beds","beds");await go(q,"/overview","ov-admin");
 for(const t of ["protanopia","tritanopia"]){await q.evaluate(t=>document.documentElement.setAttribute("data-theme",t),t);await q.waitForTimeout(300);await pic(q,"ov-"+t)}
 await q.evaluate(()=>{document.documentElement.removeAttribute("data-theme");document.documentElement.classList.add("dark")});await q.waitForTimeout(400);console.log("dark low contrast:",JSON.stringify(await q.evaluate(low)));
 await q.evaluate(()=>document.documentElement.classList.remove("dark"));await q.goto(B+F+"/kitchen");await q.waitForTimeout(2500);await q.emulateMedia({media:"print"});await pic(q,"kitchen-print")});
process.exit(0);
