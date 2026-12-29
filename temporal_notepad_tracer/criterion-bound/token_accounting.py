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
from notepad import decode_json, projected_packet

SCHEMA = 'tracer-token-accounting/v1'
DEFAULT_ENCODING = 'o200k_base'
USAGE_PROTOCOLS = ('VALID', 'ACK_MISSING', 'ACK_INVALID')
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


def provider_usage(value, *, supplied=False):
    # Standardized adapter declaration, never independently measured by Tracer.
    allowed={'input_tokens','output_tokens','total_tokens','reasoning_tokens','cached_input_tokens'}
    if value is None and not supplied:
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


def host_count(meter, text):
    try:
        return meter.count(text)
    except Exception:
        # A failed optional counter cannot erase observed bytes or imply zero tokens.
        raw = text.encode('utf-8')
        return {'bytes':len(raw), 'characters':len(text), 'tokens':None,
                'sha256':hashlib.sha256(raw).hexdigest(), 'measurement':'COUNTER_FAILED'}


def output_measurement(meter, stdout, state):
    if stdout is None:
        return None
    if isinstance(stdout,bytes):
        # Preserve actual backend byte identity, including partial or
        # undecodable stdout, without replacement decoding.
        try:
            count=host_count(meter, stdout.decode('utf-8'))
        except UnicodeDecodeError:
            count={'bytes':len(stdout),'characters':None,'tokens':None,
                   'sha256':hashlib.sha256(stdout).hexdigest()}
        representation='RAW_STDOUT_BYTES'
    else:
        count=host_count(meter, stdout)
        representation='DECODED_STDOUT_TEXT'
    return {**count,'complete':state=='RETURNED','representation':representation}


def host_receipt(meter, request_id, invocation_id, payload, stdout=None, usage=None, mode=None,
                 state='STARTED', *, input_measurement=None, preparation_ref=None, protocol=None,
                 usage_supplied=False):
    # Retain v1's failed text-measurement classification for undecodable output.
    # The separate backend state records whether the process actually returned.
    measurement_state = 'FAILED' if protocol == 'INVALID_UTF8' else state
    result={'schema':SCHEMA,'request_id':request_id,'invocation_id':invocation_id,
            'mode_label':mode,'mode_provenance':'OPERATOR_LABEL' if mode else 'UNKNOWN',
            'tokenizer':meter.identity(),'state':measurement_state, 'backend_state':state,
            'preparation_ref':preparation_ref, 'protocol':protocol,
            'backend_input':host_count(meter,payload) if input_measurement is None else input_measurement,
            'backend_output':output_measurement(meter,stdout,measurement_state),
            'provider_usage':provider_usage(usage, supplied=usage_supplied)}
    if ((state == 'RETURNED' and protocol not in (*USAGE_PROTOCOLS, 'LEGACY_TEXT', None))
            or (usage is not None and (protocol not in USAGE_PROTOCOLS or state != 'RETURNED'))):
        result['provider_usage'] = {'status':'INVALID_REPORT'}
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
        records=[]
        rejected=0
        if 'token_observation' in tables:
            for key, request, raw in c.execute('SELECT invocation_id,request_id,observation FROM token_observation ORDER BY rowid'):
                try:
                    record = decode_json(raw)
                    if record['invocation_id'] != key or record['request_id'] != request:
                        raise ValueError('misbound token observation')
                except (TypeError, ValueError, KeyError, RecursionError):
                    rejected += 1
                    continue
                records.append(record)
        ids={r['request_id'] for r in records}
        grouped={}
        for r in records:
            prior=r['provider_usage']
            if prior.get('status')=='ADAPTER_REPORTED':
                checked=provider_usage({k:v for k,v in prior.items() if k!='status'})
                if checked == prior and 'protocol' not in r:
                    # Old last-key-wins decoding cannot establish unique source fields.
                    checked = {'status':'LEGACY_UNVERIFIED'}
                elif (r.get('protocol') not in USAGE_PROTOCOLS
                      or r.get('backend_state') != 'RETURNED'):
                    checked = {'status':'INVALID_REPORT'}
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
                'rejected_observations':rejected,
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


SCOPE_DECL='token_scope_declaration_v1'
SCOPE_WITNESS='token_scope_witness_v1'

def require_scope(condition,message):
    if not condition: raise ValueError(message)


def scope_group(row):
    return (row['direction'],row['source'])


COHORT_POLICIES={'MATCH_COUNTS','MATCH_OCCURRENCES','DECLARED_SCOPE_ONLY'}

def scope_spec(value):
    require_scope(isinstance(value,dict) and set(value) in ({'basis','boundary','encoding','required'},{'basis','boundary','encoding','required','cohort_policy'}),
                  'scope needs basis, boundary, encoding and required source groups')
    require_scope(isinstance(value['basis'],str) and value['basis'].strip() and
                  isinstance(value['boundary'],str) and value['boundary'].strip() and
                  value['encoding'] in PINS,'invalid scope basis, boundary or encoding')
    require_scope('cohort_policy' not in value or value['cohort_policy'] in COHORT_POLICIES,'invalid cohort policy')
    groups=value['required']
    require_scope(isinstance(groups,list) and groups,'nonempty task-declared scope required')
    seen=set()
    for row in groups:
        require_scope(isinstance(row,dict) and set(row)=={'direction','source','expected_count'},'invalid required group')
        require_scope(row['direction'] in ('input','output') and isinstance(row['source'],str) and row['source'].strip(),'invalid required source')
        require_scope(row['expected_count'] is None or type(row['expected_count']) is int and row['expected_count']>=0,'invalid expected count')
        k=scope_group(row);require_scope(k not in seen,'duplicate required group');seen.add(k)
    return value


def scope_event(n,ref,name):
    event=n.event(ref)
    require_scope(event['kind']=='action_result','scope reference must be a returned action')
    action=event['action'];start=n.event(action['start_ref'])
    require_scope(action['status']=='RETURNED' and action['origin']=='PARTICIPANT_IMPORTED' and
                  start['kind']=='action_start' and start['action']['name']==name,'wrong scope event')
    result=action['result'];arguments=start['action']['arguments']
    require_scope(isinstance(result,dict),'invalid scope result')
    require_scope(arguments==({'contract':result.get('contract')} if name==SCOPE_DECL else result),'scope action/result mismatch')
    return result,action['target_preparation_ref']


def declared_scope(n,ref):
    data,prep_ref=scope_event(n,ref,SCOPE_DECL)
    # Resolve the entire declaration namespace for this preparation, not only
    # the caller-selected event. Generic imports must not create a weaker
    # alternative or hide a later conflicting declaration from the report.
    events=n.history()
    starts=[e for e in events if e['kind']=='action_start' and
            e['action']['name']==SCOPE_DECL and e['action']['target_preparation_ref']==prep_ref]
    require_scope(len(starts)==1,'ambiguous scope declaration; use a new explicit preparation')
    require_scope(n.event(ref)['action']['start_ref']==starts[0]['seq'],'noncanonical scope declaration')
    require_scope(isinstance(data,dict) and set(data)=={'criterion','contract'},'invalid recorded scope')
    prep=n.event(prep_ref);binding=prep.get('criterion_projection',{}).get('criterion_identity')
    require_scope(prep['kind']=='begin' and binding is not None and data['criterion']==binding,'scope criterion binding mismatch')
    # Both declaration events must occur while its own preparation is open.
    # Generic retrospective imports remain history, not admissible contracts.
    require_scope(prep_ref<starts[0]['seq']<ref and not any(
        e['kind'] in ('finish','abort') and e['turn']==prep['turn'] and prep_ref<e['seq']<ref
        for e in events),'scope declaration must complete before preparation closure')
    return scope_spec(data['contract']),binding,prep_ref


def append_scope_action(n, events, prep, name, args, result):
    # Existing event stream and same writer validators; call inside atomic().
    from notepad import action_record, action_result_record
    s=n.append('action_start',{'action':action_record(events,prep,name,args,'PARTICIPANT_IMPORTED')})
    a=action_result_record(n.history(),s,'RETURNED',result)
    r=n.append('action_result',{'action':a})
    n._replay(n.history())
    return r


def declare_scope(n,prep_ref,contract):
    spec=scope_spec(contract)
    with n.atomic():
        events=n.history();n._replay(events)
        state=n.state();prep=n.event(prep_ref)
        binding=prep.get('criterion_projection',{}).get('criterion_identity')
        require_scope(binding is not None and prep['kind']=='begin','scope declaration requires an identified criterion')
        starts=[e for e in events if e['kind']=='action_start' and e['action']['name']==SCOPE_DECL and e['action']['target_preparation_ref']==prep_ref]
        require_scope(len(starts)<=1,'ambiguous scope declaration')
        if starts:
            e=starts[0]
            require_scope(e['action']['arguments']=={'contract':spec},'scope already declared; preserve it and prepare explicitly')
            results=[r for r in events if r['kind']=='action_result' and r['action']['start_ref']==e['seq']]
            require_scope(len(results)==1,'incomplete scope declaration')
            declared_scope(n,results[0]['seq'])
            return results[0]['seq']
        require_scope('cohort_policy' in spec,'new scope must declare cohort policy')
        require_scope(state['pending'] and state['latest_preparation_ref']==prep_ref,'declare scope on the current pending preparation')
        return append_scope_action(n,events,prep_ref,SCOPE_DECL,{'contract':spec},{'criterion':binding,'contract':spec})


def normalize_witness(contract,value):
    require_scope(isinstance(value,dict) and set(value)=={'source_ref','groups'} and
                  isinstance(value['source_ref'],str) and value['source_ref'].strip(),'witness needs independent source locator')
    req={scope_group(x):x for x in contract['required']}
    require_scope(isinstance(value['groups'],list),'witness groups required')
    groups={};ids=set()
    for x in value['groups']:
        require_scope(isinstance(x,dict) and set(x)=={'direction','source','status','records'},'invalid witness group')
        k=scope_group(x)
        require_scope(k in req and k not in groups and x['status'] in ('COMPLETE_REPORTED','PARTIAL','UNAVAILABLE'),'unexpected or duplicate witness group')
        require_scope(isinstance(x['records'],list) and (x['status']!='UNAVAILABLE' or not x['records']),'invalid witness records')
        for r in x['records']:
            require_scope(isinstance(r,dict) and set(r)=={'id','sha256'} and isinstance(r['id'],str) and r['id'] and r['id'] not in ids and
                          isinstance(r['sha256'],str) and len(r['sha256'])==64 and all(c in '0123456789abcdef' for c in r['sha256']),'invalid or duplicate witness occurrence')
            ids.add(r['id'])
        groups[k]=x
    require_scope(set(groups)==set(req),'witness must enumerate every required group, including unavailable')
    return groups


def resolved_scope_witness(n,ref,witness_ref,prep,contract):
    witness,wprep=scope_event(n,witness_ref,SCOPE_WITNESS)
    start_ref=n.event(witness_ref)['action']['start_ref']
    require_scope(ref<start_ref<witness_ref and wprep==prep and witness.get('scope_ref')==ref,
                  'witness must start after the bound declaration completes')
    return normalize_witness(contract,witness['witness'])


def record_scope_witness(n,ref,witness):
    with n.atomic():
        events=n.history();n._replay(events)
        contract,criterion,prep=declared_scope(n,ref);normalize_witness(contract,witness)
        args={'scope_ref':ref,'witness':witness}
        starts=[e for e in events if e['kind']=='action_start' and e['action']['name']==SCOPE_WITNESS and e['action']['arguments']==args]
        require_scope(len(starts)<=1,'ambiguous witness')
        if starts:
            results=[r for r in events if r['kind']=='action_result' and r['action']['start_ref']==starts[0]['seq']]
            require_scope(len(results)==1,'incomplete scope witness')
            resolved_scope_witness(n,ref,results[0]['seq'],prep,contract)
            return results[0]['seq']
        return append_scope_action(n,events,prep,SCOPE_WITNESS,args,args)


def scoped_report(n,ref,witness_ref,inventory,meter):
    contract,criterion,prep=declared_scope(n,ref)
    require_scope(contract['encoding']==meter.encoding,'report tokenizer differs from declared scope')
    req={scope_group(x):x for x in contract['required']}
    groups={}
    if witness_ref is not None:
        groups=resolved_scope_witness(n,ref,witness_ref,prep,contract)
    observed=defaultdict(list)
    for row in inventory['records']: observed[scope_group(row)].append(row)
    findings=[];all_matched=True
    for k,r in req.items():
        g=groups.get(k);items=observed.pop(k,[])
        actual={x['id']:x['sha256'] for x in items}
        expected={x['id']:x['sha256'] for x in g['records']} if g else {}
        missing=sorted(set(expected)-set(actual));extra=sorted(set(actual)-set(expected)) if g else []
        mismatch=sorted(x for x in expected.keys() & actual.keys() if actual[x]!=expected[x])
        n_expected=r['expected_count']
        fixed_ok=n_expected is None or (len(expected)==n_expected and len(actual)==n_expected)
        matches=bool(g and g['status']=='COMPLETE_REPORTED' and fixed_ok and not missing and not extra and not mismatch and (not items or all(x['tokens'] is not None for x in items)))
        all_matched &= matches
        findings.append({'direction':k[0],'source':k[1],'expected_count':n_expected,
                         'witness_status':g['status'] if g else 'NO_WITNESS',
                         'witness_count':len(expected) if g else None,'missing_ids':missing,
                         'unexpected_ids':extra,'digest_mismatch_ids':mismatch,
                         'observed':summarize(items),'observed_occurrences':[{'id':i,'sha256':actual[i]} for i in sorted(actual)],'status':'MATCH_DECLARED_WITNESS' if matches else 'PARTIAL_OR_MISMATCH'})
    extra_groups=[{'direction':k[0],'source':k[1],'records':len(v)} for k,v in observed.items()]
    all_matched=bool(all_matched and not extra_groups and meter.status=='AVAILABLE')
    counted=summarize(inventory['records'])
    return {'schema':'tracer-scoped-token-report/v1','ledger_lineage':hashlib.sha256(n.raw_event(1)).hexdigest(),
            'through_event':n.history()[-1]['seq'],'criterion':criterion,'preparation_ref':prep,'scope_ref':ref,
            'witness_ref':witness_ref,'contract':contract,'tokenizer':meter.identity(),
            'status':'MATCH_DECLARED_WITNESS' if all_matched else 'PARTIAL_OR_MISMATCH',
            'required_groups':findings,'outside_scope_groups':extra_groups,
            'observed_subtotal':counted,'validated_tokens':(sum(x['tokens'] for x in inventory['records']) if all_matched else None),
            'witness_provenance':'PARTICIPANT_IMPORTED_INDEPENDENT_SOURCE_REPORTED','provider_usage':'UNKNOWN'}


def compare_scoped(left,right,kind):
    require_scope(kind in ('equivalent','declared_scope','cross_scope'),'explicit comparison kind required')
    a,b=left['contract'],right['contract']
    same=(left['criterion']==right['criterion'] and a['basis']==b['basis'] and
          a['encoding']==b['encoding'] and a['boundary']==b['boundary'] and
          a.get('cohort_policy')==b.get('cohort_policy') and
          {scope_group(x):x['expected_count'] for x in a['required']}=={scope_group(x):x['expected_count'] for x in b['required']} and
          left['tokenizer']==right['tokenizer'])
    matched=left['status']==right['status']=='MATCH_DECLARED_WITNESS'
    def occurrences(report):
        return {scope_group(x):x['observed_occurrences'] for x in report['required_groups']}
    l,r=occurrences(left),occurrences(right)
    counts_match={k:len(v) for k,v in l.items()}=={k:len(v) for k,v in r.items()}
    occurrence_match=l==r
    policy=a.get('cohort_policy','UNSPECIFIED_LEGACY')
    cohort_match=(counts_match if policy=='MATCH_COUNTS' else occurrence_match if policy=='MATCH_OCCURRENCES' else False)
    facts={'scope_and_criterion_match':same,'witnesses_match':matched,'cohort_policy':policy,
           'observed_group_counts_match':counts_match,'observed_occurrences_match':occurrence_match,
           'left':left,'right':right}
    if kind=='equivalent':
        if not same or not matched or not cohort_match:
            return {'status':'EQUIVALENT_COVERAGE_REJECTED',**facts}
        return {'status':'EQUIVALENT_MATCHED_COUNTS' if policy=='MATCH_COUNTS' else 'EQUIVALENT_MATCHED_OCCURRENCES',**facts}
    if kind=='declared_scope':
        return {'status':'DECLARED_SCOPE_COMPARISON' if same else 'DECLARED_SCOPE_COMPARISON_REJECTED',**facts}
    return {'status':'EXPLICIT_CROSS_SCOPE',**facts}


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
    p.add_argument('--declare-scope',type=Path,help='record task-declared scope before independent witness or counting')
    p.add_argument('--preparation-ref',type=int)
    p.add_argument('--record-witness',type=Path,help='record independent source inventory against scope')
    p.add_argument('--scope-ref',type=int,help='validate external source inventory against recorded task scope')
    p.add_argument('--witness-ref',type=int)
    p.add_argument('--compare',choices=('equivalent','declared_scope','cross_scope'))
    p.add_argument('--other-scope-ref',type=int)
    p.add_argument('--other-witness-ref',type=int)
    p.add_argument('--other-external',type=Path)
    a=p.parse_args()
    try:
        def read(path):return json.loads(path.read_text(encoding='utf-8'))
        if a.declare_scope or a.record_witness:
            require_scope(not (a.declare_scope and a.record_witness) and not a.external and not a.compare and not a.owned,'scope write is separate from measurement')
            with closing(Notepad(a.db)) as n:
                if a.declare_scope:
                    require_scope(a.preparation_ref is not None and a.scope_ref is None,'declaration needs preparation-ref')
                    ref=declare_scope(n,a.preparation_ref,read(a.declare_scope)); field='scope_ref'
                else:
                    require_scope(a.scope_ref is not None,'witness needs scope-ref')
                    ref=record_scope_witness(n,a.scope_ref,read(a.record_witness));field='witness_ref'
                print(json.dumps({'status':'RECORDED',field:ref}));return
        if a.scope_ref is not None or a.compare or a.witness_ref is not None:
            require_scope(a.scope_ref is not None and a.external is not None and not a.owned,'scoped report requires scope-ref and external evidence')
            meter=Meter(a.encoding)
            with closing(Notepad(a.db,readonly=True)) as n:
                n.db.execute('BEGIN')
                n._replay(n.history())
                left=scoped_report(n,a.scope_ref,a.witness_ref,external_inventory(a.external,meter),meter)
                if a.compare:
                    require_scope(a.other_scope_ref is not None and a.other_external is not None,'comparison requires another scope and evidence')
                    right=scoped_report(n,a.other_scope_ref,a.other_witness_ref,external_inventory(a.other_external,meter),meter)
                    report=compare_scoped(left,right,a.compare)
                else:report=left
            print(json.dumps(report,ensure_ascii=False,indent=None if a.compact else 2))
            if report['status'] in ('EQUIVALENT_COVERAGE_REJECTED','DECLARED_SCOPE_COMPARISON_REJECTED'):p.exit(2)
            return
        require_scope(a.preparation_ref is None and a.other_scope_ref is None and a.other_witness_ref is None and a.other_external is None,'unused scope arguments')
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
        report['criterion_accounting']='RAW_UNBOUND_INVENTORY'
        print(json.dumps(compact(report) if a.compact else report,ensure_ascii=False,indent=None if a.compact else 2))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as e:
        p.exit(1,'Token accounting unavailable: '+type(e).__name__+'\n')


if __name__=='__main__':
    main()
