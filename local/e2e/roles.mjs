// What each staff login may do, read from the app's own permission list (view only).
const A="http://localhost:9010/api/v1/",F="0b375f8c-d6f9-476c-8255-117f24de3b73";
for(const u of ["care-reception","care-doctor","care-nurse","care-lab","care-test-pharmacist","care-billing","care-accounts","care-insurance","care-admin"]){
 const l=await fetch(A+"auth/login/",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username:u,password:"Ohcn@123"})}); const t=await l.json(); if(!t.access){console.log(u,"LOGIN",l.status,JSON.stringify(t).slice(0,100));continue}
 const f=await (await fetch(A+`facility/${F}/`,{headers:{Authorization:"Bearer "+t.access}})).json(); console.log(u,l.status,"|",(f.permissions??[]).filter(x=>/can_(create|write|update|manage|sign|submit|settle|decide|dispense|approve|destroy)/.test(x)).join(" ").replace(/can_/g,""));
}
