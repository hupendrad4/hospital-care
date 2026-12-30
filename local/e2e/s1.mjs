import {open,login,dump,B,F} from "./step.mjs"; const {b,p,bad}=await open(); await login(p,"admin","admin");
await p.goto(B+F+"/patients/home?phone_number=%2B919000000001&year_of_birth=1984&partial_id=e88d1");
await p.getByRole("button",{name:/Admission/}).click(); await dump(p,"1-admission-form",bad); process.exit(0);
