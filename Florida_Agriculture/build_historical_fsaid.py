"""Build dated FSAID map artifacts from verified cached public GeoJSON batches."""
import argparse,csv,gzip,hashlib,json
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
P=ROOT/'research/ipwt_daily/fsaid_history_2026_10_02'
def build(year):
    version={2018:7,2022:11}[year]
    directory=P/'fsaid11_batches' if year==2022 else P.parent/'parcel_day_retest_2026_10_02/sources'
    pattern='*.json.gz' if year==2022 else 'parcels_*.json.gz'
    frames=[]; hashes={}
    for path in sorted(directory.glob(pattern)):
        raw=path.read_bytes();hashes[str(path.relative_to(ROOT))]=hashlib.sha256(raw).hexdigest()
        features=json.loads(gzip.decompress(raw))['features']
        frames.append(gpd.GeoDataFrame.from_features(features,crs=4326))
    frame=gpd.GeoDataFrame(pd.concat(frames,ignore_index=True),crs=4326)
    expected=json.loads((P/'fsaid11_ids.json' if year==2022 else directory/'fsaid7_ids.json').read_text())
    oid=expected['objectIdFieldName']
    assert set(frame[oid])==set(expected['objectIds']) and frame[oid].is_unique
    if year==2018:
        attrs=[]
        for path in sorted((P/'fsaid7_attributes').glob('*.gz')):
            raw=path.read_bytes();hashes[str(path.relative_to(ROOT))]=hashlib.sha256(raw).hexdigest()
            attrs.extend(v['attributes'] for v in json.loads(gzip.decompress(raw))['features'])
        attrs=pd.DataFrame(attrs);assert attrs[oid].is_unique
        check=frame.merge(attrs,on=oid,suffixes=('_old','_new'),validate='one_to_one')
        assert len(check)==len(frame)
        for col in ['ALG_ID','Crop','COUNTY','CROP2018']:
            assert (check[col+'_old']==check[col+'_new']).all(),col
        assert np.allclose(check.ACRES2018_old,check.ACRES2018_new)
        frame=frame.merge(attrs[[oid,'PermitID','WMD','Irrig2018','CROPSOURCE']],on=oid,validate='one_to_one')
        frame['IRRIG_SYS']=None # Not supplied in this source, never impute from a newer year.
    assert frame.ALG_ID.is_unique
    area='ACRES'+str(year);group='CROP'+str(year);irrig='Irrig'+str(year)
    frame.Crop=frame.Crop.astype(str).str.strip()
    frame.PermitID=frame.PermitID.map(lambda v:str(v).strip() if pd.notna(v) and str(v).strip() else None)
    mapping={r['Crop']:r['cal_key'] for r in csv.DictReader((HERE/'crop_lifecycle.csv').open())}
    frame['cal_key']=frame.Crop.map(mapping)
    frame.loc[frame.Crop.str.startswith('Fallow_'),'cal_key']='Fallow'
    missing=frame.loc[frame.cal_key.isna(),'Crop'].value_counts().to_dict()
    # Unknown stays unmapped: never assign a guessed species calendar.
    frame['cal_key']=frame.cal_key.fillna('Unknown')
    projected=frame.to_crs(3087)
    lat=projected.geometry.centroid.to_crs(4326).y
    frame['Region']=np.where(lat>=29.1,'N',np.where(lat<=27.3,'S','C'))
    geom=shapely.simplify(projected.geometry.values,20,preserve_topology=True)
    invalid=~shapely.is_valid(geom); repaired_count=int(invalid.sum())
    geom[invalid]=shapely.buffer(geom[invalid],0)
    invalid=~shapely.is_valid(geom)
    if invalid.any(): geom[invalid]=shapely.buffer(shapely.make_valid(geom[invalid]),0)
    frame.geometry=gpd.GeoSeries(geom,crs=3087).to_crs(4326)
    invalid=~frame.geometry.is_valid
    frame.loc[invalid,'geometry']=frame.loc[invalid,'geometry'].buffer(0)
    print('geometry audit',len(frame),int(frame.geometry.isna().sum()),int(frame.geometry.is_empty.sum()),int((~frame.geometry.is_valid).sum()),flush=True)
    assert frame.geometry.notna().all() and not frame.geometry.is_empty.any() and frame.geometry.is_valid.all()
    cols=['ALG_ID','PermitID','COUNTY','WMD','Crop',area,group,irrig,'CROPSOURCE','IRRIG_SYS','Region','cal_key','geometry']
    output=HERE/f'alg_4326_fsaid{version}.fgb';tmp=HERE/f'alg_4326_fsaid{version}.partial.fgb'
    pyogrio.write_dataframe(frame[cols],tmp,driver='FlatGeobuf')
    assert pyogrio.read_info(tmp)['features']==len(frame)
    tmp.replace(output)
    receipt={'version':version,'base_year':year,'features':len(frame),'area_sum':float(frame[area].sum()),'unmapped_crops':missing,'repaired_display_geometries':repaired_count,'source_hashes':hashes,'artifact_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'geometry_simplification_m':20,'source_coordinate_precision_degrees':0.000001,'missing_fields':['IRRIG_SYS'] if year==2018 else []}
    (P/f'build_fsaid{version}.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print({k:v for k,v in receipt.items() if k!='source_hashes'},flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--year',required=True,type=int,choices=[2018,2022]);build(p.parse_args().year)
