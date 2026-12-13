"""The crop-input gate must preserve missingness, lineage and temporal policy."""
import unittest,tempfile,json,copy
from pathlib import Path
from Agents.Crop_Input_Quality import assess,filter_inputs,load_frozen_audit
class CropInputQualityTests(unittest.TestCase):
 def setUp(self):
  self.row={'ALG_ID':'toy','base_year':2020,'year':2020,'geometry_valid':True,'geometry_area_m2':100.,'geometry_repair_area_delta_m2':0.,'cdl_status':'ok','cdl_valid_coverage':1.,'expected_cdl_codes':[1],'mapping_specificity':'named_class','fsaid_state':'unspecified','cdl_compatible_fraction':.9,'csb_available':True,'csb_overlap_invalid':False,'csb_geometry_flag':False,'csb_valid_coverage':.95,'csb_compatible_fraction':.85}
 def test_missing_is_rejected_not_zero_filled(self):
  original={'ALG_ID':'missing','base_year':2020,'year':2020,'value':123}
  before=copy.deepcopy(original);r=filter_inputs([original],[])
  self.assertEqual(original,before);self.assertFalse(r['accepted']);self.assertEqual(r['rejected'][0]['input']['value'],123);self.assertFalse(r['exclusions_are_zero_loss'])
 def test_geometry_overlap_and_area_change_rejected(self):
  for update in [{'source_parcel_overlap_flag':True},{'geometry_valid':False},{'geometry_repair_area_delta_m2':2.}]:self.assertFalse(assess(self.row|update)['cdl_cover_screen_pass'])
 def test_coverage_and_fallow_are_not_economic_truth(self):
  for update in [{'cdl_valid_coverage':.4},{'expected_cdl_codes':[]},{'cdl_status':'failed'},{'fsaid_state':'fallow'}]:self.assertFalse(assess(self.row|update)['cdl_cover_screen_pass'])
  good=assess(self.row);self.assertTrue(good['same_year_three_source_screen_pass']);self.assertFalse(good['independent_three_source_validation']);self.assertFalse(good['crop_state_ground_truth_available'])
 def test_temporal_proxy_requires_explicit_option(self):
  row=self.row|{'year':2022};r={'ALG_ID':'toy','base_year':2020,'year':2022}
  self.assertFalse(filter_inputs([r],[row])['accepted']);self.assertEqual(len(filter_inputs([r],[row],allow_temporal_proxy=True)['accepted']),1);self.assertFalse(assess(row)['same_year_three_source_screen_pass'])
 def test_csb_does_not_drive_training_selection(self):
  r={'ALG_ID':'toy','base_year':2020,'year':2020};row=self.row|{'csb_available':False,'csb_window_uses_future_years':True}
  self.assertTrue(filter_inputs([r],[row])['accepted']);self.assertFalse(assess(row)['three_source_cover_screen_pass'])
 def test_crosswalk_respects_fallow_and_annual_sequences(self):
  try:
   from research.crop_statewide_audit_2026_10_03.crosswalk import mapping
  except ImportError:
   self.skipTest('research/crop_statewide_audit tree is not part of WxCrop')
  self.assertEqual(mapping('Fallow_Citrus')['codes'],[61])
  cotton=mapping('Cotton')['codes'];self.assertIn(2,cotton);self.assertIn(239,cotton)
  self.assertEqual(mapping('Unspecified Crop For Audit')['codes'],[])
  self.assertEqual(mapping('PeanutsSpring')['codes'],[10])
 def test_duplicate_key_rejected(self):
  with self.assertRaises(ValueError):filter_inputs([],[self.row,self.row])
 def test_incomplete_or_tampered_artifact_rejected(self):
  with tempfile.TemporaryDirectory() as name:
   root=Path(name)
   with self.assertRaisesRegex(ValueError,'not complete'):load_frozen_audit(2020,root=root)
   (root/'complete.json').write_text(json.dumps({'map_year_artifacts':{}}))
   with self.assertRaisesRegex(ValueError,'No audited'):load_frozen_audit(2020,root=root)
   (root/'data.parquet').write_bytes(b'changed')
   (root/'complete.json').write_text(json.dumps({'map_year_artifacts':{'2020':{'path':'data.parquet','sha256':'wrong'}}}))
   with self.assertRaisesRegex(ValueError,'changed'):load_frozen_audit(2020,root=root)
if __name__=='__main__':unittest.main()
