#!/usr/bin/env python3
"""Read-only token inventory for observed Tracer data, not provider compute."""
import argparse
from collections import defaultdict, Counter
from contextlib import closing
import hashlib
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import sys
sys.dont_write_bytecode=True
from tokenizer_setup import PINS, VERSION as TOKENIZER_VERSION, locations, cache_name, digest

from chat_feedback import Notepad
from notepad import projected_packet

SCHEMA = 'tracer-token-accounting/v1'
DEFAULT_ENCODING = 'o200k_base'
HOST_SCHEMA = """CREATE TABLE IF NOT EXISTS token_observation (
    invocation_id TEXT PRIMARY KEY, request_id TEXT NOT NULL, observation TEXT NOT NULL
)"""


def serialized(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


class Meter:
    def __init__(self, encoding=DEFAULT_ENCODING, *, counter=None, offline=True):
        self.encoding = encoding
        self.version = None
        self.counter = counter
        if counter is None and encoding:
            old_cache=os.environ.get('TIKTOKEN_CACHE_DIR')
            managed=False
            try:
                source,deps=locations(Path(__file__).resolve().parent)
                if source.exists() or deps.exists():
                    managed=True
                    manifest=source/'manifest.json'
                    data=json.loads(manifest.read_text(encoding='utf-8'))
                    marker=deps/'tracer-tokenizer-manifest.sha256'
                    if not isinstance(data,dict) or data.get('encoding')!=encoding or marker.read_text().strip()!=digest(manifest):
                        raise ValueError('managed tokenizer requires matching setup or restoration')
                    if str(deps) not in sys.path:sys.path.insert(0,str(deps))
                    os.environ['TIKTOKEN_CACHE_DIR']=str(source/'vocab')
                import tiktoken
                from importlib.metadata import version
                if managed and not Path(tiktoken.__file__).resolve().is_relative_to(deps.resolve()):
                    raise ValueError('managed dependency not activated')
                self.version = version('tiktoken')
                if offline:
                    # Do not fetch vocabulary in the request path. Pin the two
                    # supported reference encodings against the published file hashes.
                    if encoding not in PINS or self.version!=TOKENIZER_VERSION:
                        raise ValueError('unsupported offline reference tokenizer')
                    cache=os.environ.get('TIKTOKEN_CACHE_DIR',os.environ.get('DATA_GYM_CACHE_DIR',
                                         str(Path(tempfile.gettempdir())/'data-gym-cache')))
                    if not cache:
                        raise ValueError('tokenizer cache disabled')
                    data=(Path(cache)/cache_name(encoding)).read_bytes()
                    if hashlib.sha256(data).hexdigest()!=PINS[encoding]:
                        raise ValueError('tokenizer vocabulary not verified')
                self.counter = tiktoken.get_encoding(encoding).encode_ordinary
            except (ImportError, OSError, ValueError, RuntimeError,KeyError,TypeError):
                # Do not turn missing vocabulary into a bogus token estimate.
                self.counter = None
            finally:
                if managed:
                    if old_cache is None:os.environ.pop('TIKTOKEN_CACHE_DIR',None)
                    else:os.environ['TIKTOKEN_CACHE_DIR']=old_cache
        self.status = 'AVAILABLE' if self.counter is not None else 'TOKENIZER_UNAVAILABLE'

    def identity(self):
        return {'encoding':self.encoding, 'implementation':'tiktoken' if self.version else None,
                'version':self.version, 'status':self.status}

    def count(self, text):
        raw = text.encode('utf-8')
        return {'bytes':len(raw),'characters':len(text),
                'tokens':len(self.counter(text)) if self.counter is not None else None,
                'sha256':hashlib.sha256(raw).hexdigest()}


def summarize(items):
    return {'records':len(items), 'bytes':sum(x['bytes'] for x in items),
            'characters':sum(x['characters'] for x in items) if all(x['characters'] is not None for x in items) else None,
            'counted_records':sum(x['tokens'] is not None for x in items),
            'known_tokens':sum(x['tokens'] for x in items if x['tokens'] is not None),
            'tokens':sum(x['tokens'] for x in items) if items and all(x['tokens'] is not None for x in items) else None}


def provider_usage(value):
    # Standardized adapter declaration, never independently measured by Tracer.
    allowed={'input_tokens','output_tokens','total_tokens','reasoning_tokens','cached_input_tokens'}
    if value is None:
        return {'status':'NOT_REPORTED'}
    if not isinstance(value,dict) or not value or not set(value)<=allowed or any(type(v) is not int or v<0 for v in value.values()):
        return {'status':'INVALID_REPORT'}
    if {'input_tokens','output_tokens','total_tokens'} <= set(value) and value['input_tokens']+value['output_tokens']!=value['total_tokens']:
        return {'status':'INVALID_REPORT'}
    if value.get('reasoning_tokens',0)>value.get('output_tokens',float('inf')) or value.get('cached_input_tokens',0)>value.get('input_tokens',float('inf')):
        return {'status':'INVALID_REPORT'}
    # Known components and their subsets establish lower bounds even when
    # another component is absent. Do not manufacture missing components.
    minimum_input=max(value.get('input_tokens',0),value.get('cached_input_tokens',0))
    minimum_output=max(value.get('output_tokens',0),value.get('reasoning_tokens',0))
    if 'total_tokens' in value and minimum_input+minimum_output>value['total_tokens']:
        return {'status':'INVALID_REPORT'}
    return {'status':'ADAPTER_REPORTED',**value}


def output_measurement(meter, stdout, state):
    if stdout is None:
        return None
    if isinstance(stdout,bytes):
        # TimeoutExpired.stdout can be raw bytes even with text=True; retain
        # byte identity when UTF-8 is truncated, without replacement decoding.
        try:
            count=meter.count(stdout.decode('utf-8'))
        except UnicodeDecodeError:
            count={'bytes':len(stdout),'characters':None,'tokens':None,
                   'sha256':hashlib.sha256(stdout).hexdigest()}
        representation='RAW_STDOUT_BYTES'
    else:
        count=meter.count(stdout)
        representation='DECODED_STDOUT_TEXT'
    return {**count,'complete':state=='RETURNED','representation':representation}


def host_receipt(meter, request_id, invocation_id, payload, stdout=None, usage=None, mode=None, state='STARTED', *, input_measurement=None):
    result={'schema':SCHEMA,'request_id':request_id,'invocation_id':invocation_id,
            'mode_label':mode,'mode_provenance':'OPERATOR_LABEL' if mode else 'UNKNOWN',
            'tokenizer':meter.identity(),'state':state,
            'backend_input':meter.count(payload) if input_measurement is None else input_measurement,
            'backend_output':output_measurement(meter,stdout,state),
            'provider_usage':provider_usage(usage)}
    return result


def store_host_receipt(path, receipt):
    # Existing host DB, one row per actual invocation; no duplicate content.
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=rw',uri=True)) as c,c:
        c.execute(HOST_SCHEMA)
        c.execute("INSERT INTO token_observation VALUES (?,?,?) "
                  "ON CONFLICT(invocation_id) DO UPDATE SET observation=excluded.observation",
                  (receipt['invocation_id'],receipt['request_id'],serialized(receipt)))


def count_ledger(path, meter, *, mode_labels=None):
    labels=mode_labels or {}
    with closing(Notepad(path,readonly=True)) as n:
        n.db.execute('BEGIN')
        events=n.history()
        n._replay(events)
        lineage=hashlib.sha256(n.raw_event(1)).hexdigest()
        rows={}
        totals=defaultdict(list)
        raw_events=[]
        def add(row, group, text, seq, source):
            item={'event':seq,'source':source,**meter.count(text)}
            row['sources'].setdefault(group,[]).append(item)
            totals[group].append(item)
        for e in events:
            seq=e['seq']; kind=e['kind']
            # Exact stored JSON includes metadata and duplicates; never added to I/O totals.
            raw_events.append(meter.count(n.raw_event(seq).decode('utf-8')))
            if kind=='begin':
                row={'turn':e['turn'],'preparation':seq,'closure':'PENDING','sources':{}}
                rows[e['turn']]=row
                blocks=e['packet']['context']
                for i,b in enumerate(blocks):
                    group='request' if i==0 and b['role']=='user' else 'context_'+b['role']
                    add(row,group,b['content'],seq,b['id'])
                key=blocks[0]['id'] if blocks and blocks[0]['role']=='user' else None
                row.update(request_id=key,mode_label=labels.get(key),mode_provenance='OPERATOR_LABEL' if key in labels else 'UNKNOWN')
                # A reconstructed view, not a delivered provider prompt.
                add(row,'projected_view_json',serialized(projected_packet(events[:seq],e)),seq,'projected_packet')
            elif kind in ('action_start','action_result'):
                a=e['action']; target=a.get('turn')
                row=rows.get(target)
                if row is not None:
                    field='arguments' if kind=='action_start' else 'result'
                    add(row,'action_'+field+'_json',serialized(a.get(field)),seq,a.get('name',str(a.get('start_ref'))))
            elif kind in ('finish','abort'):
                row=rows[e['turn']]; row['closure']=kind.upper(); row['closure_event']=seq
                if kind=='finish':
                    add(row,'reply',e['response'],seq,'finish_response')
        groups={}
        for row in rows.values():
            row['totals']={k:summarize(v) for k,v in row['sources'].items()}
            label=row['mode_label'] or 'UNLABELED'
            group=groups.setdefault(label,{'turns':0,'finished':0,'request':[],'reply':[]})
            group['turns']+=1; group['finished']+=row['closure']=='FINISH'
            for k in ('request','reply'):
                group[k].extend(row['sources'].get(k,[]))
        return {'schema':SCHEMA,'ledger_lineage':lineage,'through_event':events[-1]['seq'],
                'tokenizer':meter.identity(),'scope':'RECORDED_LEDGER_ONLY',
                'provider_delivery':'UNKNOWN','provider_token_total':None,
                'turns':list(rows.values()),
                'source_totals':{k:summarize(v) for k,v in totals.items()},
                'recorded_event_storage':summarize(raw_events),
                'visible_request_and_reply':summarize(totals['request']+totals['reply']),
                'by_mode':{k:{**v,'request':summarize(v['request']),'reply':summarize(v['reply'])} for k,v in groups.items()}}


def read_host(space):
    # One read transaction for admission denominator and observed invocation rows.
    with closing(sqlite3.connect((space/'visible.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as c:
        c.execute('BEGIN')
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        admitted=dict(c.execute('SELECT request_id,capture_mode FROM request_admission')) if 'request_admission' in tables else {}
        records=[json.loads(r[0]) for r in c.execute('SELECT observation FROM token_observation ORDER BY rowid')] if 'token_observation' in tables else []
        ids={r['request_id'] for r in records}
        grouped={}
        for r in records:
            prior=r['provider_usage']
            if prior.get('status')=='ADAPTER_REPORTED':
                checked=provider_usage({k:v for k,v in prior.items() if k!='status'})
                if checked!=prior:
                    # Keep old observations in SQLite unchanged; do not let a
                    # historical contradictory report enter current totals.
                    r['recorded_provider_usage']=prior
                    r['provider_usage']=checked
            key=serialized([r['mode_label'],r['tokenizer']])
            group=grouped.setdefault(key,{'mode_label':r['mode_label'],'tokenizer':r['tokenizer'],'input':[],'output':[],'partial_output':[],'provider':defaultdict(list),'provider_status':Counter()})
            group['input'].append(r['backend_input'])
            if r['backend_output'] is not None:
                complete=r['backend_output'].get('complete',r['state']=='RETURNED')
                group['output' if complete else 'partial_output'].append(r['backend_output'])
            group['provider_status'][r['provider_usage']['status']]+=1
            if r['provider_usage']['status']=='ADAPTER_REPORTED':
                for k,v in r['provider_usage'].items():
                    if k!='status': group['provider'][k].append(v)
        for g in grouped.values():
            g['backend_input']=summarize(g.pop('input'))
            g['backend_output']=summarize(g.pop('output'))
            g['backend_partial_output']=summarize(g.pop('partial_output'))
            g['invocations_without_output']=g['backend_input']['records']-g['backend_output']['records']-g['backend_partial_output']['records']
            g['provider_usage']={k:{'reported_invocations':len(v),'known_total':sum(v)} for k,v in g.pop('provider').items()}
        return {'scope':'OWNED_HOST_BACKEND_JSON_AND_OBSERVED_STDOUT','admission_records':len(admitted),
                'capture_on_without_observation':sum(v=='on' and k not in ids for k,v in admitted.items()),
                'opted_out':sum(v=='off' for v in admitted.values()),
                'unknown_mode':sum(v=='unknown' for v in admitted.values()),
                'invocations':records,'by_mode_and_encoding':list(grouped.values())}


def external_inventory(path,meter):
    # Explicit caller-supplied evidence only, e.g. transcript, tool, file or MCP
    # payload not in the ledger. It constitutes a separate observation universe.
    rows=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rows,list):
        raise ValueError('external source inventory must be an array')
    ids=set(); output=[]; groups=defaultdict(list)
    for x in rows:
        if not isinstance(x,dict) or set(x)!={'id','direction','source','mode_label','text','sha256'}:
            raise ValueError('external source record fields invalid')
        if (not isinstance(x['id'],str) or not x['id'] or x['id'] in ids
                or x['direction'] not in ('input','output')
                or not isinstance(x['source'],str) or not x['source']
                or x['mode_label'] is not None and not isinstance(x['mode_label'],str)
                or not isinstance(x['text'],str)):
            raise ValueError('invalid or duplicate external source record')
        ids.add(x['id']); count=meter.count(x['text'])
        if count['sha256']!=x['sha256']:
            raise ValueError('external source digest mismatch')
        row={k:v for k,v in x.items() if k!='text'};row.update(count)
        output.append(row)
        groups[serialized([x['mode_label'],x['direction'],x['source']])].append(count)
    return {'scope':'CALLER_SUPPLIED_DISTINCT_SOURCE_IDS','records':output,
            'by_mode_direction_source':[{'mode_label':json.loads(k)[0],'direction':json.loads(k)[1],
                                         'source':json.loads(k)[2],**summarize(v)} for k,v in groups.items()]}


def compact(report):
    # Summaries already derive from the same detailed inventory. No source
    # mutation and no different counting criterion for the compact view.
    result={k:v for k,v in report.items() if k!='turns'}
    result['turn_count']=len(report['turns'])
    result['closure_counts']=dict(Counter(x['closure'] for x in report['turns']))
    if 'owned_host' in result:
        host=result['owned_host'];result['owned_host']={k:v for k,v in host.items() if k!='invocations'}
        result['owned_host']['invocation_count']=len(host['invocations'])
    if 'external_sources' in result:
        external=result['external_sources'];result['external_sources']={k:v for k,v in external.items() if k!='records'}
        result['external_sources']['record_count']=len(external['records'])
    result['report_view']='COMPACT'
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--encoding',default=DEFAULT_ENCODING)
    p.add_argument('--mode-labels',type=Path,help='JSON object mapping exact request IDs to operator-observed model/mode labels')
    p.add_argument('--owned',type=Path,help='owned host workspace; must use its dedicated ledger')
    p.add_argument('--external',type=Path,help='explicit JSON evidence inventory, counted separately')
    p.add_argument('--compact',action='store_true',help='source totals without per-record detail; omit for full audit')
    a=p.parse_args()
    try:
        labels=json.loads(a.mode_labels.read_text(encoding='utf-8')) if a.mode_labels else {}
        if not isinstance(labels,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not v for k,v in labels.items()):
            raise ValueError('invalid mode labels')
        if a.owned and a.db.resolve()!=(a.owned/'ledger.sqlite').resolve():
            raise ValueError('owned host ledger path mismatch')
        meter=Meter(a.encoding)
        if a.owned:
            # The same host lock protects the cross-store observation boundary.
            # Fail closed instead of fabricating a capture miss during a write.
            with (a.owned/'handler.lock').open('rb') as lock:
                fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                report=count_ledger(a.db,meter,mode_labels=labels)
                report['owned_host']=read_host(a.owned)
        else:
            report=count_ledger(a.db,meter,mode_labels=labels)
        if a.external: report['external_sources']=external_inventory(a.external,meter)
        print(json.dumps(compact(report) if a.compact else report,ensure_ascii=False,indent=None if a.compact else 2))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as e:
        p.exit(1,'Token accounting unavailable: '+type(e).__name__+'\n')


if __name__=='__main__':
    main()
