import hashlib,json
from pathlib import Path
import pytest
from Agents.Crop_Source_Audit import Store,audit_record,INTERVAL_SECONDS,SOURCES

def record(**kw):
 r={'parcel_id':'arbitrary-field','fsaid_base_year':2023,'cdl_year':2023,'fsaid_crop':'test-crop','expected_cdl_codes':[2], 'cdl_fractions':{'2':.6,'10':.3,'0':.1},'csb_coverage':.7,'csb_window':[2018,2025]};r.update(kw);return r

def probes(v=1):return {k:lambda k=k:{'revision':v,'source':k} for k in SOURCES}

def bundle(tmp,s,rows=None):
 revisions={k:v['revision'] for k,v in s.read()['sources'].items()};art=[]
 for k in SOURCES:
  p=tmp/(k+'.dat');p.write_text('source '+k);art.append({'source':k,'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 b=tmp/'bundle.json';b.write_text(json.dumps({'scope_id':'area-a','source_revisions':revisions,'artifacts':art,'records':rows or [record()]}));return b

def test_due_gate_and_single_source_invalidation(tmp_path):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('area-a');b=bundle(tmp_path,s);s.ingest('area-a',b)
 def forbidden():raise AssertionError('not-due checks must not fetch')
 assert not s.check({k:forbidden for k in SOURCES},now=101)['checked']
 assert not s.check(probes(),now=100+INTERVAL_SECONDS)['changed_sources']
 assert s.status()['scopes']['area-a']['status']=='current'
 p=probes();p['cdl']=lambda:{'revision':2,'source':'cdl'}
 assert s.check(p,now=100+2*INTERVAL_SECONDS)['changed_sources']==['cdl']
 assert s.status()['scopes']['area-a']['status']=='pending_ingest'
 with pytest.raises(ValueError,match='stale'):s.ingest('area-a',b)

def test_failed_check_preserves_installed_receipt(tmp_path):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('area-a');s.ingest('area-a',bundle(tmp_path,s));before=s.read()['scopes']['area-a']['cache_key']
 p=probes()
 def unavailable():raise OSError('upstream unavailable')
 p['csb']=unavailable
 x=s.check(p,now=100+INTERVAL_SECONDS);assert x['errors']['csb'];assert s.read()['scopes']['area-a']['cache_key']==before
 with pytest.raises(ValueError,match='unconfirmed'):s.ingest('area-a',bundle(tmp_path,s))

def test_reuse_and_corrupt_bundle_do_not_publish(tmp_path,monkeypatch):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('area-a');b=bundle(tmp_path,s);assert not s.ingest('area-a',b)['reused']
 def forbidden(_):raise AssertionError('repeat ingestion must reuse receipt')
 monkeypatch.setattr('Agents.Crop_Source_Audit.audit_record',forbidden)
 assert s.ingest('area-a',b)['reused']
 (tmp_path/'cdl.dat').write_text('corrupted')
 with pytest.raises(ValueError,match='hash'):s.ingest('area-a',b)
 assert s.read()['scopes']['area-a']['status']=='current'

def test_temporal_semantic_and_missing_rules():
 assert audit_record(record())['status']=='dominant_class_agrees'
 assert audit_record(record(cdl_year=2021))['status']=='different_years'
 assert audit_record(record(cdl_fractions={'10':1}))['status']=='class_conflict'
 assert audit_record(record(fsaid_state='fallow',cdl_fractions={'212':1}))['status']=='land_cover_vs_production_state'
 assert audit_record(record(cdl_fractions={'0':1}))['status']=='missing_cdl'
 assert audit_record(record(expected_cdl_codes=[]))['status']=='unmapped_crop'
 assert audit_record(record())['csb_uncovered_fraction']==pytest.approx(.3)

@pytest.mark.parametrize('changes',[{'cdl_fractions':{'2':.9}}, {'cdl_fractions':{'2':float('nan')}},{'csb_coverage':1.1},{'cdl_year':2000}])
def test_reject_invalid_contract(changes):
 with pytest.raises(ValueError):audit_record(record(**changes))

def test_duplicate_rows_cannot_publish(tmp_path):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('area-a')
 with pytest.raises(ValueError,match='duplicate'):s.ingest('area-a',bundle(tmp_path,s,[record(),record()]))
 assert s.read()['scopes']['area-a']['status']=='pending_ingest'

def test_rule_change_invalidates_receipts_even_without_source_change(tmp_path,monkeypatch):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('area-a');s.ingest('area-a',bundle(tmp_path,s))
 monkeypatch.setattr('Agents.Crop_Source_Audit.RULE_VERSION','new-general-rules')
 assert s.status()['scopes']['area-a']['status']=='pending_ingest'
 s.check(probes(),now=100+INTERVAL_SECONDS)
 assert s.read()['scopes']['area-a']['status']=='pending_ingest'

def test_new_unrelated_source_does_not_invalidate_single_source_scope(tmp_path):
 s=Store(tmp_path/'state.json');s.check(probes(),now=100);s.register('cdl-only',dependencies=['cdl'])
 with s.transaction() as state:state['scopes']['cdl-only']['status']='current'
 p=probes();p['csb']=lambda:{'revision':2,'source':'csb'}
 s.check(p,now=100+INTERVAL_SECONDS)
 assert s.status()['scopes']['cdl-only']['status']=='current'

def test_activity_is_lazy_nonblocking_and_deduplicated(tmp_path):
 import threading
 from Agents.Crop_Source_Audit import ActivityChecker
 entered=threading.Barrier(4);release=threading.Event();calls=[]
 def probe(name):
  calls.append(name);entered.wait(timeout=3);assert release.wait(timeout=3)
  return {'revision':1,'source':name}
 factory=lambda:{k:lambda k=k:probe(k) for k in SOURCES}
 checker=ActivityChecker(Store(tmp_path/'state.json'),factory)
 assert checker._worker is None and calls==[] # unused app has zero work
 assert checker.request()['scheduled'] # returns while all probes remain blocked
 entered.wait(timeout=3)
 assert checker.request()['reason']=='in_flight'
 assert len(calls)==3
 release.set();checker._worker.join(timeout=3);assert not checker._worker.is_alive()
 assert checker.request()['reason']=='not_due'
 assert len(calls)==3


def test_activity_unavailable_source_retries_only_on_later_use(tmp_path,monkeypatch):
 from Agents.Crop_Source_Audit import ActivityChecker
 monkeypatch.setattr('Agents.Crop_Source_Audit.time.time',lambda:100)
 calls=[]
 def bad():calls.append('csb');raise OSError('offline')
 p=probes();p['csb']=bad
 checker=ActivityChecker(Store(tmp_path/'state.json'),lambda:p)
 checker.request();checker._worker.join(timeout=3)
 assert checker.request()['reason']=='not_due' and len(calls)==1
 monkeypatch.setattr('Agents.Crop_Source_Audit.time.time',lambda:3701)
 assert len(calls)==1 and not checker._worker.is_alive() # elapsed time alone starts nothing
 assert checker.request()['scheduled']
 checker._worker.join(timeout=3);assert len(calls)==2


def test_multiple_server_workers_only_probe_once(tmp_path):
 import threading
 from Agents.Crop_Source_Audit import ActivityChecker
 calls=[];release=threading.Event();started=threading.Event()
 def probe(name):
  calls.append(name);started.set();assert release.wait(timeout=3);return {'source':name}
 factory=lambda:{k:lambda k=k:probe(k) for k in SOURCES}
 a=ActivityChecker(Store(tmp_path/'state.json'),factory)
 b=ActivityChecker(Store(tmp_path/'state.json'),factory)
 assert a.request()['scheduled'];assert started.wait(timeout=3)
 assert b.request()['scheduled'] # another process/thread may queue, but will not duplicate requests
 release.set();a._worker.join(timeout=3);b._worker.join(timeout=3)
 assert sorted(calls)==sorted(SOURCES)


def test_old_weekly_gate_migrates_to_daily(tmp_path):
 from Agents.Crop_Source_Audit import next_due
 assert next_due({'last_attempt':100,'next_check':100+7*86400})==100+86400
 assert next_due({'last_attempt':100,'next_check':3700})==3700


def test_http_entry_hooks_without_model_or_app_startup():
 import ast
 from types import SimpleNamespace
 tree=ast.parse(Path('api.py').read_text())
 functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
 startup=ast.unparse(functions['_startup']) if '_startup' in functions else ''
 assert 'start_monitor' not in startup and 'request_check_if_due' not in startup
 assert '_stop_crop_source_monitor' not in functions
 # Metadata/status GET and parcel/date queries must stay read-only.
 for name in ['crop_source_audit','crop_parcels','crop_counties']:
  assert 'request_check_if_due' not in ast.unparse(functions[name])
 chat=ast.unparse(functions['crop_chat'])
 assert 'request_check_if_due' not in chat
 frontend=Path('web/crop.js').read_text()
 assert '/api/v1/crop/source-audit/check-if-due' not in frontend

def test_standard_library_archive_parser_handles_real_link_forms():
 from Agents.Crop_Source_Audit import _ArchiveLinks
 p=_ArchiveLinks();p.feed('''<A HREF='/data/file.gdb.zip?a=1&amp;b=2'>dataset</A><a name="anchor">none</a><a href="/csb.zip">CSB</a>''')
 assert p.hrefs==['/data/file.gdb.zip?a=1&b=2','/csb.zip']
