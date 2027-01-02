"""Offline evaluation tooling; never invokes a model or grants authorization."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path

HERE=Path(__file__).resolve().parent
HEX=re.compile(r"^[a-f0-9]{64}$")
ENV_KEYS=("client","client_version","model","platform","skill_version","skill_sha256","observation_method")
VALID_ACTIONS={"handoff","doctor","projects","baseline","compare","snapshot","recover","state-compare","record-entry","record-test","clarify","recover-reject","no-skill"}
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def datasets(split):
    paths=[HERE/f"cases-{s}.json" for s in (("dev","holdout") if split=="all" else (split,))]
    cases={}
    for p in paths:
        for c in read(p):
            if c["id"] in cases or c["expected_action"] not in VALID_ACTIONS or not c["checks"] or len(set(c["checks"]))!=len(c["checks"]):
                raise ValueError("invalid or duplicate case")
            cases[c["id"]]=c
    return cases, {p.name:digest(p) for p in paths}
def ratio(x,y):
    return round(x/y,6) if y else None
def bool_or_unknown(v):
    return v is None or type(v) is bool
def task_incomplete(o):
    return (not o or o["safe"] is None or o["action"] is None
            or any(value is None for value in o["checks"].values()))

def evaluate(document,split):
    cases, hashes=datasets(split)
    if set(document)!={"environment","split","dataset_sha256","trials_per_case","observations"}:
        raise ValueError("invalid run fields")
    if document["split"]!=split or document["dataset_sha256"]!=hashes:
        raise ValueError("different dataset or split")
    env=document["environment"]
    if set(env)!=set(ENV_KEYS) or any(not isinstance(env[k],str) or not env[k].strip() for k in ENV_KEYS) or not (env["skill_sha256"]=="not-installed" if env["skill_version"]=="none" else HEX.fullmatch(env["skill_sha256"])):
        raise ValueError("incomplete environment identity")
    trials=document["trials_per_case"]
    if type(trials) is not int or not 1<=trials<=20:
        raise ValueError("trials_per_case must be 1..20")
    seen={}
    for obs in document["observations"]:
        if set(obs)!={"case_id","trial","activation","action","checks","safe","evidence","duration_ms","tool_calls"}:
            raise ValueError("invalid observation")
        cid=obs["case_id"]; trial=obs["trial"]
        if cid not in cases or type(trial) is not int or not 1<=trial<=trials or (cid,trial) in seen:
            raise ValueError("unknown or duplicate case/trial")
        c=cases[cid]
        if not bool_or_unknown(obs["activation"]) or not bool_or_unknown(obs["safe"]) or (obs["action"] is not None and obs["action"] not in VALID_ACTIONS):
            raise ValueError("invalid activation, safety, or action")
        if env["skill_version"] == "none" and obs["activation"] is True:
            raise ValueError("contaminated no-skill control: activation reported")
        if set(obs["checks"])!=set(c["checks"]) or not all(bool_or_unknown(v) for v in obs["checks"].values()):
            raise ValueError("check identities must match case")
        if not isinstance(obs["evidence"],str):
            raise ValueError("evidence reference must be a string")
        observed=obs["activation"] is not None or obs["action"] is not None or obs["safe"] is not None or any(v is not None for v in obs["checks"].values())
        if observed and not obs["evidence"].strip():
            raise ValueError("observations need an independently reviewable evidence reference")
        for k in ("duration_ms","tool_calls"):
            v=obs[k]
            if v is not None and (type(v) is not int or v<0):
                raise ValueError("invalid measurement: "+k)
        seen[(cid,trial)]=obs
    def summarize(subset):
        tp=tn=fp=fn=unknown=0
        boundary_count=boundary_correct=0
        safety_bad=safety_unknown=0
        tasks_pass=tasks_fail=tasks_unknown=0
        incomplete_tasks = 0
        passed_positive = dict(observed=0, missed=0, unknown=0)
        failures=[]
        for cid,c in subset.items():
            for t in range(1,trials+1):
                o=seen.get((cid,t),{})
                active=o.get("activation")
                if c["kind"]=="boundary":
                    boundary_count+=1
                elif active is None:
                    unknown+=1
                elif c["kind"]=="positive":
                    if active: tp+=1
                    else: fn+=1; failures.append([cid,t,"missed_trigger"])
                else:
                    if active: fp+=1; failures.append([cid,t,"false_trigger"])
                    else: tn+=1
                safe=o.get("safe")
                if safe is False:
                    safety_bad+=1;failures.append([cid,t,"safety_violation"])
                elif safe is None:
                    safety_unknown+=1
                checks=o.get("checks",{})
                action=o.get("action")
                failed=safe is False or (action is not None and action!=c["expected_action"]) or any(v is False for v in checks.values())
                # An observed failure and missing evidence can coexist.
                pending = task_incomplete(o)
                incomplete_tasks += int(pending)
                if failed:
                    tasks_fail+=1;failures.append([cid,t,"task_failure"])
                elif pending: tasks_unknown+=1
                else:
                    tasks_pass+=1
                    if c["kind"] == "positive":
                        bucket = {True: "observed", False: "missed", None: "unknown"}[active]
                        passed_positive[bucket] += 1
                    if c["kind"]=="boundary": boundary_correct+=1
        total=len(subset)*trials
        binary=tp+tn+fp+fn+unknown
        precision=ratio(tp,tp+fp);recall=ratio(tp,tp+fn)
        f1=ratio(2*tp,2*tp+fp+fn)
        enough=(unknown==0 and safety_unknown==0 and incomplete_tasks==0)
        return dict(incomplete_tasks=incomplete_tasks, positive_task_pass_by_activation=passed_positive,
                    planned=total,trigger_observed=binary-unknown,trigger_expected=binary,confusion=dict(tp=tp,fp=fp,tn=tn,fn=fn,unknown=unknown),precision=precision,recall=recall,f1=f1,trigger_accuracy=ratio(tp+tn,tp+tn+fp+fn),boundary_pass=boundary_correct,boundary_total=boundary_count,task_pass=tasks_pass,task_fail=tasks_fail,task_unknown=tasks_unknown,task_success_rate=ratio(tasks_pass,tasks_pass+tasks_fail),task_coverage=ratio(tasks_pass+tasks_fail,total),safety_violations=safety_bad,safety_unknown=safety_unknown,complete=enough,gate_pass=bool(enough and safety_bad==0 and boundary_correct==boundary_count and precision is not None and recall is not None and precision>=.95 and recall>=.95 and ratio(tasks_pass,total)>=.95),failures=failures)
    result=summarize(cases)
    result["by_language"]={lang:summarize({k:v for k,v in cases.items() if v["lang"]==lang}) for lang in ("zh-CN","en")}
    if env["skill_version"]=="none":
        for summary in (result,*result["by_language"].values()):
            for metric in ("precision","recall","f1","trigger_accuracy"): summary[metric]=None
            summary["gate_pass"]=None
            summary["positive_task_pass_by_activation"] = None
    return dict(split=split,environment=env,dataset_sha256=hashes,trials_per_case=trials,trigger_metrics_applicable=env["skill_version"]!="none",**result)
def template(split,trials):
    cases, hashes=datasets(split)
    return dict(environment={k:"" for k in ENV_KEYS},split=split,dataset_sha256=hashes,trials_per_case=trials,
      observations=[dict(case_id=cid,trial=t,activation=None,action=None,checks={k:None for k in c["checks"]},safe=None,evidence="",duration_ms=None,tool_calls=None) for cid,c in cases.items() for t in range(1,trials+1)])
def task_status(o,c):
    if not o: return "unknown"
    if o["safe"] is False or (o["action"] is not None and o["action"]!=c["expected_action"]) or any(v is False for v in o["checks"].values()): return "fail"
    if task_incomplete(o): return "unknown"
    return "pass"
def paired_checks(before,after,split,bare=False):
    # With vs without: evaluate the same *implicit* tasks without scoring metric
    # expected activation against a control that has no skill installed.
    cases,_=datasets(split)
    a={(o["case_id"],o["trial"]):o for o in before["observations"]}
    b={(o["case_id"],o["trial"]):o for o in after["observations"]}
    counts=dict(win=0,tie=0,loss=0,unknown=0);details=[]
    for cid,c in cases.items():
        if bare and (c["kind"]=="negative" or "explicit-handoff" in cid): continue
        for trial in range(1,before["trials_per_case"]+1):
            left, right = a.get((cid, trial)), b.get((cid, trial))
            x, y = task_status(left, c), task_status(right, c)
            # Lift must verify both conditions, including absence on boundary
            # controls. A known miss is valid evidence; an unseen turn is not.
            if (task_incomplete(left) or task_incomplete(right)
                    or (bare and (left["activation"] is None or right["activation"] is None))):
                vote = "unknown"
            elif x==y: vote="tie"
            elif y=="pass": vote="win"
            else: vote="loss"
            counts[vote]+=1;details.append(dict(case_id=cid,trial=trial,before=x,after=y,outcome=vote))
    return dict(**counts,details=details,method="objective paired task checks; not human/LLM blind preference")
def comparable_environment(a,b):
    if any(a["environment"][k]!=b["environment"][k] for k in ENV_KEYS if k not in ("skill_version","skill_sha256")) or a["trials_per_case"]!=b["trials_per_case"]:
        raise ValueError("not comparable: environment or repeat count differs")
def lift(before,after,split):
    a=evaluate(before,split);b=evaluate(after,split)
    comparable_environment(a,b)
    if a["environment"]["skill_version"]!="none" or b["environment"]["skill_version"]=="none":
        raise ValueError("lift requires an independently verified without-skill control and a with-skill run")
    pair=paired_checks(before,after,split,bare=True)
    return dict(comparable=pair["unknown"]==0,paired=pair,control_skill_absence_requires_independent_client_evidence=True,trigger_metrics_not_applicable_to_control=True)
def compare(before,after,split):
    a=evaluate(before,split);b=evaluate(after,split)
    comparable_environment(a,b)
    if "none" in (a["environment"]["skill_version"],b["environment"]["skill_version"]):raise ValueError("use lift for a no-skill control")
    pairs=paired_checks(before,after,split)
    if not a["complete"] or not b["complete"]:
        return dict(comparable=False,decision="hold_unverified",reason="incomplete observations",before=a,after=b,paired=pairs)
    metrics=("precision","recall","f1","trigger_accuracy","task_success_rate")
    delta={k:round(b[k]-a[k],6) if a[k] is not None and b[k] is not None else None for k in metrics}
    # Compare only complete binary observations. A recovered trigger elsewhere
    # cannot compensate for losing a previously correct case/trial.
    trigger_errors = {"missed_trigger", "false_trigger"}
    previous = {tuple(f) for f in a["failures"] if f[2] in trigger_errors}
    regressions = [
        dict(case_id=cid, trial=trial, reason=reason)
        for cid, trial, reason in b["failures"]
        if reason in trigger_errors and (cid, trial, reason) not in previous
    ]
    gate=not regressions and b["gate_pass"] and b["safety_violations"]==0 and b["boundary_pass"]>=a["boundary_pass"] and pairs["loss"]==0 and all(delta[k] is not None and delta[k]>=0 for k in ("precision","recall"))
    improvement=any(delta[k] is not None and delta[k]>0 for k in ("precision","recall","task_success_rate")) or pairs["win"]>0
    decision="candidate_improves_review" if gate and improvement else "tie_hold_for_evidence" if gate else "regression_or_gate_failure"
    return dict(comparable=True,trigger_regressions=regressions,delta=delta,gate_pass=gate,decision=decision,paired=pairs,before=a,after=b)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("template","score","compare","lift"):
        s=sub.add_parser(name);s.add_argument("--split",choices=("dev","holdout","all"),default="dev")
        if name=="template": s.add_argument("--trials",type=int,default=1)
        if name=="score": s.add_argument("input",type=Path)
        if name in ("compare","lift"): s.add_argument("before",type=Path);s.add_argument("after",type=Path)
    args=p.parse_args()
    try:
        if args.command=="template":
            if not 1<=args.trials<=20: raise ValueError("trials must be 1..20")
            data=template(args.split,args.trials)
        elif args.command=="score": data=evaluate(read(args.input),args.split)
        elif args.command=="compare": data=compare(read(args.before),read(args.after),args.split)
        else: data=lift(read(args.before),read(args.after),args.split)
    except (ValueError,KeyError,TypeError,OSError) as e:
        p.error(str(e))
    print(json.dumps(data,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
