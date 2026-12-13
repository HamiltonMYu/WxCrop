"""Conservative receipt reuse: preserve missing-key encoding and float evaluation order."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
from Agents import Crop_Query_Contracts as q
from Agents import Crop_Evidence_Adapters as a, Crop_Evidence_Rules as prior


def scope(fs,source):
    constants={'FSAID_VERSION':source.get('fsaid_dataset'),'FSAID_BASE_YEAR':source.get('fsaid_base_year')}
    return a.scoped([f for f in fs if not (f['op']=='eq' and f['col'] in constants and f.get('value')==constants[f['col']])])


def metric_matches(x,y):
    return x['op']==y['op'] and (x['op']=='count' or x.get('field')==y.get('field'))


def ranked(rows,e):
    groups=e['group_by'];sign=-1 if e['order']=='desc' else 1
    rows=deepcopy(rows)
    rows.sort(key=lambda r:(r['value'] is None,sign*r['value'] if r['value'] is not None else 0,tuple(str(r[g]) for g in groups)))
    previous=object();rank=0
    for i,row in enumerate(rows,1):
        if row['value']!=previous:rank=i
        row['rank']=rank;previous=row['value']
    return [r for i,r in enumerate(rows,1) if (r['rank'] if e['include_ties'] else i)<=e['limit']],len(rows)


def same_rows(f,g):
    if f['result']['group_by']!=g['result']['group_by'] or f['result']['unit']!=g['result']['unit']:return False
    x,y=f['result']['rows'],g['result']['rows']
    if len(x)!=len(y):return False
    groups=f['result']['group_by']
    return all(all(i.get(k)==j.get(k) for k in groups+(['rank'] if groups else [])) and prior.close(i['value'],j['value']) for i,j in zip(x,y))


def resolution(target,fact,origins,source):
    """Reuse a compatible scalar or a complete table, never a partial total."""
    e=fact['expression'];r=fact['result'];gs=e.get('group_by',[]);tg=target.get('group_by',[])
    if target['op']=='ratio':
        if e==target and any(o['rule']=='typed_result' for o in origins):return fact,{'rule':'direct_ratio','input_fact_id':fact['fact_id']}
        return None
    if e['op']=='ratio' or not metric_matches(e,target) or scope(e['filters'],source)!=scope(target['filters'],source):return None
    if not gs and not tg:
        result=deepcopy(r);result['unit']=a.unit(target)
        return q.receipt(target,result,source),{'rule':'equivalent_scalar_scope','input_fact_id':fact['fact_id']}
    if not gs:return None
    # Exact executed typed query may legitimately return a truncated top-k.
    if e==target and any(o['rule']=='typed_result' for o in origins):return fact,{'rule':'exact_typed_table','input_fact_id':fact['fact_id']}
    if r['total_groups']!=len(r['rows']) or not set(tg)<=set(gs):return None
    if any(row[g] is None or row[g]=='(missing)' for row in r['rows'] for g in tg):return None
    if set(tg)==set(gs):
        rows=[{**{g:row[g] for g in tg},'value':row['value']} for row in r['rows']]
    elif target['op'] in {'count','count_nonnull'}:
        buckets=defaultdict(list)
        for row in r['rows']:buckets[tuple(row[g] for g in tg)].append(row['value'])
        rows=[]
        for keys,values in buckets.items():
            if any(v is None for v in values):return None
            v=sum((Fraction(str(v)) for v in values),Fraction(0))
            rows.append({**dict(zip(tg,keys)),'value':int(v) if target['op'] in {'count','count_nonnull'} else float(v)})
        if not tg and not rows:rows=[{'value':0}]
    else:return None  # Never average group means or combine quantiles/distinct counts.
    if tg:rows,total=ranked(rows,target)
    else:total=1
    result={'rows':rows,'unit':a.unit(target),'group_by':tg,'total_groups':total}
    if 'matched_rows' in r:result['matched_rows']=r['matched_rows']
    return q.receipt(target,result,source),{'rule':'complete_table_rollup_or_reorder','input_fact_id':fact['fact_id'],'source_total_groups':r['total_groups']}


def inspect(expression,packets,source,capabilities,budget,ambiguities=()):
    if ambiguities:return {'status':'needs_clarification','calls':[],'fact':None,'reasons':list(ambiguities)}
    if any(v is None for v in q.source_identity(source).values()):return {'status':'unsupported','calls':[],'fact':None,'reason':'incomplete_source'}
    target=q.canonical_expression(expression);projection=a.project(packets,source)
    common={'projection_rejections':projection['rejected'],'projected_fact_count':len(projection['facts'])}
    if target.get('group_by'):
        nodes={prior.key(target):target}
    else:
        try:nodes,_=prior.graph(target)
        except (KeyError,ValueError,TypeError):nodes={prior.key(target):target}
    normalized=[];bindings={}
    for node in nodes.values():
        for fact in projection['facts']:
            item=resolution(node,fact,projection['origins'][fact['fact_id']],source)
            if item:
                f,proof=item;normalized.append(f)
                bindings.setdefault(f['fact_id'],[]).append({'resolution':proof,'origins':projection['origins'][fact['fact_id']]})
    if target.get('group_by') or target['op'] not in prior.ALLOWED:
        if normalized:
            if not all(same_rows(normalized[0],f) for f in normalized[1:]):
                result={'status':'conflicting_evidence','calls':[],'fact':None}
            else:result={'status':'ready','calls':[],'fact':normalized[0],'proof':{'rule':'observed','fact_id':normalized[0]['fact_id'],'expression':target}}
        elif target['op'] not in q.AGGREGATES:result={'status':'unsupported','calls':[],'fact':None}
        elif not prior.permitted(target,capabilities):result={'status':'unavailable_under_capabilities','calls':[],'fact':None}
        elif budget<1:result={'status':'unavailable_under_budget','calls':[],'fact':None,'minimum_calls':1}
        else:result={'status':'needs_evidence','calls':[target],'fact':None,'minimum_calls':1}
    else:result=prior.inspect(target,normalized,source,capabilities,budget)
    return {**common,**result,'evidence_bindings':bindings,'normalized_facts':normalized}
