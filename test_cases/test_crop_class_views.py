import json
import unittest
from pathlib import Path

from Agents import Crop_Tool_Selections as views

SRC = {'fsaid_dataset': 'FSAID XIII', 'fsaid_base_year': 2024, 'fsaid_artifact_sha256': 'x'}
DATA = Path(__file__).resolve().parent.parent / 'Florida_Agriculture'


def packet(result):
    return {'id': 'evidence_1', 'tool': 'crop_taxonomy', 'args': {'coarse_class': result.get('subclass')},
            'result': dict(result, data_version=SRC), 'error': None, 'invariant_validation': {'valid': True}, 'source': SRC}


class CropClassViewTests(unittest.TestCase):
    def text(self, result):
        found = views.project(packet(result), SRC)
        self.assertEqual([v['metric'] for v in found], ['crop_class'])
        return views.render(found[0], SRC)

    def test_class_of_a_specific_crop_is_stated_first(self):
        self.assertEqual(self.text({'subclass': 'Avocados', 'coarse_class': 'Fruit (Non-citrus)', 'ambiguous_parents': [], 'other_releases': []}),
                         '**Avocados** is in the **Fruit (Non-citrus)** crop class.\nSource: FSAID XIII (base year 2024).')

    def test_releases_with_another_class_are_named_after_the_answer(self):
        other = [{'base_year': 2022, 'version': 'FSAID XI', 'coarse_classes': ['Field Crops']}]
        self.assertEqual(self.text({'subclass': 'Tobacco', 'coarse_class': 'Greenhouse/Nursery', 'ambiguous_parents': [], 'other_releases': other}),
                         '**Tobacco** is in the **Greenhouse/Nursery** crop class. The 2022 release of the inventory lists it under Field Crops.\n'
                         'Source: FSAID XIII (base year 2024).')
        both = other + [{'base_year': 2018, 'version': 'FSAID VII', 'coarse_classes': ['Field Crops']}]
        self.assertIn('The 2018 and 2022 releases of the inventory list it under Field Crops.',
                      self.text({'subclass': 'Tobacco', 'coarse_class': 'Greenhouse/Nursery', 'ambiguous_parents': [], 'other_releases': both}))

    def test_crop_split_between_classes(self):
        self.assertEqual(self.text({'subclass': 'Pasture', 'coarse_class': None, 'ambiguous_parents': ['Grazing Land', 'Hay'], 'other_releases': []}),
                         '**Pasture** parcels are split between the **Grazing Land** and **Hay** crop classes.\nSource: FSAID XIII (base year 2024).')

    def test_incoherent_results_give_no_view(self):
        same = [{'base_year': 2022, 'version': 'FSAID XI', 'coarse_classes': ['Greenhouse/Nursery']}]      # not a different class
        for result in ({'subclass': 'Tobacco', 'coarse_class': 'Greenhouse/Nursery', 'ambiguous_parents': [], 'other_releases': same},
                       {'subclass': 'Tobacco', 'coarse_class': None, 'ambiguous_parents': [], 'other_releases': []},
                       {'subclass': 'Tobacco', 'coarse_class': 'Greenhouse/Nursery', 'ambiguous_parents': []},
                       {'class': 'Citrus', 'n_subclasses': 4, 'subclasses': []}):
            self.assertEqual(views.project(packet(result), SRC), [])

    def test_history_file_covers_every_registered_release(self):
        history = json.loads((DATA / 'crop_class_history.json').read_text())
        registry = json.loads((DATA / 'fsaid_source_registry.json').read_text())
        self.assertEqual([r['base_year'] for r in history['releases']], [s['base_year'] for s in registry['sources']])
        self.assertEqual(history['classes']['Tobacco']['2022'], ['Field Crops'])

    def test_tool_reports_other_releases_for_the_selected_release(self):
        from Agents import Crop_Chat_Agent as host
        result = host.crop_taxonomy('Tobacco')
        if host.active_source().base_year == 2024:
            self.assertEqual(result['coarse_class'], 'Greenhouse/Nursery')
            self.assertEqual([(r['base_year'], r['coarse_classes']) for r in result['other_releases']], [(2022, ['Field Crops'])])
        self.assertEqual(host.crop_taxonomy('Avocados')['other_releases'], [])


if __name__ == '__main__':
    unittest.main()
