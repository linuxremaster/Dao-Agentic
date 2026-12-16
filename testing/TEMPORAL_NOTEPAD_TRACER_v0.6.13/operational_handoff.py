#!/usr/bin/env python3
"""Generate operational delta handoff from Tracer ledger.

Source history remains in SQLite/evidence exact. This view carries only
observable state, action counts, constraints, and unknowns. It does not
establish provider delivery, packet use, or external durability.
"""
import argparse, csv, json, sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DB=ROOT/'state/operational.sqlite'

def events():
    with sqlite3.connect(DB.resolve().as_uri()+'?mode=ro',uri=True) as c:
        return [(seq,json.loads(body)) for seq,body in c.execute('select seq,body from events order by seq')]

def state():
    ev=events(); begins=[(s,e) for s,e in ev if e.get('kind')=='begin']; finishes=[(s,e) for s,e in ev if e.get('kind')=='finish']
    actions=[(s,e) for s,e in ev if e.get('kind') in ('action_start','action_result')]
    latest_begin=begins[-1] if begins else (None,{})
    latest_finish=finishes[-1] if finishes else (None,{})
    return {
      'events':len(ev),'closed_turns':len(finishes),'pending_begin_ref':latest_begin[0] if latest_begin[1].get('turn',0)>latest_finish[1].get('turn',0) else None,
      'latest_begin_ref':latest_begin[0],'latest_finish_ref':latest_finish[0],
      'action_starts':sum(e.get('kind')=='action_start' for _,e in actions),
      'action_results':sum(e.get('kind')=='action_result' for _,e in actions),
      'next_inference_note':latest_finish[1].get('next_inference_note','').strip(),
      'unknown':['provider_delivery','packet_use','operative_reasons','external_durability','native_capture'],
      'constraints':['source_history_exact','unobservable_objective_retained','bus_write_hold']
    }

def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['csv','emergency','state']); a=p.parse_args(); s=state()
    if a.mode=='state': print(json.dumps(s,indent=2)); return
    if a.mode=='emergency': print(json.dumps({'reason':'resource_exhaustion_or_handoff','lvep_ref':s['latest_finish_ref'],'pending_begin_ref':s['pending_begin_ref'],'events':s['events'],'closed_turns':s['closed_turns'],'unknown':s['unknown'],'constraints':s['constraints']},indent=2)); return
    w=csv.writer(__import__('sys').stdout); w.writerow(['kind','ref','delta'])
    w.writerow(['state',s['latest_finish_ref'],f"events={s['events']};closed={s['closed_turns']};actions={s['action_starts']}/{s['action_results']}"])
    w.writerow(['constraint','source',';'.join(s['constraints'])])
    w.writerow(['unknown','boundary',';'.join(s['unknown'])])
    if s['next_inference_note']: w.writerow(['next',s['latest_finish_ref'],s['next_inference_note']])
if __name__=='__main__': main()
