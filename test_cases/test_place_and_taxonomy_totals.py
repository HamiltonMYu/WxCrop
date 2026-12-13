"""A Census place without a named crop and the full class list of the taxonomy become selectable verified views (2026-12-12).
Before, both tool results were returned to the model but could not be selected, so the question ended partial or unresolved."""
import copy
import unittest

from Agents import Crop_Tool_Selections as views

SRC = {'fsaid_dataset': 'FSAID VII', 'fsaid_base_year': 2018, 'source_id': 'fsaid7', 'version': 'FSAID VII', 'base_year': 2018, 'artifact': 'alg_4326_fsaid7.fgb'}


def packet(tool, args, result):
    return {'id': 'p1', 'tool': tool, 'args': args, 'result': dict(result, data_version=SRC), 'error': None, 'invariant_validation': {'valid': True}, 'source': SRC}


PLACE = {'scope': '2025 Census place bbox: Orlando', 'place': 'Orlando', 'bbox': [-81.507538, 28.348056, -81.124149, 28.61442], 'matched_parcels': 374,
         'all_agland_acres': 19065.4, 'cropland_acres_excluding_fallow': 18237.3, 'idle_fallow_acres': 828.0, 'crop_filter': None, 'crop_acres': None}
TAXONOMY = {'n_classes': 3, 'classes': [
    {'class': 'Grazing Land', 'n_subclasses': 2, 'acres': 10.0, 'subclasses': ['ImprovedPastures', 'Rangeland']},
    {'class': 'Sugarcane', 'n_subclasses': 1, 'acres': 5.0, 'subclasses': ['Sugarcane']},
    {'class': 'Citrus', 'n_subclasses': 2, 'acres': 4.0, 'subclasses': ['Citrus', 'Lemons']}]}


class PlaceTotals(unittest.TestCase):
    def test_total_is_selectable_and_gives_both_bases(self):
        found = views.project(packet('place_stats', {'place': 'Orlando'}, PLACE), SRC)
        self.assertEqual([v['metric'] for v in found], ['place_cropland_acres'])
        text = views.render(found[0], SRC)
        self.assertIn('**18,237.3 mapped acres** of cropland excluding fallow', text)
        self.assertIn('**19,065.4 mapped acres** of all agricultural land including 828 fallow acres', text)
        self.assertIn('374 polygons', text)
        self.assertIn('Source: FSAID VII (base year 2018)', text)

    def test_a_named_crop_keeps_its_own_views(self):
        crop = dict(PLACE, crop_filter={'level': 'class', 'canonical': 'Citrus'}, crop_acres=220.8, crop_parcels=15)
        self.assertEqual({v['metric'] for v in views.project(packet('place_stats', {'place': 'Orlando', 'crop': 'Citrus'}, crop), SRC)},
                         {'place_crop_acres', 'place_crop_parcels'})

    def test_incoherent_totals_give_no_view(self):
        for key, value in (('cropland_acres_excluding_fallow', 20000.0), ('idle_fallow_acres', 100.0), ('all_agland_acres', None),
                           ('matched_parcels', 3.5), ('cropland_acres_excluding_fallow', float('nan')), ('cropland_acres_excluding_fallow', -1.0)):
            bad = copy.deepcopy(PLACE); bad[key] = value
            self.assertEqual(views.project(packet('place_stats', {'place': 'Orlando'}, bad), SRC), [], (key, value))
        self.assertEqual(views.project(packet('place_stats', {'place': 'Orlando'}, {'error': 'Florida Census place not found'}), SRC), [])

    def test_source_mismatch_rejected(self):
        bad = packet('place_stats', {'place': 'Orlando'}, PLACE); bad['result']['data_version'] = {**SRC, 'fsaid_base_year': 2024, 'base_year': 2024, 'source_id': 'fsaid13'}
        self.assertEqual(views.project(bad, SRC), [])


class ClassList(unittest.TestCase):
    def test_full_list_is_selectable_and_complete(self):
        found = views.project(packet('crop_taxonomy', {}, TAXONOMY), SRC)
        self.assertEqual([v['metric'] for v in found], ['crop_class_list'])
        self.assertEqual(found[0]['value'], ['Grazing Land', 'Sugarcane', 'Citrus'])
        text = views.render(found[0], SRC)
        self.assertEqual(text.splitlines()[2:5], ['**Grazing Land**: ImprovedPastures, Rangeland', '**Sugarcane**: Sugarcane', '**Citrus**: Citrus, Lemons'])
        self.assertTrue(text.endswith('Source: FSAID VII (base year 2018).'))

    def test_single_class_and_single_crop_calls_are_not_changed(self):
        one = {'class': 'Citrus', 'n_subclasses': 2, 'total_acres': 4.0, 'subclasses': [{'crop': 'Citrus', 'acres': 3.0}, {'crop': 'Lemons', 'acres': 1.0}]}
        self.assertEqual(views.project(packet('crop_taxonomy', {'coarse_class': 'Citrus'}, one), SRC), [])
        crop = {'subclass': 'Tobacco', 'coarse_class': 'Greenhouse/Nursery', 'ambiguous_parents': [], 'other_releases': []}
        self.assertEqual([v['metric'] for v in views.project(packet('crop_taxonomy', {'coarse_class': 'Tobacco'}, crop), SRC)], ['crop_class'])

    def test_incoherent_lists_give_no_view(self):
        def changed(edit):
            bad = copy.deepcopy(TAXONOMY); edit(bad); return packet('crop_taxonomy', {}, bad)
        for edit in (lambda t: t.update(n_classes=4), lambda t: t['classes'][0].update(n_subclasses=3), lambda t: t['classes'][0].update(subclasses=[]),
                     lambda t: t['classes'][1].update(**{'class': 'Citrus'}), lambda t: t['classes'][2].update(subclasses=['Citrus', 'Citrus'], n_subclasses=2),
                     lambda t: t.update(classes=[])):
            self.assertEqual(views.project(changed(edit), SRC), [])


if __name__ == '__main__':
    unittest.main()
