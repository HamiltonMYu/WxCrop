"""Shared-mechanism regressions (2026-10-14): zero is a legitimate integer tool argument; non-finite numbers never reach strict JSON; answers state which days a hazard value covers.
Cases are chosen across hazards, counties, dates and windows; none is tied to one entity."""
import json
import unittest

from Agents import Crop_Chat_Agent as chat
from Agents import Crop_Tool_Selections as views
from Agents import Crop_Trace
from Agents.Geospatial_Loss_Reporting_Agent import apply_dollar_policy, assess_drought_risk, assess_freeze_risk, assess_storm_risk

SRC = {'fsaid_dataset': 'FSAID VII', 'fsaid_base_year': 2018, 'fsaid_source_selection': {'source_id': 'fsaid7', 'version': 'FSAID VII', 'base_year': 2018}}


def packet(result, args):
    return {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': args, 'result': result, 'error': None, 'invariant_validation': {'valid': True}, 'source': SRC}


class IntegerArguments(unittest.TestCase):
    def test_zero_is_a_value_and_missing_takes_the_default(self):
        f = chat._int_arg
        self.assertEqual(f({'window_days': 0}, 'window_days', 3, 0, 30), 0)
        self.assertEqual(f({'window_days': '0'}, 'window_days', 3, 0, 30), 0)
        self.assertEqual(f({}, 'window_days', 3, 0, 30), 3)
        self.assertEqual(f({'window_days': None}, 'window_days', 2, 0, 3), 2)
        self.assertEqual(f({'window_days': True}, 'window_days', 2, 0, 3), 2)
        self.assertEqual(f({'window_days': 'x'}, 'window_days', 2, 0, 3), 2)
        self.assertEqual(f({'n': 99}, 'n', 5, 0, 10), 10); self.assertEqual(f({'n': -4}, 'n', 5, 0, 10), 0)

    def test_assessment_window_zero_is_the_single_date_for_each_hazard(self):
        for county, date, fn in (('Manatee', '2022-09-28', assess_storm_risk), ('Hillsborough', '2026-02-01', assess_freeze_risk)):
            wide, one = fn(county, date, 3 if fn is assess_storm_risk else 2), fn(county, date, 0)
            self.assertEqual(one['hazard']['window_days'], 0)
            key = 'H_window_max' if fn is assess_storm_risk else 'F_window_max'; day = 'H_day' if fn is assess_storm_risk else 'F_day'
            self.assertAlmostEqual(one['hazard'][key], one['hazard'][day], places=2)
            self.assertGreaterEqual(wide['hazard'][key], one['hazard'][key])


class NonFinite(unittest.TestCase):
    def test_finite_result_nulls_nan_and_infinity_only(self):
        raw = '{"a":NaN,"b":[1,Infinity,{"c":-Infinity}],"d":"NaN stays text","e":2.5}'
        out = json.loads(Crop_Trace.finite_result(raw), parse_constant=lambda c: self.fail(c))
        self.assertEqual(out, {'a': None, 'b': [1, None, {'c': None}], 'd': 'NaN stays text', 'e': 2.5})
        clean = '{"x":1}'; self.assertEqual(Crop_Trace.finite_result(clean), clean)
        broken = '{"x": NaN'; self.assertEqual(Crop_Trace.finite_result(broken), broken)

    def test_every_hazard_result_is_strict_json_across_seasons_and_counties(self):
        cases = [('Bay', '2007-09-10'), ('Polk', '2012-07-04'), ('Alachua', '2015-01-20'), ('Collier', '2019-08-15'), ('Leon', '2023-03-02')]
        for county, date in cases:
            for fn, window in ((assess_storm_risk, 3), (assess_freeze_risk, 2), (assess_drought_risk, 0)):
                if fn is assess_storm_risk and date > '2024-12-31':
                    continue
                r = apply_dollar_policy(fn(county, date, window), False)
                json.dumps(r, allow_nan=False)           # raises on NaN or Infinity

    def test_warm_season_freeze_has_no_undefined_temperature_text(self):
        r = apply_dollar_policy(assess_freeze_risk('Bay', '2007-09-10', 2), False)
        self.assertIsNone(r['hazard']['tmin_coldest_cell_C']); self.assertNotIn('nan', r['summary'].lower())

    def test_dispatch_returns_strict_json_even_if_a_tool_emits_nan(self):
        out = Crop_Trace.dispatch_recorded(lambda name, args, actions, ms: '{"v":NaN}', 'any_tool', {}, [], None)
        json.loads(out, parse_constant=lambda c: self.fail(c))


class WindowIsStated(unittest.TestCase):
    def render(self, fn, county, date, window, kind):
        r = apply_dollar_policy(fn(county, date, window), False); v = {x['metric']: x for x in views.project(packet(r, {'county': county, 'date': date, 'hazard': kind}), SRC)}
        return r, v

    def test_the_peak_day_is_named_with_the_loss_and_not_with_the_index(self):
        seen = 0
        for fn, county, date, window, kind in ((assess_storm_risk, 'Duval', '2017-09-14', 3, 'hurricane'), (assess_storm_risk, 'Lee', '2022-09-30', 2, 'hurricane'), (assess_freeze_risk, 'Gulf', '2011-01-11', 2, 'freeze')):
            r, v = self.render(fn, county, date, window, kind); text = views.render(v['hazard_tier'], SRC); peak = r['hazard']['peak_day']
            self.assertIn(f'{county} County, night of {date} (low on the morning of ' if kind == 'freeze' else f'{county} County, {date}:', text)   # a freeze date is the night, its low falls on the next morning
            if peak != date: self.assertNotIn(peak, text, text); seen += 1           # the index and tier are those of the date
            if 'loss_by_group' in v: self.assertIn(f"peak {'night' if kind == 'freeze' else 'day'} {peak}", views.render(v['loss_by_group'], SRC))
        self.assertTrue(seen)

    def test_the_peak_day_is_stated_when_it_is_asked_for(self):
        """2026-12-09: the index answer is that of the date, so a request for the day the hazard peaked gets the strongest day of the 30 days as its opening line."""
        for fn, county, date, kind in ((assess_storm_risk, 'Duval', '2017-09-25', 'hurricane'), (assess_storm_risk, 'Lee', '2022-10-10', 'hurricane'), (assess_freeze_risk, 'Gulf', '2011-01-20', 'freeze')):
            r, v = self.render(fn, county, date, 30, kind); peak = r['hazard']['peak_day']; self.assertNotEqual(peak, date)
            for ask in ('peak_day',):      # the model names what the request asks for; the host no longer reads the wording
                lines = views.peak_day([v['hazard_tier']], ask); self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith(f'{county} County, 30 days to {date}: the {kind} hazard index was highest on ' + ('the night of ' if kind == 'freeze' else '') + f'**{peak}** ('), lines[0])
                self.assertIn(f"tier **{r['tier']['level']}**", lines[0])
            for ask in ('value', 'highest', 'other', None):
                self.assertEqual(views.peak_day([v['hazard_tier']], ask), [])

    def test_single_date_requests_say_so(self):
        r, v = self.render(assess_storm_risk, 'Sumter', '2022-11-13', 0, 'hurricane'); text = views.render(v['hazard_tier'], SRC)
        self.assertIn('that date only', text); self.assertNotIn('largest within', text)
        r, v = self.render(assess_freeze_risk, 'Gulf', '2011-01-11', 0, 'freeze'); self.assertIn('that date only', views.render(v['hazard_tier'], SRC))

    def test_freeze_negative_temperatures_are_still_shown(self):
        r, v = self.render(assess_freeze_risk, 'Gulf', '2011-01-11', 2, 'freeze'); text = views.render(v['hazard_tier'], SRC)
        self.assertIn(f"{r['hazard']['tmin_coldest_cell_C']:.1f} °C", text)


if __name__ == '__main__':
    unittest.main()
