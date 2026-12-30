"""Lists the texts of the screens that reception, nurses, billing and patients open daily: todo/daily.txt"""
import json,re,glob,collections,sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)),"../..")); import tool
e=tool.load('care_fe/public/locale/en.json'); known=tool.ids(); seen=set(tool.done("hi"))
DAILY=("pages/Appointments","pages/PublicAppointments","pages/Patient","components/Patient","components/Auth","pages/Facility/queues","pages/Facility/overview","pages/Facility/FacilityDetailsPage","components/ui/sidebar","components/Tokens","Utils/validators","pages/Encounters","components/Encounter","components/Common","pages/Facility/billing","components/Billing","components/Medicine","components/Notes","pages/Landing","components/ErrorPages","CAREUI","components/Schedule","components/Facility/Dup","pages/UserDashboard","types/emr","types/tokens","types/scheduling","types/billing","components/Consumable","components/Location","components/Medication","components/Prescription","Utils","pages/Facility/locations","pages/Facility/BedAvail","components/Users/UserPref","routes")
use=collections.defaultdict(set); dyn=collections.defaultdict(set)
for f in glob.glob('care_fe/src/**/*.ts*',recursive=True):
    s=open(f).read(); g=f[12:]
    for k in set(re.findall(r'["\'`]([A-Za-z0-9_./\- ]+)["\'`]',s)): use[k].add(g)
    for p in set(re.findall(r't\(\s*`([A-Za-z_]+?)\$\{',s)): dyn[p].add(g)
rows=[];got=set()
for g in DAILY:
    for k,v in e.items():
        if not isinstance(v,str) or v not in known or known[v] in seen or known[v] in got: continue
        b=re.sub(r'_(one|other)$','',k); fs=use.get(k) or use.get(b) or next((dyn[p] for p in sorted(dyn,key=len,reverse=True) if len(p)>3 and k.startswith(p)),())
        if any(f.startswith(g) for f in fs): got.add(known[v]); rows.append(f"{known[v]}\t"+v.replace("\n","\\n"))
open('local/i18n/todo/daily.txt','w').write("\n".join(rows)+"\n"); print(len(rows),sum(map(len,rows)))
