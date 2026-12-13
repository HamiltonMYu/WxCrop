"""Point lookup, source binding, and missingness in the published comparison."""
import hashlib,json,tempfile,unittest
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from Agents import Crop_Source_Query as q


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SourceQueryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.registry=self.root/'registry.json';self.registry.write_text('{}')
        self.map=self.root/'map.fgb';self.map.write_bytes(b'test map artifact')
        self.path=self.root/'year.parquet'
        row={'ALG_ID':'a','COUNTY':'Example','Crop':'Corn','year':2020,'base_year':2018,
             'cdl_status':'ok','cdl_valid_coverage':.8,'cdl_composition':'{"1":0.8,"0":0.2}',
             'cdl_compatible_fraction':.8,'csb_available':True,'csb_window':'2018-2025',
             'csb_valid_coverage':.5,'csb_composition':'{"1":0.5}','csb_compatible_fraction':.5,
             'csb_overlap_invalid':False,'csb_geometry_flag':False,'fsaid_temporal_proxy':True,
             'fsaid_label_uses_cdl':False,'fsaid_cdl_status':'different_years',
             'mapping_specificity':'named_class','flags':'["fsaid_year_proxy"]',
             'cdl_cover_screen_pass':True,'three_source_cover_screen_pass':False}
        pq.write_table(pa.Table.from_pylist([row,dict(row,ALG_ID='z')]),self.path,row_group_size=1)
        self.manifest={'status':'published_offline_comparison','partitions':{'2018:2020':{
            'path':'year.parquet','sha256':sha(self.path),'source_audit_sha256':'original'}},
            'registry_sha256':sha(self.registry),'map_sources':{'2018':{'artifact':'map.fgb','sha256':sha(self.map)}},
            'class_names':{'1':'Corn','0':'Unknown'},'monitor_revisions_at_publication':{}}
        self.save()
    def save(self):
        (self.root/'manifest.json').write_text(json.dumps(self.manifest))
    def query(self,pid='a',year=2020,base=2018):
        return q.get_comparison(pid,f'{year}-06-12',base,root=self.root,registry_path=self.registry)
    def tearDown(self):
        with q._LOCK:
            for reader,_ in q._FILES.values():reader.close()
            q._FILES.clear();q._VERIFIED.clear()
        self.tmp.cleanup()
    def test_exact_indexed_record_and_fraction_denominator(self):
        for pid in ['a','z']:
            r=self.query(pid);self.assertTrue(r['available']);self.assertEqual(r['parcel_id'],pid)
            self.assertEqual(r['cdl']['composition'][0]['fraction'],.8)
            self.assertEqual(r['csb']['composition'][0]['fraction'],.5)
            self.assertFalse(r['independent_validation']);self.assertFalse(r['production_value_validated'])
            self.assertTrue(r['fsaid']['temporal_proxy'])
    def test_missing_id_year_and_version_never_reuse(self):
        for args in [('b',2020,2018),('a',2019,2018),('a',2020,2022)]:
            r=self.query(*args);self.assertFalse(r['available']);self.assertFalse(r['missing_is_zero'])
    def test_modified_map_and_registry_refuse_old_comparison(self):
        self.query();self.map.write_bytes(b'new map')
        with self.assertRaisesRegex(ValueError,'changed'):self.query()
        self.map.write_bytes(b'test map artifact');self.registry.write_text('{"new":true}')
        with self.assertRaisesRegex(ValueError,'changed'):self.query()
    def test_modified_partition_and_path_escape_rejected(self):
        self.query();self.path.write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError,'changed'):self.query()
        self.manifest['partitions']['2018:2020']['path']='../escape.parquet';self.save()
        with self.assertRaisesRegex(ValueError,'Invalid comparison'):self.query()
    def test_source_monitor_change_is_not_silently_current(self):
        p=self.root/'state.json';p.write_text(json.dumps({'sources':{'cdl':{'revision':'new'}}}))
        fresh=q._freshness({'monitor_revisions_at_publication':{'cdl':'old'}},p)
        self.assertEqual(fresh['changed_since_publication'],['cdl'])
        self.assertFalse(fresh['current_upstream_identity_verified'])
    def test_incomplete_publication_and_bad_date(self):
        (self.root/'manifest.json').unlink();self.assertEqual(self.query()['status'],'not_published')
        with self.assertRaises(ValueError):q.get_comparison('a','2024-02-30',root=self.root)


if __name__=='__main__':unittest.main()
