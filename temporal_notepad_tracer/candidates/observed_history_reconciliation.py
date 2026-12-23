#!/usr/bin/env python3
"""Optional, caller-supplied visible-history adapter for one authorized room per ledger. No network access."""
import sys
sys.dont_write_bytecode=True
import argparse, json, pathlib, hashlib
from time import perf_counter_ns
from collections import defaultdict
from contextlib import closing, nullcontext
NAME="dot_visible_history_reconciliation_v1"
def load_runtime(root):
    sys.path.insert(0,str(root))
    from chat_feedback import Notepad
    from notepad import action_record, action_result_record
    from token_accounting import Meter, summarize
    return Notepad, action_record, action_result_record, Meter, summarize
def digest(text):return hashlib.sha256(text.encode("utf-8")).hexdigest()
def index(events, room, anchor):
    starts={e["seq"]:e["action"] for e in events if e["kind"]=="action_start"}
    seen={}; criteria={}; boundary=anchor; batch_count=0
    for e in events:
        if e["kind"]=="begin":
            blocks=e["packet"]["context"]
            if blocks and blocks[0]["role"]=="user":
                b=blocks[0];mid=b["id"]
                seen[mid]=digest(b["content"])
                p=e.get("criterion_projection",{})
                criteria[mid]={"preparation_ref":e["seq"],"criterion_identity":p.get("criterion_identity"),"projection_status":p.get("status"),"provider_use":"UNKNOWN"}
        elif e["kind"]=="action_result":
            a=e["action"];s=starts.get(a["start_ref"],{});result=a.get("result")
            if a["status"]!="RETURNED" or not isinstance(result,dict):continue
            if s.get("name")=="chatgpt_visible_reply":
                args=s["arguments"];seen[args["reply_id"]]=args["body_sha256"]
            elif s.get("name")=="retrospective_chat_history_observation_v1":
                for m in result.get("history",{}).get("records",[]):
                    seen[m["message_id"]]=digest(m["content"]["text"])
            elif s.get("name")==NAME:
                if s.get("arguments",{}).get("room_id")!=room:raise ValueError("ledger contains a different history room")
                for item in result["records"]:
                    seen[item["message_id"]]=item["measurement"]["sha256"]
                boundary=result["observed_frontier"]
                batch_count+=1
    return seen,criteria,boundary,batch_count
def caller_timing(payload):
    supplied=payload.get("stage_timing",{})
    if not isinstance(supplied,dict) or set(supplied)-{"workspace_attach_ms","history_read_ms"}:
        raise ValueError("invalid caller stage timing")
    result={}
    for key in ("workspace_attach_ms","history_read_ms"):
        value=supplied.get(key)
        if value is not None and (type(value) is not int or value<0):
            raise ValueError("invalid caller stage duration")
        result[key]=value
    return result
def go(n,payload,room,anchor,target,runtime):
    _, action_record, action_result_record, Meter, summarize=runtime
    started=perf_counter_ns()
    with n.atomic():
        events=n.history();n._replay(events)
        seen,criteria,boundary,batch_count=index(events,room,anchor)
        if payload is None:return {"boundary":boundary,"batches":batch_count}
        indexed=perf_counter_ns()
        external=caller_timing(payload)
        if payload.get("room_id")!=room:raise ValueError("unexpected room")
        if payload.get("boundary")!=boundary:raise ValueError("stale boundary; reread")
        # Pending live manual preparation: wait rather than racing in-progress capture.
        if n.state()["pending"]:return {"status":"BUSY_PENDING","boundary":boundary}
        rows=payload["records"]
        if not isinstance(rows,list) or len(rows)>50:raise ValueError("invalid history page")
        if type(payload.get("partial")) is not bool:raise ValueError("missing exact partial flag")
        # Exact identity wins over text similarity; same ID changed is a conflict.
        observed=set();out=[];groups=defaultdict(list)
        meter=Meter()
        for m in rows:
            if m.get("channel")!="chatgpt" or m.get("author") not in {"user","aeon"} or not isinstance(m.get("message_id"),str):raise ValueError("unexpected history record")
            mid=m["message_id"]
            if mid==boundary or mid in observed:raise ValueError("duplicate input occurrence")
            observed.add(mid);body=m.get("content",{}).get("text")
            if not isinstance(body,str):raise ValueError("visible text unavailable")
            if mid in seen:
                if digest(body)!=seen[mid]:raise ValueError("recorded occurrence content mismatch")
                continue
            parent=m.get("reply_to_id")
            group="input" if m["author"]=="user" else "approval_caption" if m.get("message_metadata",{}).get("elicitation_delivery") else "output"
            measurement=meter.count(body);groups[group].append(measurement)
            # Known criterion identity only, never assign from preceding chronology.
            linked=criteria.get(mid if m["author"]=="user" else parent)
            out.append({"message_id":mid,"author":m["author"],"sent_at":m.get("sent_at"),"direct_parent":parent,"text":body,"reactions":m.get("reactions",{}),"attachment_metadata":m["content"].get("library_attachments",[]),"group":group,"measurement":measurement,"criterion":linked or {"status":"UNVERIFIED"},"mode_label":None})
        if not rows:return {"status":"NO_NEW_MESSAGES","boundary":boundary}
        frontier=rows[-1]["message_id"]
        args={"room_id":room,"prior_observed_frontier":boundary,"message_ids":[m["message_id"] for m in rows]}
        result={"mode":"RETROSPECTIVE","source":"native visible history readback","partial":bool(payload.get("partial")),"completeness":"UNVERIFIED","observed_frontier":frontier,"records":out,"already_accounted":len(rows)-len(out),"tokenizer":meter.identity(),"counts":{k:summarize(v) for k,v in groups.items()},"provider_usage":"UNKNOWN","pre_reply_review":"UNVERIFIED","criterion_accounting":"EXACT_DECLARATION_WHERE_AVAILABLE_ELSE_UNVERIFIED"}
        staged=perf_counter_ns()
        result["stage_timing"]={
            "caller_elapsed_ms":external,
            "caller_clock":"WALL_CLOCK_DELTA_REPORTED",
            "local_elapsed_ns":{"replay_index":indexed-started,"count_prepare":staged-indexed},
            "local_clock":"PERF_COUNTER_MONOTONIC",
            "scope":"RECONCILIATION_ONLY_PRE_APPEND",
            "provider_inference_latency":"UNKNOWN"
        }
        s=n.append("action_start",{"action":action_record(events,target,NAME,args,"PARTICIPANT_IMPORTED")})
        a=action_result_record(n.history(),s,"RETURNED",result)
        ref=n.append("action_result",{"action":a})
        n._replay(n.history())
        assert n.event(ref)["action"]["result"]==result
        return {"status":"RECORDED","event":ref,"new_records":len(out),"already_accounted":len(rows)-len(out),"boundary":frontier,"partial":result["partial"],"counts":result["counts"],"stage_timing":result["stage_timing"]}
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installation",type=pathlib.Path,required=True)
    parser.add_argument("--ledger",type=pathlib.Path,required=True)
    parser.add_argument("--room",required=True)
    parser.add_argument("--anchor",required=True)
    parser.add_argument("--target-preparation",type=int,required=True)
    parser.add_argument("--page",type=pathlib.Path)
    args=parser.parse_args()
    if not args.ledger.is_file():parser.error("existing ledger required")
    runtime=load_runtime(args.installation.resolve())
    with closing(runtime[0](args.ledger.resolve())) as n:
        with args.page.open(encoding="utf-8") if args.page else nullcontext() as f:
            payload=json.load(f) if f else None
        print(json.dumps(go(n,payload,args.room,args.anchor,args.target_preparation,runtime),ensure_ascii=False))
