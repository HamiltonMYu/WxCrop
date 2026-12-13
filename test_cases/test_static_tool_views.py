"""Crop calendar, USDA NASS citrus inventory and Census-place crop figures become selectable verified views (2026-10-17); get_crop_stage follows the specific crop's own calendar like the map does."""
import copy
import unittest

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Tool_Selections as views

SRC = {'fsaid_dataset': 'FSAID XII', 'fsaid_base_year': 2023, 'source_id': 'fsaid12', 'version': 'FSAID XII', 'base_year': 2023, 'artifact': 'alg_4326.fgb'}


def packet(tool, args, result):
    return {'id': 'p1', 'tool': tool, 'args': args, 'result': result, 'error': None, 'source': SRC}


NASS = {'source': 'USDA NASS test', 'url': 'https://example.org/x.pdf', 'county': 'Polk',
        'total_ac_by_year': {'2022': 62005, '2023': 60131, '2024': 58516, '2025': 48473},
        'decline_2023_to_2025_ac': 11658, 'decline_2023_to_2025_pct': 19.4}
CAL = {'Strawberries': {'type': 'annual', 'label': 'Strawberries', 'source': 'UF/IFAS', 'harvest_months': [12, 1, 2],
                        'by_region': {'S': {'plantings': [{'start': '10-01', 'maturity_days': 60}]}}}}
PLACE = {'scope': 'Census place bbox: Jasper', 'place': 'Jasper', 'bbox': [-83.0, 30.4, -82.9, 30.5], 'crop_filter': {'level': 'class', 'canonical': 'Grazing Land'},
         'crop_acres': 1127.5, 'crop_parcels': 57, 'data_version': SRC}


def metrics(p): return {v['metric']: v for v in views.project(p, SRC)}


class StaticViews(unittest.TestCase):
    def test_nass_views_and_render(self):
        m = metrics(packet('usda_citrus', {'county': 'Polk'}, NASS))
        self.assertEqual(m['nass_county_acres_2025']['value'], 48473)
        self.assertEqual(m['nass_county_decline_2023_2025']['value'], 19.4)
        self.assertIn('**48,473 acres**', views.render(m['nass_county_acres_2025'], SRC))
        self.assertIn('19.4%', views.render(m['nass_county_decline_2023_2025'], SRC))

    def test_nass_inconsistent_decline_is_not_selectable(self):
        bad = copy.deepcopy(NASS); bad['decline_2023_to_2025_pct'] = 25.0
        self.assertNotIn('nass_county_decline_2023_2025', metrics(packet('usda_citrus', {'county': 'Polk'}, bad)))
        bad = copy.deepcopy(NASS); bad['total_ac_by_year']['2025'] = -3
        self.assertNotIn('nass_county_acres_2025', metrics(packet('usda_citrus', {'county': 'Polk'}, bad)))

    def test_nass_unknown_county_has_no_views(self):
        self.assertEqual(views.project(packet('usda_citrus', {'county': 'X'}, {'source': 'a', 'url': 'b', 'county': 'X', 'note': 'not in USDA'}), SRC), [])

    def test_calendar_views(self):
        m = metrics(packet('get_calendar', {'crop': 'Strawberries'}, CAL))
        self.assertEqual(m['calendar_harvest_months']['value'], [1, 2, 12])
        self.assertIn('**January, February, December**', views.render(m['calendar_harvest_months'], SRC))
        self.assertIn('starts **October 1**, **60 days**', views.render(m['calendar_planting_S_1'], SRC))
        self.assertIn('**annual**', views.render(m['calendar_type'], SRC))

    def test_calendar_full_dump_and_bad_months_not_selectable(self):
        two = {**CAL, 'Other': copy.deepcopy(CAL['Strawberries'])}
        self.assertEqual(views.project(packet('get_calendar', {}, two), SRC), [])
        bad = copy.deepcopy(CAL); bad['Strawberries']['harvest_months'] = [13]
        self.assertNotIn('calendar_harvest_months', metrics(packet('get_calendar', {'crop': 'Strawberries'}, bad)))

    def test_place_views(self):
        m = metrics(packet('place_stats', {'place': 'Jasper', 'crop': 'Grazing Land'}, PLACE))
        self.assertEqual(m['place_crop_parcels']['value'], 57)
        self.assertIn('1,127.5 mapped acres', views.render(m['place_crop_acres'], SRC))
        self.assertEqual(views.project(packet('place_stats', {'place': 'Jasper'}, PLACE), SRC), [])
        bad = copy.deepcopy(PLACE); bad['crop_parcels'] = 0
        self.assertEqual(views.project(packet('place_stats', {'place': 'Jasper', 'crop': 'Grazing Land'}, bad), SRC), [])

    def test_place_source_mismatch_rejected(self):
        bad = copy.deepcopy(PLACE); bad['data_version'] = {**SRC, 'fsaid_base_year': 2018, 'base_year': 2018}
        self.assertEqual(views.project(packet('place_stats', {'place': 'Jasper', 'crop': 'Grazing Land'}, bad), SRC), [])


RANK = {'schema_version': 'crop-ranking/v1', 'scope': 'Flagler County', 'granularity': 'coarse_class', 'fallow_included': True, 'fsaid': SRC,
        'rankings': [{'id': 'ranking_1', 'metric': 'acres', 'metric_definition': {'unit': 'acres', 'aggregation': 'sum', 'description': 'Summed FSAID polygon acreage.'}, 'direction': 'desc',
                      'filters': [], 'requested_n': 3, 'include_ties': False, 'rows': [{'rank': 1, 'crop': 'Grazing Land', 'acres': 23289.3}, {'rank': 2, 'crop': 'Potatoes', 'acres': 4295.1}, {'rank': 3, 'crop': 'Sod', 'acres': 2631.1}]}]}


class RankingViews(unittest.TestCase):
    def test_consistent_ranking_is_selectable_and_rendered(self):
        m = metrics(packet('rank_crops', {'county': 'Flagler'}, RANK))
        self.assertEqual([r['crop'] for r in m['ranking_ranking_1']['rows']], ['Grazing Land', 'Potatoes', 'Sod'])
        text = views.render(m['ranking_ranking_1'], SRC)
        self.assertIn('| 1 | Grazing Land | 23,289.3 |', text); self.assertIn('Fallow included', text); self.assertIn('FSAID XII', text)

    def test_inconsistent_rankings_are_not_selectable(self):
        for mutate in (lambda r: r['rows'].__setitem__(0, {**r['rows'][0], 'rank': 2}),
                       lambda r: r['rows'].__setitem__(1, {**r['rows'][1], 'acres': 99999.0}),
                       lambda r: r['rows'].append({'rank': 4, 'crop': 'Hay', 'acres': 1.0}),
                       lambda r: r.__setitem__('direction', 'sideways')):
            bad = copy.deepcopy(RANK); mutate(bad['rankings'][0])
            self.assertNotIn('ranking_ranking_1', metrics(packet('rank_crops', {'county': 'Flagler'}, bad)), mutate)
        other = copy.deepcopy(RANK); other['fsaid'] = {**SRC, 'fsaid_base_year': 2018, 'base_year': 2018}
        self.assertEqual(views.project(packet('rank_crops', {}, other), SRC), [])

    def test_ties_keep_competition_ranks(self):
        tied = copy.deepcopy(RANK); r = tied['rankings'][0]; r['include_ties'] = True
        r['rows'] = [{'rank': 1, 'crop': 'A', 'acres': 5.0}, {'rank': 1, 'crop': 'B', 'acres': 5.0}, {'rank': 3, 'crop': 'C', 'acres': 2.0}, {'rank': 3, 'crop': 'D', 'acres': 2.0}]
        self.assertIn('ranking_ranking_1', metrics(packet('rank_crops', {}, tied)))


class StageUsesSpecificCrop(unittest.TestCase):
    def setUp(self):
        sel = crop.select_for_question([{'role': 'user', 'content': 'x'}], {}); self.tok = crop.activate_source(sel)

    def tearDown(self): crop.reset_source(self.tok)

    def test_specific_crop_calendar_wins_over_class_default(self):
        self.assertEqual(crop.get_crop_stage('Field Crops', 'Cotton', '2021-07-25', 'C')['calendar_key'], 'Cotton')
        self.assertEqual(crop.get_crop_stage('Vegetables (Fresh Market)', 'Peppers', '2020-07-25', 'N')['calendar_key'], 'Peppers')

    def test_calendar_display_label_resolves(self):
        self.assertEqual(crop.get_crop_stage('Vegetables (Fresh Market)', 'Peppers / eggplant', '2020-07-25', 'N')['calendar_key'], 'Peppers')
        self.assertEqual(list(crop.get_calendar('Cabbage / cool-season leafy')), ['Cabbage'])

    def test_class_default_without_specific_crop(self):
        self.assertEqual(crop.get_crop_stage('Field Crops', '', '2021-07-25', 'C')['calendar_key'], 'FieldCorn')
        self.assertEqual(crop.get_crop_stage('Grazing Land', '', '2021-07-25', 'C')['calendar_key'], 'Forage')


if __name__ == '__main__':
    unittest.main()
