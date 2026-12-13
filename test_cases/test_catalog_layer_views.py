"""Weather-catalog answers: one card per layer is selectable and rendered by the host; the whole catalogue is a table of its layers (2026-12-09)."""
import unittest

from Agents import Crop_Weather_Tools as weather
from Agents import Crop_Answer_Selections as selections


def packet(args):
    result = weather.execute('get_weather_catalog', args)
    return {'id': 'p1', 'tool': 'get_weather_catalog', 'args': args, 'result': result, 'error': None, 'source': {}}


class CatalogLayerViews(unittest.TestCase):
    def test_single_layer_request_renders_a_card_with_bold_start(self):
        text = weather.render(packet({'layer': 'tmin'})['result']['observation'])
        self.assertIn('Data begins **1981-01-01**', text); self.assertNotIn('```json', text)

    def test_unknown_layer_is_an_error(self):
        self.assertIn('error', weather.execute('get_weather_catalog', {'layer': 'flood'}))

    def test_full_catalog_exposes_one_card_per_layer(self):
        p = packet({}); obs = p['result']['observation']; layers = weather.catalog_layers(obs)
        self.assertEqual(set(layers), set(weather.LAYERS))
        self.assertIn('Data begins **2004-01-01**', weather.render_catalog_layer(layers['findex']))
        whole = weather.render(obs)                         # the whole catalogue is a table of its layers, not a dump
        self.assertNotIn('```json', whole); self.assertIn('| Layer | Key | Data begin |', whole); self.assertIn('Forecast window: ', whole)
        for key in weather.LAYERS: self.assertIn(f'| `{key}` |', whole)

    def test_the_opening_states_the_catalogue_fact_that_is_asked(self):
        p = packet({}); obs = p['result']['observation']; tmin = weather.catalog_layers(obs)['tmin']
        self.assertEqual(weather.headline(obs, asked='forecast_range'),
                         ['The map layers show forecasts for **today through UTC today + 7 days (today and next seven UTC calendar days)**.'])
        self.assertEqual(weather.headline(obs, asked='value'), [])
        self.assertEqual(weather.catalog_headline(tmin, 'grid_resolution'), [f"{tmin['label']}: native resolution **4 km, daily**."])
        self.assertEqual(weather.catalog_headline(tmin, 'first_date'), [f"{tmin['label']}: data begins **1981-01-01**."])
        self.assertEqual(weather.catalog_headline(tmin, 'value'), [])

    def test_catalog_selection_ids_and_tampering(self):
        class Host:
            def _action_matches(self, *a): return False
        p = packet({}); obs = p['result']['observation']
        available = selections.catalog(Host(), [p], {})
        ident = f"observation_{obs['id']}_layer_precip"
        self.assertIn(ident, available)
        inv = {x['selection_id']: x for x in selections.inventory(available)}
        self.assertEqual(inv[ident]['layer'], 'precip')
        spec, reply, _ = selections.materialize(Host(), {'selection_ids': [ident], 'narrative': '', 'unavailable': []}, [p], {})
        self.assertIn('Data begins **1979-01-07**', reply)
        available[ident]['catalog_layer'] = dict(available[ident]['catalog_layer'], availability=[{'start': '1900-01-01'}])
        with self.assertRaises(ValueError):
            selections.materialize.__wrapped__ if False else None
            # a tampered card must not render: re-run materialize through a catalog that carries the altered entry
            selections_catalog = selections.catalog; selections.catalog = lambda *a, **k: available
            try: selections.materialize(Host(), {'selection_ids': [ident], 'narrative': '', 'unavailable': []}, [p], {})
            finally: selections.catalog = selections_catalog


if __name__ == '__main__':
    unittest.main()
