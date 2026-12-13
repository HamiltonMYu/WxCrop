"""Version-gated crop ingest rules; one-shot, use-driven metadata checks.

Observation is not installation. Source changes enqueue ingest work and invalidate
only dependent receipts. An ingest worker must supply a validated, version-bound
bundle before it can be marked current. No sample IDs or benchmark assumptions.
"""
from __future__ import annotations
import contextlib,hashlib,json,math,os,threading,time
from Agents.File_Lock import lock_exclusive   # portable: fcntl does not exist on Windows
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_STATE=ROOT/'runtime'/'crop_source_audit.json'
RULE_VERSION='crop-source-audit/1'
INTERVAL_SECONDS=24*3600
SOURCES=('fsaid','cdl','csb')
POLICY={
 'rule_version':RULE_VERSION,'check_interval_seconds':INTERVAL_SECONDS,
 'trigger':'source_revision_change_or_first_ingest; rule changes also invalidate receipts',
 'query_date_is_update_trigger':False,'default_boundary':'FSAID',
 'preserve_original_crop':True,'extrapolate_missing_coverage':False,
 'compare_fsaid_only_same_base_year':True,'csb_is_independent_of_cdl':False,
 'historical_window_boundary_is_yearly_observation':False,
 'refresh_scope':'only registered ingest scopes depending on changed source',
 'source_check_is_not_completed_ingest':True,
 'check_mode':'on_user_activity_if_due','startup_or_idle_polling':False,
 'entry_points':['map_open','nonempty_crop_chat'],'failure_retry':'next_activity_after_1_hour',
}

def next_due(state):
 # Respect shorter retry backoff and migrate a persisted older, longer interval.
 previous=state.get('last_attempt')
 return min(state.get('next_check',0),previous+INTERVAL_SECONDS) if previous is not None else 0

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def audit_record(r):
 """Host-side deterministic validation of normalized ingestion records.

Producer supplies equal-area intersection fractions, upstream IDs and source
versions. This checks the data contract, not the correctness of remote sensing.
 """
 for key in ['parcel_id','fsaid_base_year','cdl_year','fsaid_crop','expected_cdl_codes','cdl_fractions','csb_coverage','csb_window']:
  if key not in r:raise ValueError('missing '+key)
 fractions={int(k):float(v) for k,v in r['cdl_fractions'].items()}
 if not fractions or any(not math.isfinite(v) or not 0<=v<=1 for v in fractions.values()):raise ValueError('invalid CDL fractions')
 if abs(sum(fractions.values())-1)>1e-6:raise ValueError('fractions must include unknown and sum to one')
 coverage=float(r['csb_coverage'])
 if not math.isfinite(coverage) or not 0<=coverage<=1+1e-6:raise ValueError('invalid CSB coverage')
 year=int(r['cdl_year']);base=int(r['fsaid_base_year']);window=list(map(int,r['csb_window']))
 if len(window)!=2 or not window[0]<=year<=window[1]:raise ValueError('year outside CSB window')
 expected=set(map(int,r['expected_cdl_codes']))
 valid={k:v for k,v in fractions.items() if k!=0};dominant=max(valid,key=valid.get) if sum(valid.values())>0 else None
 if year!=base:status='different_years'
 elif dominant is None:status='missing_cdl'
 elif r.get('fsaid_state')=='fallow' and dominant not in expected:status='land_cover_vs_production_state'
 elif not expected:status='unmapped_crop'
 elif dominant in expected:status='dominant_class_agrees'
 else:status='class_conflict'
 return {'parcel_id':str(r['parcel_id']),'year':year,'status':status,'original_fsaid_crop':r['fsaid_crop'],
         'cdl_dominant_code':dominant,'cdl_valid_coverage':1-fractions.get(0,0),
         'csb_coverage':min(1,coverage),'csb_uncovered_fraction':max(0,1-coverage),
         'requires_independent_evidence_to_resolve':status in ['class_conflict','land_cover_vs_production_state'],
         'independent_validation':False,'rule_version':RULE_VERSION}

class Store:
 def __init__(self,path=DEFAULT_STATE):self.path=Path(path)
 def read(self):
  if not self.path.exists():return {'schema':1,'sources':{},'scopes':{},'last_attempt':None,'next_check':0}
  return json.loads(self.path.read_text())
 @contextlib.contextmanager
 def transaction(self):
  self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.path.with_suffix('.lock').open('a') as f:
   lock_exclusive(f)
   state=self.read()
   yield state
   tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(state,indent=2,ensure_ascii=False,allow_nan=False));os.replace(tmp,self.path)
 def check(self,probes,now=None,force=False):
  now=time.time() if now is None else now
  # One cross-process lock covers due test and probes, preventing duplicate runs.
  with self.transaction() as s:
   if not force and now<next_due(s):return {'checked':False,'reason':'not_due','next_check':next_due(s)}
   changed=[];errors={}
   with ThreadPoolExecutor(max_workers=len(SOURCES)) as executor:
    futures={name:executor.submit(probes[name]) for name in SOURCES}
    for name in SOURCES:
     try:
      evidence=futures[name].result();revision=digest(evidence);old=s['sources'].get(name)
      s['sources'][name]={'revision':revision,'evidence':evidence,'last_success':now,'last_error':None}
      if old is None or old['revision']!=revision:changed.append(name)
     except Exception as exc:
      errors[name]=str(exc)
      if name in s['sources']:s['sources'][name]['last_error']=str(exc)
   for scope in s['scopes'].values():
    affected=set(changed)&set(scope['dependencies'])
    rules_changed=scope.get('rule_version')!=RULE_VERSION
    if affected or rules_changed:
     scope['status']='pending_ingest';scope['changed_sources']=sorted(affected);scope['requested_at']=now
   s.update(last_attempt=now,next_check=now+(3600 if errors else INTERVAL_SECONDS),last_errors=errors)
  return {'checked':True,'changed_sources':changed,'errors':errors,'next_check':s['next_check']}
 def register(self,scope_id,dependencies=SOURCES):
  if not scope_id or not set(dependencies)<=set(SOURCES):raise ValueError('invalid scope')
  with self.transaction() as s:
   existing=s['scopes'].get(scope_id)
   if existing and existing['dependencies']!=list(dependencies):raise ValueError('scope dependencies cannot silently change')
   if not existing:s['scopes'][scope_id]={'dependencies':list(dependencies),'status':'pending_ingest','rule_version':RULE_VERSION}
 def ingest(self,scope_id,bundle_path):
  """Only explicit version-bound staged bundles can promote a scope; never raw metadata."""
  content=Path(bundle_path).read_bytes();bundle=json.loads(content)
  if bundle.get('scope_id')!=scope_id or not bundle.get('records'):raise ValueError('wrong scope or empty bundle')
  artifacts=bundle.get('artifacts',[])
  if not artifacts:raise ValueError('staged source artifacts with sha256 are required')
  artifact_sources=set()
  for a in artifacts:
   p=Path(a['path']);p=p if p.is_absolute() else Path(bundle_path).resolve().parent/p
   with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
   if h!=a['sha256']:raise ValueError('artifact hash mismatch')
   artifact_sources.add(a['source'])
  with self.transaction() as s:
   scope=s['scopes'][scope_id];deps=scope['dependencies']
   if not set(deps)<=artifact_sources:raise ValueError('missing dependency artifacts')
   observed={k:s['sources'][k]['revision'] for k in deps}
   if bundle.get('source_revisions')!=observed:raise ValueError('stale or mismatched source revisions')
   if any(s['sources'][k].get('last_error') for k in deps):raise ValueError('upstream revision currently unconfirmed')
   key=digest({'revisions':observed,'scope':scope_id,'rules':RULE_VERSION,'bundle_hash':hashlib.sha256(content).hexdigest()})
   if scope.get('status')=='current' and scope.get('cache_key')==key:return {'reused':True,'cache_key':key}
   checked=[audit_record(r) for r in bundle['records']]
   ids=[(r['parcel_id'],r['year']) for r in checked]
   if len(ids)!=len(set(ids)):raise ValueError('duplicate parcel/year')
   results_path=self.path.parent/'crop_source_receipts'/f'{key}.json';results_path.parent.mkdir(exist_ok=True)
   results_path.write_text(json.dumps({'scope_id':scope_id,'results':checked,'revisions':observed,'artifacts':artifacts},ensure_ascii=False))
   scope.update(status='current',cache_key=key,rule_version=RULE_VERSION,source_revisions=observed,receipt=str(results_path),verified_at=time.time(),records=len(checked),changed_sources=[])
  return {'reused':False,'cache_key':key,'records':len(checked)}
 def status(self):
  s=self.read();now=time.time()
  return {'policy':POLICY,'last_check':s.get('last_attempt'),'next_check':next_due(s),
          'check_due':now>=next_due(s),'last_errors':s.get('last_errors',{}),'sources':s['sources'],
          'scopes':{k:{**v,'status':'pending_ingest' if v.get('rule_version')!=RULE_VERSION else v['status']} for k,v in s['scopes'].items()},
          'state':'not_checked' if not s['sources'] else 'no_ingested_scopes' if not s['scopes'] else 'see_scope_status',
          'meaning':'Metadata checks do not imply statewide parcel validation; only explicitly listed scopes have receipts.'}

class _ArchiveLinks(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.hrefs=[]
 def handle_starttag(self,tag,attrs):
  if tag.lower()=='a':
   href=dict(attrs).get('href')
   if href:self.hrefs.append(href)

def official_probes():
 import requests
 sessions=threading.local()
 def session():
  if not hasattr(sessions,"client"):sessions.client=requests.Session()
  return sessions.client
 def get(url,params=None):
  r=session().get(url,params=params,timeout=(10,25));r.raise_for_status();return r
 def archive(page,predicate):
  parser=_ArchiveLinks();parser.feed(get(page).text)
  urls=sorted({urljoin(page,href) for href in parser.hrefs if predicate(href)})
  if not urls:raise ValueError('official archive links missing; do not interpret as deletion')
  records=[]
  for u in urls:
   r=session().head(u,allow_redirects=True,timeout=(10,25));r.raise_for_status()
   records.append({'url':u,'etag':r.headers.get('ETag'),'last_modified':r.headers.get('Last-Modified'),'content_length':r.headers.get('Content-Length')})
  return {'archives':records,'revision_strength':'upstream_metadata_not_full_content_hash'}
 def cdl():
  base='https://pdi.scinet.usda.gov/image/rest/services/CDL_WM/ImageServer'
  service=get(base,{'f':'json'}).json();cat=get(base+'/query',{'f':'json','where':'1=1','outFields':'OBJECTID,Name,Year','returnGeometry':'false'}).json()
  if 'error' in service or 'error' in cat or cat.get('exceededTransferLimit') or not cat.get('features'):raise ValueError('invalid/incomplete CDL catalogue')
  item=get('https://pdi.scinet.usda.gov/portal/sharing/rest/content/items/'+service['serviceItemId'],{'f':'json'}).json()
  if 'modified' not in item:raise ValueError('CDL item revision unavailable')
  return {'catalogue':sorted([v['attributes'] for v in cat['features']],key=lambda x:x['OBJECTID']),'service_item':service['serviceItemId'],'modified':item['modified'],'pixel_size':[service.get('pixelSizeX'),service.get('pixelSizeY')],'revision_strength':'upstream_metadata_not_full_content_hash'}
 return {'fsaid':lambda:archive('https://www.fdacs.gov/Agriculture-Industry/Water/Agricultural-Water-Supply-Planning',lambda u:u.lower().endswith('.gdb.zip') and 'fsaid' in u.lower()),
         'cdl':cdl,
         'csb':lambda:archive('https://www.nass.usda.gov/Research_and_Science/Crop-Sequence-Boundaries/index.php',lambda u:'NationalCSB_' in u and u.lower().endswith('.zip'))}

class ActivityChecker:
 """No constructor/startup I/O, timer, retry loop, or recurring worker."""
 def __init__(self,store=None,probes_factory=None):
  self.store=store or Store();self.probes_factory=probes_factory or official_probes
  self._guard=threading.Lock();self._worker=None
 def request(self):
  # The HTTP caller never acquires the potentially long-lived cross-process lock.
  try:
   with self._guard:
    if self._worker and self._worker.is_alive():return {'scheduled':False,'reason':'in_flight'}
    due=next_due(self.store.read())
    if time.time()<due:return {'scheduled':False,'reason':'not_due','next_check':due}
    def run():
     try:self.store.check(self.probes_factory())
     except Exception:
      import logging;logging.getLogger(__name__).exception('Use-driven crop source check failed')
    self._worker=threading.Thread(target=run,name='crop-source-check-on-use',daemon=True)
    self._worker.start()
    return {'scheduled':True,'reason':'due','nonblocking':True}
  except Exception:
   import logging;logging.getLogger(__name__).exception('Could not schedule crop source check')
   return {'scheduled':False,'reason':'unavailable','existing_data_preserved':True}

_activity_checker=ActivityChecker()

def request_check_if_due():
 """Called only at a map-open / chat activity entry, never on a timer."""
 return _activity_checker.request()

def get_status():
 from Agents.Crop_Source_Query import get_status as comparison_status
 result=Store().status()
 result['statewide_comparison']=comparison_status()
 return result

TOOL={'type':'function','function':{'name':'crop_source_audit_status','description':'Read source-update schedule and scoped ingest audit status. Local only; no downloads. Not proof of statewide validation.','parameters':{'type':'object','properties':{},'additionalProperties':False}}}
INSTRUCTIONS='''Crop-source ingestion rules: FSAID is the default parcel boundary. Preserve original crop, base year and provenance. CDL is annual pixel composition, not a daily crop observation. CSB uses a multi-year boundary and CDL-derived labels, not independent truth. Do not infer production value from cover class or fill uncovered land. Query-date changes never trigger source refresh. Use crop_source_audit_status for update/validation status; only scopes with completed receipts were ingested. New source metadata or pending_ingest is not completed validation. Resolve conflicts only with additional evidence; never automatically overwrite FSAID.'''
