"""Input screening rules, never truth/accuracy or a loss prediction.

All flags are retained. A missing/rejected parcel is missing contribution, not
zero economic loss. A historical proxy can only be used by explicit opt-in.
"""
import math
RULE_VERSION='statewide-crop-input/1'

def assess(r,threshold=.8):
 if threshold not in (.6,.8,.9):raise ValueError('Use a predeclared screening threshold')
 flags=[]
 geometry_ok=bool(r.get('geometry_valid')) and not r.get('source_parcel_overlap_flag',False) and abs(r.get('geometry_repair_area_delta_m2',math.inf))<=max(1.,1e-6*r.get('geometry_area_m2',0))
 if not geometry_ok:flags.append('geometry_unresolved_or_materially_changed')
 raster_ok=r.get('cdl_status')=='ok' and r.get('cdl_valid_coverage',0)>=threshold
 if not raster_ok:flags.append('cdl_missing_incomplete_or_failed')
 mapped=len(r.get('expected_cdl_codes',[]))>0
 if not mapped:flags.append('crop_label_not_comparable_to_cdl')
 if r.get('mapping_specificity') in ('broad_group','multi_crop_union'):flags.append('group_or_multi_crop_only')
 fallow=r.get('fsaid_state')=='fallow'
 if fallow:flags.append('fallow_production_state_not_verified_by_cover')
 compatible=mapped and r.get('cdl_compatible_fraction',0)>=threshold
 if mapped and not compatible:flags.append('cover_not_supporting_static_crop_label')
 csb_ok=bool(r.get('csb_available')) and not r.get('csb_overlap_invalid',True) and not r.get('csb_geometry_flag',True) and r.get('csb_valid_coverage',0)>=threshold and r.get('csb_compatible_fraction',0)>=threshold
 if not csb_ok:flags.append('csb_missing_incomplete_or_not_supporting_label')
 same_year=r['base_year']==r['year']
 if not same_year:flags.append('fsaid_year_proxy')
 if r['base_year']>r['year']:flags.append('fsaid_uses_future_vintage')
 if r.get('csb_window_uses_future_years'):flags.append('csb_boundary_uses_later_years')
 if r.get('fsaid_label_uses_cdl'):flags.append('fsaid_label_also_derived_from_cdl')
 cover_pass=geometry_ok and raster_ok and compatible and not fallow
 return {'flags':flags,'cdl_cover_screen_pass':cover_pass,'three_source_cover_screen_pass':cover_pass and csb_ok,'same_year_three_source_screen_pass':cover_pass and csb_ok and same_year,'crop_state_ground_truth_available':False,'independent_three_source_validation':False,'rule_version':RULE_VERSION}

def filter_inputs(inputs,audit_rows,*,threshold=.8,allow_temporal_proxy=False):
 """General join by (base_year, year, ALG_ID); no implicit/zero-filled matches.

Returns accepted and rejected original records with reasons. Does not mutate
crop labels, infer parcel losses, or rescale accepted coverage to whole county.
CSB is retained for diagnostics; it must not be a predictor or selection criterion
in a historical prediction backtest because its multi-year window can use future.
"""
 lookup={}
 for a in audit_rows:
  key=(int(a['base_year']),int(a['year']),str(a['ALG_ID']))
  if key in lookup:raise ValueError('Duplicate parcel/source/year audit record')
  lookup[key]=a
 accepted=[];rejected=[]
 for r in inputs:
  a=lookup.get((int(r['base_year']),int(r['year']),str(r['ALG_ID'])))
  if a is None:rejected.append({'input':dict(r),'reasons':['audit_missing']});continue
  q=assess(a,threshold);reasons=list(q['flags'])
  permitted=q['cdl_cover_screen_pass'] and (allow_temporal_proxy or a['base_year']==a['year'])
  if permitted:accepted.append({'input':dict(r),'audit':q})
  else:rejected.append({'input':dict(r),'reasons':reasons})
 return {'accepted':accepted,'rejected':rejected,'exclusions_are_zero_loss':False,'population_rescaling_performed':False,'production_value_or_maturity_validated':False}


def load_frozen_audit(year, *, root=None):
 """Load only a completed, hash-verified offline audit; no network or imputation.

Returns records compatible with filter_inputs. A completed audit is not a claim
that the data has stayed current at its upstream source. Callers must retain the
source manifest and validate economic values separately.
 """
 from pathlib import Path
 import json,hashlib
 root=Path(root) if root is not None else Path(__file__).resolve().parents[1]/'research/crop_statewide_audit_2026_10_03'
 receipt=root/'complete.json'
 if not receipt.exists():raise ValueError('Statewide input audit is not complete; do not silently use the pilot')
 manifest=json.loads(receipt.read_text());entry=manifest.get('map_year_artifacts',{}).get(str(int(year)))
 if entry is None:raise ValueError('No audited annual crop input for requested year')
 path=(root/entry['path']).resolve()
 if root.resolve() not in path.parents:raise ValueError('Invalid audit artifact path')
 with path.open('rb') as f:
  if hashlib.file_digest(f,'sha256').hexdigest()!=entry['sha256']:raise ValueError('Audit artifact changed; revalidation required')
 import pandas as pd
 cols=['ALG_ID','base_year','year','geometry_valid','source_parcel_overlap_flag','geometry_repair_area_delta_m2','geometry_area_m2','cdl_status','cdl_valid_coverage','expected_cdl_codes','mapping_specificity','fsaid_state','cdl_compatible_fraction','csb_available','csb_overlap_invalid','csb_geometry_flag','csb_valid_coverage','csb_compatible_fraction','csb_window_uses_future_years','fsaid_label_uses_cdl']
 return pd.read_parquet(path,columns=cols).to_dict('records')
