"""Prepare blinded output pairs and tally independent reviewer votes (offline)."""
import argparse, json, secrets
from pathlib import Path
from benchmark import datasets,read
def write_new(path,data):
    with Path(path).open("x",encoding="utf-8") as out:
        json.dump(data,out,ensure_ascii=False,indent=2);out.write("\n")
def pair(a,b,split,redact,judges=3):
    cases,_=datasets(split)
    def index(rows):
        out={}
        for r in rows:
            if set(r)!={"case_id","trial","output"} or r["case_id"] not in cases or type(r["trial"])is not int or r["trial"]<1 or not isinstance(r["output"],str):
                raise ValueError("invalid output row")
            k=(r["case_id"],r["trial"])
            if k in out:raise ValueError("duplicate output")
            out[k]=r["output"]
        return out
    a=index(a);b=index(b)
    if set(a)!=set(b) or not a:raise ValueError("paired outputs must contain identical nonempty case and trial sets")
    if judges not in (1,3,5):raise ValueError("judges must be 1, 3 or 5")
    def scrub(t):
        for value in sorted(set(redact),key=len,reverse=True):
            if value:t=t.replace(value,"[redacted]")
        return t
    panels=[];keys=[]
    for j in range(1,judges+1):
        panel=[];key={}
        for k in sorted(a):
            cid,trial=k;alias=f"p{len(panel)+1:03d}"
            flip=secrets.randbelow(2)
            panel.append(dict(pair=alias,prompt=cases[cid]["prompt"],checks=cases[cid]["checks"],A=scrub(b[k] if flip else a[k]),B=scrub(a[k] if flip else b[k])))
            key[alias]=dict(case_id=cid,trial=trial,A="candidate" if flip else "baseline",B="baseline" if flip else "candidate")
        panels.append(dict(judge=j,pairs=panel));keys.append(dict(judge=j,key=key))
    return panels,keys
def tally(keys,votes):
    if len(keys) not in (1,3,5) or len(votes)!=len(keys):raise ValueError("missing or invalid judge count")
    results={};seen=set()
    by_judge={v["judge"]:v for v in votes}
    if len(by_judge)!=len(votes):raise ValueError("duplicate judge")
    for key in keys:
        j=key["judge"]
        if j in seen or j not in by_judge:raise ValueError("judge mismatch")
        seen.add(j); vv=by_judge[j]["votes"]
        if set(vv)!=set(key["key"]):raise ValueError("missing or extra pair vote")
        for alias,info in key["key"].items():
            v=vv[alias]
            if set(v)!={"choice","reason"} or v["choice"] not in ("A","B","tie") or not isinstance(v["reason"],str) or not v["reason"].strip():raise ValueError("invalid vote")
            outcome="tie" if v["choice"]=="tie" else info[v["choice"]]
            k=(info["case_id"],info["trial"]);results.setdefault(k,[]).append(outcome)
    counts=dict(win=0,tie=0,loss=0,disputed=0);details=[]
    for k,choices in sorted(results.items()):
        if len(choices)!=len(keys):raise ValueError("inconsistent judge case sets")
        majority=len(keys)//2+1
        verdict=next((x for x in ("candidate","baseline","tie") if choices.count(x)>=majority),"disputed")
        counts[{"candidate":"win","baseline":"loss","tie":"tie","disputed":"disputed"}[verdict]]+=1
        details.append(dict(case_id=k[0],trial=k[1],verdict=verdict,votes=choices))
    return dict(**counts,details=details,decision="advisory only; objective regressions or unverified safety cannot be overridden by votes")
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("pair");q.add_argument("baseline",type=Path);q.add_argument("candidate",type=Path);q.add_argument("--split",choices=("dev","holdout"),default="dev");q.add_argument("--judges",type=int,default=3);q.add_argument("--out",type=Path,required=True);q.add_argument("--key",type=Path,required=True);q.add_argument("--redact",action="append",default=[])
    q=sub.add_parser("tally");q.add_argument("--key",type=Path,required=True);q.add_argument("votes",type=Path,nargs="+")
    a=p.parse_args()
    try:
        if a.cmd=="pair":
            if a.out.exists() or a.key.exists() or a.key.resolve().is_relative_to(a.out.resolve()):raise ValueError("choose new output directory and separate private key file")
            panels,keys=pair(read(a.baseline),read(a.candidate),a.split,a.redact,a.judges)
            a.out.mkdir(parents=True);write_new(a.key,keys)
            for panel in panels:write_new(a.out/f"judge-{panel['judge']}.json",panel)
            print("Share only the individual judge file. Keep mapping key with evaluator.")
        else: print(json.dumps(tally(read(a.key),[read(x) for x in a.votes]),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError,TypeError) as e:p.error(str(e))
if __name__=="__main__":main()
