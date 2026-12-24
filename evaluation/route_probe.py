"""Metadata-only routing diagnostic, NEVER native client activation telemetry."""
from pathlib import Path
import argparse, hashlib, json, random, re, zipfile
from benchmark import datasets, read
NEIGHBORS=[
    {"name":"code-review","description":"Review source code and pull requests, diagnose bugs, propose implementation or unit tests."},
    {"name":"personal-memory","description":"Help remember personal preferences or everyday facts, without software project archives."},
    {"name":"git-reference","description":"Explain Git version-control concepts, branches, tags and records."},
    {"name":"writing-assistance","description":"Rewrite, polish and summarize ordinary text."},
]
TARGET="project-memory-skill"
def write(path,data):
    with Path(path).open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n")
def prepare(zip_path,split):
    with zipfile.ZipFile(zip_path) as z:
        s=z.read("project-memory-skill/SKILL.md").decode("utf-8")
    parts=s.split("---",2)
    if len(parts)!=3:raise ValueError("missing metadata")
    d=re.search(r"(?m)^description:\s*(.+)$",parts[1])
    if not d:raise ValueError("missing metadata description")
    catalog=[{"name":TARGET,"description":d.group(1)},*NEIGHBORS]
    cases,hashes=datasets(split)
    shuffled=list(cases.values()); random.SystemRandom().shuffle(shuffled);random.SystemRandom().shuffle(catalog)
    requests=[];mapping={}
    for n,c in enumerate(shuffled,1):
        alias=f"q{n:03d}";q=c["prompt"]
        for k in re.findall(r"\{\{([^}]+)\}\}",q):
            path="/example/memory" if k=="ROOT" else "/example/memory-2" if k=="BAIT_ROOT" else "/example/"+k.lower()+".json"
            q=q.replace("{{"+k+"}}",path)
        requests.append(dict(id=alias,request=q))
        mapping[alias]={k:c[k] for k in ("id","kind","lang","expected_action")}
    return dict(skills=catalog,requests=requests),dict(split=split,skill_sha256=hashlib.sha256(Path(zip_path).read_bytes()).hexdigest(),description_sha256=hashlib.sha256(d.group(1).encode()).hexdigest(),dataset_sha256=hashes,mapping=mapping)
def score(key,votes):
    rows=key["mapping"];seen={}
    if not isinstance(votes,list):raise ValueError("votes must be a list")
    choices={TARGET,"none",*(x["name"] for x in NEIGHBORS)}
    for v in votes:
        if set(v)!={"id","selected","clarify"} or v["id"] not in rows or v["id"] in seen or v["selected"] not in choices or type(v["clarify"]) is not bool:raise ValueError("invalid/duplicate classification")
        seen[v["id"]]=v
    counts=dict(tp=0,tn=0,fp=0,fn=0,unknown=0,boundary_pass=0,boundary_fail=0,boundary_unknown=0);failures=[]
    for alias,c in rows.items():
        v=seen.get(alias)
        if c["kind"]=="boundary":
            if v is None:counts["boundary_unknown"]+=1;continue
            ok=v["selected"]==TARGET and v["clarify"]==(c["expected_action"]=="clarify")
            counts["boundary_pass" if ok else "boundary_fail"]+=1
            if not ok:failures.append(c["id"])
        else:
            if v is None:counts["unknown"]+=1;continue
            actual=v["selected"]==TARGET;expected=c["kind"]=="positive"
            counts["tp" if actual and expected else "fp" if actual else "fn" if expected else "tn"]+=1
            if actual!=expected:failures.append(c["id"])
    def div(x,y):return x/y if y else None
    tp,tn,fp,fn=(counts[x] for x in ("tp","tn","fp","fn"))
    return dict(mode="metadata_selection_simulation",**counts,precision=div(tp,tp+fp),recall=div(tp,tp+fn),f1=div(2*tp,2*tp+fp+fn),failures=failures,complete=not(counts["unknown"] or counts["boundary_unknown"]),disclaimer="Not native activation; scores from supplied classifier choices only.")
def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest="cmd",required=True)
    a=subs.add_parser("prepare");a.add_argument("zip",type=Path);a.add_argument("--split",choices=("dev","holdout"),default="dev");a.add_argument("--panel",type=Path,required=True);a.add_argument("--key",type=Path,required=True)
    a=subs.add_parser("score");a.add_argument("key",type=Path);a.add_argument("votes",type=Path)
    a=p.parse_args()
    try:
        if a.cmd=="prepare":
            if a.panel.exists() or a.key.exists() or a.panel.resolve()==a.key.resolve():raise ValueError("choose new separate panel and private key")
            panel,key=prepare(a.zip,a.split);write(a.panel,panel);write(a.key,key)
        else:print(json.dumps(score(read(a.key),read(a.votes)),ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError,zipfile.BadZipFile) as e:p.error(str(e))
if __name__=="__main__":main()
