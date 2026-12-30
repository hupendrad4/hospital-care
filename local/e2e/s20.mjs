import {open,dump} from "./step.mjs"; const {p,bad}=await open(); try{
await p.getByRole("button",{name:"Book theatre"}).click(); await p.waitForTimeout(1500);
}catch(e){console.log("FAIL",e.message.slice(0,500))} await dump(p,"20-book",bad); console.log(await p.locator("[role=dialog] input, main form input").evaluateAll(x=>x.map(e=>[e.type,e.name,e.id,e.value].join("|")))); process.exit(0);
