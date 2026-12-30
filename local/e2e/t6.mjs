// Other screens, colour modes, print view and text contrast. Part a or b.
import {as,B,F} from "./b0.mjs"; import {root} from "./step.mjs";
const pic=(q,n)=>q.screenshot({path:`${root}docs/screenshots/look-${n}.png`});
// Contrast of every visible text against the nearest solid background behind it.
const low=()=>{const c=document.createElement("canvas").getContext("2d",{willReadFrequently:true});const rgb=v=>{c.clearRect(0,0,1,1);c.fillStyle=v;c.fillRect(0,0,1,1);return [...c.getImageData(0,0,1,1).data]};const L=p=>{const [r,g,b]=p.map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b};const out={};let n=0;
for(const e of document.querySelectorAll("body *")){const s=[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join("");if(!s||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest(":disabled,[aria-disabled=true],[aria-hidden=true]"))continue;const cs=getComputedStyle(e);const f=rgb(cs.color);let p=e,b;while(p&&(b=rgb(getComputedStyle(p).backgroundColor))[3]<250)p=p.parentElement;if(!p)b=[255,255,255];const x=L(f.slice(0,3)),y=L(b.slice(0,3)),r=(Math.max(x,y)+.05)/(Math.min(x,y)+.05);const big=parseFloat(cs.fontSize)>=24;if(f[3]<=250){const m=f[3]/255;f.splice(0,3,...[0,1,2].map(i=>f[i]*m+b[i]*(1-m)))}const x2=L(f.slice(0,3)),r2=(Math.max(x2,y)+.05)/(Math.min(x2,y)+.05);n++;if(r2<(big?3:4.5))out[s.slice(0,30)]=+r2.toFixed(2)}out.checked=n;return out};
const go=async(q,u,n)=>{await q.goto(B+F+u);await q.waitForLoadState("networkidle",{timeout:4000}).catch(()=>{});await q.waitForTimeout(600);await pic(q,n);console.log(n,"low contrast:",JSON.stringify(await q.evaluate(low)))};

if(process.argv[2]==="a") await as("admin",async q=>{await go(q,"/blood-bank","blood-bank");
 await q.evaluate(()=>{document.querySelector("h1").style.color="#ccc"});console.log("planted pale title is caught:",JSON.stringify(await q.evaluate(low)));
 for(const u of ["overview","beds","kitchen"])await go(q,"/"+u,u==="overview"?"ov-admin":u)});
else await as("admin",async q=>{await q.goto(B+F+"/kitchen");await q.getByRole("button",{name:"Print list"}).waitFor();
 await q.evaluate(()=>{window.print=()=>{window.printed=1}});await q.getByRole("button",{name:"Print list"}).click();await q.waitForTimeout(800);await q.emulateMedia({media:"print"});await q.waitForTimeout(300);console.log("print called",await q.evaluate(()=>window.printed));await pic(q,"kitchen-print")});
process.exit(0);
