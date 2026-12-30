"""Hindi and Marathi texts.
split            write numbered lists of what is still to be translated: todo/<app>.txt (number TAB English)
apply <lang>     read both/*.txt, check them, write the locale files
check            placeholders, tags, plurals and missing texts
Each distinct English text has one number in ids.json, so a text used in many places is translated once.
"""
import collections, glob, json, os, re, sys
R=os.path.dirname(os.path.abspath(__file__)); H=os.path.join(R,"../.."); IDS=os.path.join(R,"ids.json")
APPS={"core":"care_fe/public/locale"}|{p.split("/")[-4]:os.path.relpath(p,H) for p in sorted(glob.glob(H+"/plugs/*/frontend/src/locale"))}
load=lambda f:json.load(open(f)) if os.path.exists(f) else {}
marks=lambda s:sorted(re.findall(r"\{\{.*?\}\}|</?\w+/?>|\$t\([^)]*\)|\{\w+\}|%\w",s))
def english(): return {a:load(f"{H}/{d}/en.json") for a,d in APPS.items()}
def ids():
    known=load(IDS); n=max(known.values(),default=0)
    for texts in english().values():
        for v in texts.values():
            if isinstance(v,str) and re.search("[A-Za-z]",v) and v not in known: n+=1; known[v]=n
    json.dump(known,open(IDS,"w"),ensure_ascii=False,indent=0); return known
def done(lang):
    """both/*.txt: number TAB Hindi TAB Marathi. A later file wins."""
    out={}
    for f in sorted(glob.glob(f"{R}/both/*.txt")):
        for i,line in enumerate(open(f,encoding="utf-8"),1):
            if not line.strip(): continue
            p=line.rstrip("\n").split("\t")
            if len(p)!=3: sys.exit(f"{f}:{i} needs three columns: {line[:80]}")
            out[int(p[0])]=p[1 if lang=="hi" else 2].replace("\\n","\n")
    return out
def bad(en,t): return marks(en)!=marks(t) or not t.strip()
if __name__=="__main__":
    known=ids(); cmd=sys.argv[1]
    if cmd=="split":
        os.makedirs(R+"/todo",exist_ok=True); seen=set(done("hi")); 
        for a,texts in english().items():
            rows=[]
            for v in texts.values():
                if isinstance(v,str) and v in known and known[v] not in seen: seen.add(known[v]); rows.append(f"{known[v]}\t"+v.replace("\n","\\n"))
            open(f"{R}/todo/{a}.txt","w").write("\n".join(rows)+"\n"); print(a,len(rows),"texts",sum(len(r) for r in rows)//1000,"kB")
    if cmd=="apply":
        lang=sys.argv[2]; d=done(lang); byid={n:v for v,n in known.items()}; wrong=[n for n,t in d.items() if n in byid and bad(byid[n],t)]
        for n in wrong[:40]: print("MARKS",n,byid[n][:90],"=>",d[n][:90])
        for a,texts in english().items():
            f=f"{H}/{APPS[a]}/{lang}.json"; new={k:d[known[v]] for k,v in texts.items() if isinstance(v,str) and v in known and known[v] in d and known[v] not in wrong}
            json.dump(new,open(f,"w"),ensure_ascii=False,indent=2); open(f,"a").write("\n"); print(lang,a,len(new),"of",len(texts))
        sys.exit(bool(wrong))
