"""Host observation -> supported facts. No reference data, question IDs or APIs.

Hashes bind payloads, not authenticity; callers must pass host-recorded observations.
Tool-specific null policies and completeness remain part of the proof boundary.
"""
from copy import deepcopy
import math
from Agents import Crop_Query_Contracts as q


def unit(e):
    if e['op']=='ratio':return 'percent' if e['scale']==100 else 'ratio'
    return {'count':'polygons','count_nonnull':'non-null values','nunique':'distinct values'}.get(e['op'],q.UNITS.get(e['field'],e['field']))


def integer(v):return type(v) in (int,float) and math.isfinite(v) and v>=0 and int(v)==v

def number(v):return v is None or type(v) in (int,float) and math.isfinite(v)

def leaf(op,field,filters,group=()):
    return q.canonical_expression({'op':op,'field':field,'filters':deepcopy(filters),'group_by':list(group),'order':'desc','limit':100,'include_ties':True})


def scoped(filters):
    """Remove only clauses logically implied by explicit literal equality."""
    fs=q.canonical_filters(filters);eq={}
    for f in fs:
        if f['op']=='eq' and type(f.get('value')) in (str,int,float,bool):
            # Multiple unequal equalities are not simplified into a satisfiable scope.
            if f['col'] in eq and eq[f['col']]!=f['value']:return fs
            eq[f['col']]=f['value']
    output=[]
    for f in fs:
        if f['col'] in eq:
            value=eq[f['col']]
            if f['op']=='in' and isinstance(f['value'],list) and value in f['value']:continue
            if f['op']=='notnull':continue
        output.append(f)
    return output


def scope_equal(a,b):return scoped(a)==scoped(b)

def valid_result(e,r):
    try:
        gs=e.get('group_by',[])
        if r['group_by']!=gs or r['unit']!=unit(e):return False
        rows=r['rows']
        if not isinstance(rows,list) or (not gs and len(rows)!=1):return False
        if any(not number(row['value']) for row in rows):return False
        if e['op'] in {'count','count_nonnull','nunique'} and any(not integer(row['value']) for row in rows):return False
        if e['op']=='sum' and any(row['value'] is None for row in rows):return False
        if 'matched_rows' in r and not integer(r['matched_rows']):return False
        if gs:
            if not integer(r['total_groups']) or r['total_groups']<len(rows):return False
            keys=[tuple((type(row[g]).__name__,str(row[g])) for g in gs) for row in rows]
            if len(keys)!=len(set(keys)):return False
            if 'matched_rows' in r and e['op'] in {'count','count_nonnull'}:
                total=sum(row['value'] for row in rows)
                if total>r['matched_rows']:return False
                if e['op']=='count' and len(rows)==r['total_groups'] and total!=r['matched_rows']:return False
        if e['op']=='count' and not gs and 'matched_rows' in r and rows[0]['value']!=r['matched_rows']:return False
        if e['op']=='count_nonnull' and not gs and 'matched_rows' in r and rows[0]['value']>r['matched_rows']:return False
        if e['op']=='sum' and not gs and r.get('matched_rows')==0 and rows[0]['value']!=0:return False
        return True
    except (KeyError,TypeError,ValueError):return False


def project(packets,source):
    facts=[];origins={};rejected=[]
    def emit(e,r,packet,rule,path,**extra):
        if not valid_result(e,r):raise ValueError('invalid_result_shape_or_unit')
        f=q.receipt(e,r,source);facts.append(f)
        origins.setdefault(f['fact_id'],[]).append({'observation_id':packet['id'],'rule':rule,'path':path,**extra})
        return f
    def scalar(e,value,packet,rule,path,matched=None,**extra):
        r={'rows':[{'value':value}],'unit':unit(e),'group_by':[],'total_groups':1}
        if matched is not None:r['matched_rows']=matched
        return emit(e,r,packet,rule,path,**extra)
    def typed(e,r,packet,path):
        if not valid_result(e,r):raise ValueError('invalid_typed_result')
        if e.get('group_by'):
            if len(r['rows'])<min(e['limit'],r['total_groups']):raise ValueError('typed_group_output_shorter_than_contract')
            if not e['include_ties'] and len(r['rows'])!=min(e['limit'],r['total_groups']):raise ValueError('typed_group_output_wrong_length')
            previous=object();rank=0
            for i,row in enumerate(r['rows'],1):
                if row['value']!=previous:rank=i
                if row.get('rank')!=rank or (rank if e['include_ties'] else i)>e['limit']:raise ValueError('typed_group_rank_mismatch')
                previous=row['value']
            sign=-1 if e['order']=='desc' else 1
            expected=sorted(r['rows'],key=lambda row:(row['value'] is None,sign*row['value'] if row['value'] is not None else 0,tuple(str(row[g]) for g in e['group_by'])))
            if r['rows']!=expected:raise ValueError('typed_group_order_mismatch')
        emit(e,r,packet,'typed_result',path)
        if e['op']=='ratio':
            n,d=e['numerator'],e['denominator'];nr,dr=r['numerator'],r['denominator']
            if not valid_result(n,nr) or not valid_result(d,dr):raise ValueError('invalid_ratio_operands')
            nv,dv=nr['rows'][0]['value'],dr['rows'][0]['value']
            val=None if nv is None or dv in (0,None) else e['scale']*nv/dv
            if r['rows'][0]['value']!=val:raise ValueError('inconsistent_ratio_value')
            typed(n,nr,packet,path+['numerator']);typed(d,dr,packet,path+['denominator'])
            return
        if 'matched_rows' in r:
            count=leaf('count','ALG_ID',e['filters'])
            scalar(count,r['matched_rows'],packet,'full_scope_matched_rows',path+['matched_rows'],matched=r['matched_rows'])
        gs=e['group_by']
        if gs:
            for i,row in enumerate(r['rows']):
                # Typed renderer conflates literal '(missing)' and missing keys.
                # Without an unambiguous encoding neither may be projected.
                if any(row[g]=='(missing)' or row[g] is None for g in gs):continue
                fs=e['filters']+[{'col':g,'op':'eq','value':row[g]} for g in gs]
                ce=leaf(e['op'],e['field'],fs)
                scalar(ce,row['value'],packet,'typed_group_cell',path+['rows',i])
        elif e['op']=='sum' and e['field'] in q.NUMERIC_FIELDS and 'matched_rows' in r:
            # Successful strict sum rejects every missing measurement.
            ne=leaf('count_nonnull',e['field'],e['filters'])
            scalar(ne,r['matched_rows'],packet,'strict_sum_nonnull_count',path,matched=r['matched_rows'])
            se=leaf('sum',e['field'],e['filters']+[{'col':e['field'],'op':'notnull','value':None}])
            scalar(se,r['rows'][0]['value'],packet,'strict_sum_nonnull_scope',path,matched=r['matched_rows'])
    for p in packets:
        checkpoint=len(facts);before=deepcopy(origins)
        try:
            if p.get('error') or not p.get('invariant_validation',{}).get('valid',True):raise ValueError('failed_observation')
            result=p['result'];args=p['args']
            if p['tool']=='parcel_expression':
                fact=result['fact'];e=q.canonical_expression(args['expression'])
                if not q.verify_receipt(fact,e,source):raise ValueError('source_digest_or_executed_scope_mismatch')
                typed(e,fact['result'],p,['fact','result'])
            elif p['tool']=='query_parcels':
                if q.source_identity(result.get('data_version',{}))!=q.source_identity(source):raise ValueError('query_source_mismatch')
                matched=result['matched_parcels']
                if not integer(matched):raise ValueError('invalid_matched_count')
                fs=q.canonical_filters(args.get('filters') or []);gs=args.get('group_by') or [];gs=[gs] if isinstance(gs,str) else gs
                count=leaf('count','ALG_ID',fs)
                scalar(count,matched,p,'query_matched_parcels',['matched_parcels'],matched=matched)
                aggregates=args.get('aggregates') or []
                aliases=[a.get('as') or a.get('func','sum')+'_'+a['col'] for a in aggregates]
                if len(set(aliases))!=len(aliases) or set(gs)&set(aliases):raise ValueError('alias_collision')
                rows=result['groups'] if gs and aggregates else [result.get('aggregate',{})]
                if gs and aggregates:
                    coverage=result.get('coverage',{})
                    if (not integer(result.get('n_groups')) or result['n_groups']<len(rows) or
                        coverage.get('matched_rows')!=matched or coverage.get('total_groups')!=result['n_groups'] or
                        coverage.get('returned_groups')!=len(rows) or coverage.get('truncated')!=(len(rows)<result['n_groups']) or
                        coverage.get('numeric_policy')!='unrounded'):raise ValueError('inconsistent_group_coverage')
                    keys=[tuple((type(row[g]).__name__,str(row[g])) for g in gs) for row in rows]
                    if len(keys)!=len(set(keys)):raise ValueError('duplicate_groups')
                for a,alias in zip(aggregates,aliases):
                    op=a.get('func','sum');field=a['col']
                    # query_parcels numeric coercion/NULL behavior is not silently
                    # promoted into the strict expression contract.
                    if op not in {'count','count_nonnull','sum'}:continue
                    strict_sum=op!='sum'
                    if op=='sum' and field in q.NUMERIC_FIELDS:
                        strict_sum=matched==0 or any(f['col']==field and f['op']=='notnull' for f in fs)
                        nonnull=[otheralias for other,otheralias in zip(aggregates,aliases) if other['col']==field and other.get('func')=='count_nonnull']
                        complete=not gs or len(rows)==result['n_groups']
                        if nonnull and complete:
                            strict_sum |= all(integer(row[nonnull[0]]) for row in rows) and sum(row[nonnull[0]] for row in rows)==matched
                    if not strict_sum:continue
                    e=leaf(op,field,fs,gs)
                    r={'rows':[{**{g:row[g] for g in gs},'value':row[alias]} for row in rows],
                       'unit':unit(e),'group_by':gs,'matched_rows':matched,'total_groups':result['n_groups'] if gs else 1}
                    # This is an observed table with its own completeness, not a
                    # claim that an arbitrary canonical top-k query was executed.
                    if gs:
                        emit(e,r,p,'query_aggregate_table',['groups'],complete=len(rows)==result['n_groups'])
                        for i,row in enumerate(r['rows']):
                            scoped_fs=fs+[{'col':g,'op':'isnull' if row[g] is None else 'eq','value':row[g]} for g in gs]
                            scalar(leaf(op,field,scoped_fs),row['value'],p,'query_group_cell',['groups',i,alias])
                    else:scalar(e,r['rows'][0]['value'],p,'query_aggregate',['aggregate',alias],matched=matched)
            else:continue
        except (KeyError,TypeError,ValueError,IndexError) as exc:
            # Invalid observations contribute neither facts nor derived metadata.
            del facts[checkpoint:];origins=before
            rejected.append({'observation_id':p.get('id'),'reason':str(exc)})
    return {'facts':facts,'origins':origins,'rejected':rejected}
