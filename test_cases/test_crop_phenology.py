"""Calendar evidence cannot establish a numeric zero (or full crop value)."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from Agents.Crop_State_Agent import enrich_parcel_crop_state, perennial_phenology

ROOT = Path(__file__).resolve().parents[1]


class PhenologyTests(unittest.TestCase):
    def test_no_perennial_calendar_zero_or_one(self):
        cal = json.loads((ROOT / 'Florida_Agriculture/crop_calendar.json').read_text())
        for key, cfg in cal['calendars'].items():
            if cfg['type'] != 'perennial':
                continue
            for month in range(1, 13):
                state = enrich_parcel_crop_state({'cal_key': key}, event={'date': f'2024-{month:02}-15'})
                self.assertNotIn('seasonal_progress', state)
                self.assertEqual(state['calendar_value_fraction_status'], 'not_inferable_from_phenology')

    def test_explicit_field_observation_wins_even_zero(self):
        for value in (0, .4, 1):
            state = enrich_parcel_crop_state({'cal_key': 'Citrus', 'seasonal_progress': value,
                    'growth_stage': 'Observed fruit', 'fruit_maturity': 'Observed'},
                    event={'date': '2024-08-12'})
            self.assertEqual(state['seasonal_progress'], value)
            self.assertEqual(state['growth_stage'], 'Observed fruit')
            self.assertEqual(state['fruit_maturity'], 'Observed')

    def test_species_and_cross_year_windows(self):
        self.assertIn('Fruit development', perennial_phenology('Citrus', None, 8)['label'])
        self.assertIn('Main harvest', perennial_phenology('OtherFruitTree', 'Carambola', 1)['label'])
        self.assertIn('maturity', perennial_phenology('OtherFruitTree', 'Avocados', 12)['label'])
        self.assertIn('post-harvest', perennial_phenology('OtherFruitTree', 'Peaches', 8)['label'])
        self.assertIn('unknown', perennial_phenology('OtherFruitTree', 'OtherGroves', 8)['label'])
        self.assertTrue(perennial_phenology('OtherFruitTree', 'mangos', 6)['sources'])

    @unittest.skipUnless(shutil.which('node'), 'Node.js is needed to run the browser code')
    def test_browser_backend_parity_and_null_handling(self):
        registry = json.loads((ROOT / 'Florida_Agriculture/crop_calendar.json').read_text())
        crop_groups = [(key if key in ('Citrus', 'Blueberries') else 'OtherFruitTree', alias)
                       for key, entry in registry['phenology']['entries'].items()
                       for alias in entry['aliases']]
        crop_groups += [('OtherFruitTree', 'OtherGroves'), ('OtherFruitTree', 'TropicalFruit'),
                        ('OtherFruitTree', 'Berries')]
        cases = [(group, crop, month) for group, crop in crop_groups
                 for month in range(1, 13)]
        # Run actual frontend helpers, not a separately reimplemented JS formula.
        script = r'''
const fs = require('fs');
const _cal = JSON.parse(fs.readFileSync('Florida_Agriculture/crop_calendar.json'));
const src = fs.readFileSync('web/crop.js', 'utf8');
const helpers = src.slice(src.indexOf('  function regionSpec('), src.indexOf('  // ── Popup'));
const _va = {Citrus: {profile: '1', fix_floor: .67, fix_ceiling: .88}};
eval(helpers);
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const [key, crop, m] of cases) {
  const date = new Date(2024, m - 1, 15);
  const sp = seasonalProgress(key, 'C', date);
  const citrusCycle = key === 'Citrus' && sp !== null && typeof sp === 'object' && sp.cycle === true;   // citrus carries a fruit cycle: an interval, not a number
  if (sp !== null && sp !== 1 && !citrusCycle) throw Error('numeric perennial value');
}
const v = vulnerability('Citrus', 'perennial', 'C', new Date(2024,7,1), 'Citrus', .7);
if (v.na || v.uncertainty !== 'cycle' || !(v.lo >= .7 && v.lo < v.hi && v.hi <= 1))
  throw Error('the citrus fruit fraction must be an interval between the standing value and 100%');
const harvest = growthStage('Citrus', 'C', new Date(2024,9,9), 'Citrus');
const offseason = growthStage('Citrus', 'C', new Date(2024,6,9), 'Citrus');
const mixed = growthStage('OtherFruitTree', 'C', new Date(2024,9,9), 'OtherGroves');
const palette = Function(src.slice(src.indexOf('  const STAGE_CLR'), src.indexOf('  const REGION_NAME')) + 'return STAGE_CLR;')();
if (harvest.cls !== 'harvest' || harvest.label !== 'Harvest / production')
  throw Error('known citrus harvest must use the red harvest badge');
if (offseason.cls !== 'veg' || offseason.label !== 'Growing')
  throw Error('citrus fruit development outside the harvest months must show the growing badge');
if (palette[harvest.cls] !== '#dc2626')
  throw Error('harvest badge color changed');
if (mixed.cls === 'harvest' || mixed.cls === 'afterharvest')
  throw Error('unknown mixed-species season must not be classified as harvest or off-season');
process.stdout.write(JSON.stringify(cases.map(([k,c,m]) => perennialPhenology(k,c,new Date(2024,m-1,15)))));
'''
        output = subprocess.check_output(['node', '-e', script], input=json.dumps(cases).encode(), cwd=ROOT)
        results = json.loads(output)
        for (key, crop, month), result in zip(cases, results):
            expected = perennial_phenology(key, crop, month)
            self.assertEqual(result['label'], expected['label'])
            self.assertEqual(result['sources'], expected['sources'])

    def test_conditional_evidence_does_not_claim_universal_calendar(self):
        for crop, month, qualifier in [('Grapes', 8, 'If muscadine'),
                                        ('Dragonfruit', 10, 'If H. undatus'),
                                        ('Macadamia', 9, 'archival')]:
            self.assertIn(qualifier, perennial_phenology('OtherFruitTree', crop, month)['label'])
        for crop in ('OtherGroves', 'TropicalFruit', 'Berries'):
            result = perennial_phenology('OtherFruitTree', crop, 8)
            self.assertIn('unknown', result['label'])
            self.assertEqual(result['sources'], [])

    def test_source_registry_has_no_invented_value_fractions(self):
        data = json.loads((ROOT / 'Florida_Agriculture/crop_calendar.json').read_text())
        aliases = set()
        for key, entry in data['phenology']['entries'].items():
            self.assertIsNone(entry['value_fraction'], key)
            self.assertTrue(entry['source_urls'], key)
            self.assertTrue(entry['scope'], key)
            for alias in entry['aliases']:
                self.assertNotIn(alias.casefold(), aliases)
                aliases.add(alias.casefold())
            for phase in entry['phases']:
                self.assertTrue(set(phase['months']) <= set(range(1, 13)), key)
                self.assertTrue(phase['label'], key)

if __name__ == '__main__':
    unittest.main()
