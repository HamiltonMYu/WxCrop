import json
import pathlib
import tempfile
import unittest

from Agents import County_Daily_Index as C
from Agents import County_Daily_Freeze as CF
from Agents import County_Daily_Drought as CD
from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk, assess_freeze_risk, load_storm_index_day, load_freeze_index_day


class CountyDailyIndexTests(unittest.TestCase):
    def test_table_days_need_no_computation(self):
        self.assertEqual(C.missing_days('2022-09-30'), [])
        recs = C.window_values('2022-09-30')
        self.assertEqual(len(recs), 30)
        self.assertEqual(recs[-1]['date'], '2022-09-30')

    def test_loss_window_keeps_the_storm_for_30_days(self):
        def manatee(day):
            g = next(x for x in load_storm_index_day(day)['aggregation']['groups'] if x['county'] == 'Manatee')['storm_index']
            return g['S_production_scale'], g['peak_day']
        s28, p28 = manatee('2022-09-28')
        s_late, p_late = manatee('2022-10-20')
        self.assertEqual((p28, p_late), ('2022-09-28', '2022-09-28'))
        self.assertEqual(s28, s_late)
        s_after, _ = manatee('2022-11-05')   # the storm has left the 30-day window
        self.assertLess(s_after, 0.01)

    def test_assessment_uses_the_same_window(self):
        r = assess_storm_risk('Manatee', '2022-10-20')
        self.assertEqual(r['hazard']['window_days'], 30)
        self.assertEqual(r['hazard']['peak_day'], '2022-09-28')
        self.assertLess(r['hazard']['H_day'], 0.1)
        self.assertEqual(r['tier']['level'], 'severe')
        one = assess_storm_risk('Manatee', '2022-10-20', 0)
        self.assertEqual(one['hazard']['window_days'], 0)
        self.assertEqual(one['tier']['level'], 'baseline')

    def test_uncached_window_is_reported_not_computed(self):
        with self.assertRaises(C.NotCached) as ctx:
            C.window_values('2027-01-31')
        self.assertEqual(len(ctx.exception.missing), 30)

    def test_county_tiers_follow_h(self):
        rows = {r['county']: r for r in C.county_h('2022-09-28')['counties']}
        self.assertEqual(rows['Manatee']['tier'], 'severe')
        self.assertAlmostEqual(rows['Manatee']['H'], 19.30, places=1)   # v2.1 refit with the establishment-cost floor (AU, 2026-10-19): w0 4.73, a 0.221
        self.assertEqual(rows['Jackson']['tier'], 'baseline')
        coll = C.county_h_collection('2022-09-28')
        f = next(x for x in coll['features'] if x['properties']['NAME'] == 'Manatee')['properties']
        self.assertEqual(f['level'], 4)
        self.assertEqual(set(f['components']), {'wind', 'rain'})


    def test_cache_written_under_other_parameters_is_ignored(self):
        old = C.CACHE_DIR
        with tempfile.TemporaryDirectory() as tmp:
            C.CACHE_DIR = pathlib.Path(tmp)
            try:
                day = '2027-03-05'
                rec = {"date": day, "counties": ["081"], "groups": ["citrus"], "w": [1.0], "r_t": [0.0], "H": [0.0], "S": [[0.0]], "source": "live", "wind_source": "x", "version": "other"}
                (C.CACHE_DIR / f"{day}.json").write_text(json.dumps(rec), encoding="utf-8")
                self.assertIsNone(C.cached_day(day))
                self.assertFalse(C.has_day(day))
                rec["version"] = C.param_version()
                (C.CACHE_DIR / f"{day}.json").write_text(json.dumps(rec), encoding="utf-8")
                self.assertIsNotNone(C.cached_day(day))
                self.assertTrue(C.has_day(day))
            finally:
                C.CACHE_DIR = old


    def test_freeze_window_and_county_layer(self):
        self.assertEqual(CF.missing_days('2010-01-20'), [])
        g = next(x for x in load_freeze_index_day('2010-01-20')['aggregation']['groups'] if x['county'] == 'Hendry')['storm_index']
        self.assertEqual(g['peak_day'], '2010-01-11')
        r = assess_freeze_risk('Hendry', '2010-02-05')   # the January 2010 freeze is inside the 30 days
        self.assertEqual((r['hazard']['peak_day'], r['tier']['level']), ('2010-01-11', 'severe'))
        self.assertEqual(assess_freeze_risk('Hendry', '2010-02-05', 0)['hazard']['window_days'], 0)
        f = next(x for x in CF.county_f_collection('2010-01-11')['features'] if x['properties']['NAME'] == 'Hendry')['properties']
        self.assertEqual(f['level'], 4)
        self.assertEqual(set(f['components']), {'tmin', 'exceed', 'cloud'})
        with self.assertRaises(C.NotCached):
            CF.window_values('2027-01-31')

    def test_drought_county_layer(self):
        coll = CD.county_d_collection('2022-08-15')
        f = next(x for x in coll['features'] if x['properties']['NAME'] == 'Hendry')['properties']
        self.assertEqual(f['level'], 1)
        self.assertEqual(set(f['components']), {'spei', 'season'})
        with self.assertRaises(ValueError):
            CD.county_d_collection('2030-01-01')

    def test_drought_recipe_reproduces_the_table_from_the_extended_series(self):
        import numpy as np
        import pandas as pd
        base = CD._base(); saved = dict(CD._STATE["base"]); old_dir = CD.CACHE_DIR; ref = CD.table_day('2025-08-15')
        keep = base["dates"] <= pd.Timestamp('2025-06-30')
        CD._STATE["base"] = {**base, "dates": base["dates"][keep], "P": base["P"][keep], "PET": base["PET"][keep], "dd32": base["dd32"][keep]}
        real_table = CD.table_day
        with tempfile.TemporaryDirectory() as tmp:
            CD.CACHE_DIR = pathlib.Path(tmp); CD.table_day = lambda d: None
            try:
                rec = CD.compute_day('2025-08-15')   # the weeks after 2025-06-30 come from gridMET cells
            finally:
                CD.table_day = real_table; CD.CACHE_DIR = old_dir; CD._STATE["base"] = saved
        self.assertLess(float(np.abs(rec["Dz_season"] - ref["Dz_season"]).max()), 1e-3)
        self.assertLess(float(np.abs(rec["S"] - ref["S"]).max()), 1e-4)

    def test_dates_after_the_table_keep_the_september_loss(self):
        """A date after the stored table is computed from the weather to that date. From October the loss is the final value of the season (30 September)
        and the index is that of the October to March half-year."""
        import numpy as np
        old_dir = CD.CACHE_DIR
        with tempfile.TemporaryDirectory() as tmp:
            CD.CACHE_DIR = pathlib.Path(tmp)
            try:
                self.assertEqual(CD.missing_days('2026-10-20'), ['2026-10-20'])
                rec = CD.compute_day('2026-10-20')
            finally:
                CD.CACHE_DIR = old_dir
        sep = CD.table_day('2026-09-30')
        self.assertLess(float(np.abs(np.asarray(rec["S"]) - sep["S"]).max()), 1e-6)
        self.assertTrue(np.all(np.asarray(rec["Dz_season"]) >= 0)); self.assertEqual(rec["season_through"], '2026-10-20')

    def test_storm_wind_is_the_field_of_the_day(self):
        """2026-12-09: the county wind of a storm day is the best-track field of that UTC day (county p90), as in the research table; no value is carried to the days around it."""
        import datetime
        import numpy as np
        for day in ('2022-09-28', '2017-09-12', '2024-09-27'):
            rec = C.table_day(day); w, used = C._storm_wind(datetime.date.fromisoformat(day), len(rec['counties'])); hit = w > 0
            self.assertTrue(used and hit.sum() > 30)
            self.assertLess(float(np.abs(w[hit] - rec['w'][hit]).max()), 1e-3)
        lee = [str(c) for c in C.table_day('2017-09-12')['counties']].index('071')
        h = [float(C.table_day(d)['H'][lee]) for d in ('2017-09-10', '2017-09-12')]
        self.assertGreater(h[0], 10); self.assertLess(h[1], 0.01)       # Irma over Lee County on the 10th, gone by the 12th
        self.assertEqual(C._storm_wind(datetime.date(2020, 7, 15), 67)[1], [])

    def test_minimum_temperature_layer_shows_the_night_of_the_date(self):
        """2026-12-09: the tmin layer of a date is the night that starts on it (low on the next morning), the same night as the cloud and Fz layers and the county freeze table."""
        import datetime
        import numpy as np
        from Agents.Hazard_Layers import PrismTminProvider
        from Agents.On_Demand_Weather import FLORIDA_BBOX
        p = PrismTminProvider(); d = datetime.date(2010, 1, 10)
        night = p.fetch(d, FLORIDA_BBOX); morning = p.fetch_morning(d + datetime.timedelta(days=1), FLORIDA_BBOX)
        self.assertTrue(np.array_equal(night.values, morning.values, equal_nan=True))
        self.assertIn('night of 2010-01-10', night.aggregation); self.assertIn('morning of 2010-01-11', night.aggregation)
        self.assertEqual(night.source_times, ('2010-01-11',))

    def test_dry_heat_index_has_two_half_years_and_the_loss_follows_the_crop_year(self):
        """2026-12-10 (user): the dry-heat index has two half-years, April to September and October to March, with the same formula, parameters and
        tier boundaries, so every date has an index and a tier. The loss is that of the crop year to the date: the season to the date from April to
        September, its final value (30 September) from October to December, and zero from January to March, before the season starts."""
        import numpy as np
        from Agents import Crop_Tool_Selections as views
        from Agents.Geospatial_Loss_Reporting_Agent import assess_drought_risk, load_drought_index_day, apply_dollar_policy
        self.assertFalse(hasattr(CD, 'outside_season'))
        self.assertEqual([(CD.half_year_of(d)['half'], str(CD.half_year_of(d)['start'])) for d in ('2011-04-01', '2011-09-30', '2011-10-01', '2012-03-31')],
                         [('april_september', '2011-04-01'), ('april_september', '2011-04-01'), ('october_march', '2011-10-01'), ('october_march', '2011-10-01')])
        self.assertEqual(CD.season_of('2011-07-15'), {'year': 2011, 'ended': False, 'started': True, 'reference_day': '2011-07-15'})
        self.assertEqual(CD.season_of('2011-11-15'), {'year': 2011, 'ended': True, 'started': True, 'reference_day': '2011-09-30'})
        self.assertEqual(CD.season_of('2012-02-15'), {'year': 2012, 'ended': False, 'started': False, 'reference_day': None})
        j = [str(c) for c in CD.table_day('2011-09-30')['counties']].index('063'); sep = CD.table_day('2011-09-30')
        first = CD.table_day('2011-10-01'); nov = CD.table_day('2011-11-15'); feb = CD.table_day('2012-02-15')
        self.assertLess(float(np.abs(nov['S'] - sep['S']).max()), 1e-6)                    # the final loss of the season stands to December
        self.assertEqual(float(np.abs(feb['S']).max()), 0.0)                               # the new crop year has no dry-heat loss before April
        self.assertAlmostEqual(float(first['slow'][j]), max(float(first['D'][j]), 0.0), places=5)          # the half-year starts on 1 October: its mean is the deficit of that day
        self.assertNotAlmostEqual(float(nov['Dz_season'][j]), float(sep['Dz_season'][j]), places=2)
        src = {'fsaid_dataset': 'FSAID VII', 'fsaid_base_year': 2018, 'fsaid_source_selection': {'source_id': 'fsaid7', 'version': 'FSAID VII', 'base_year': 2018}}
        sept = assess_drought_risk('Jackson', '2011-09-30')
        for key in ('loss_season', 'tier_on_date', 'half_year'):
            self.assertNotIn(key, sept)                                                    # in season the result is the one it was
        for day, status, year in (('2011-10-01', 'final', 2011), ('2011-12-15', 'final', 2011), ('2012-02-10', 'not started', 2012)):
            r = assess_drought_risk('Jackson', day); rec = CD.table_day(day)
            self.assertNotIn('outside_season', r)
            self.assertAlmostEqual(r['hazard']['Dz_half_year_to_date'], float(rec['Dz_season'][j]), places=3)
            self.assertEqual(r['tier_on_date']['level'], views._tier_of(r['hazard']['Dz_half_year_to_date'], r['tier']['thresholds']))
            self.assertEqual((r['loss_season']['year'], r['loss_season']['status']), (year, status))
            self.assertEqual(r['tier']['level'], r['loss_season']['tier']); self.assertEqual(r['hazard']['Dz_season_to_date'], r['loss_season']['Dz'])
            self.assertIn('for the October to March half-year to date', r['summary'])
            pk = {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': {'county': 'Jackson', 'date': day, 'hazard': 'drought'}, 'result': apply_dollar_policy(dict(r), True), 'error': None,
                  'invariant_validation': {'valid': True}, 'source': src}
            found = views.project(pk, src); text = views.render(found[0], src)
            self.assertEqual(found[0]['metric'], 'hazard_tier'); self.assertEqual(found[0]['value'], r['hazard']['Dz_half_year_to_date']); self.assertEqual(found[0]['tier'], r['tier_on_date']['level'])
            self.assertIn('Dz of the October to March half-year to the date', text)
            if status == 'final':
                self.assertAlmostEqual(r['loss_season']['Dz'], float(sep['Dz_season'][j]), places=3)
                self.assertEqual(r['loss_season']['tier'], 'severe'); self.assertEqual([x['metric'] for x in found], ['hazard_tier', 'loss_by_group'])
                self.assertEqual({g['group']: g['expected_loss_fraction_insurance_scale'] for g in r['crop_groups']},
                                 {g['group']: g['expected_loss_fraction_insurance_scale'] for g in sept['crop_groups']})
                self.assertNotIn('expected loss', text)      # the tier of the date is what is asked: the season the loss follows is stated by the loss table
                table = views.render(found[1], src)
                self.assertTrue(table.startswith('Jackson County, April to September season of 2011, final: expected loss as a share')); self.assertIn('(drought hazard of that season, Dz = ', table)
            else:
                self.assertEqual(r['loss_season']['Dz'], 0.0); self.assertEqual([x['metric'] for x in found], ['hazard_tier'])
                self.assertTrue(all(g['expected_loss_fraction_insurance_scale'] == 0 for g in r['crop_groups']))
                self.assertIn('The April to September season of 2012 has not started, so the expected dry-heat loss of the crop year is **0.0%** so far.', text)
            bad = dict(pk['result'], loss_season=dict(r['loss_season'], tier='likely' if r['loss_season']['tier'] != 'likely' else 'severe'))      # a season tier that the stated tier does not carry
            self.assertEqual(views.project(dict(pk, result=bad), src), [])
        calm = assess_drought_risk('Jackson', '2022-11-15')      # a season that ended at the baseline tier: no loss table, and the answer says why
        pk = {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': {'county': 'Jackson', 'date': '2022-11-15', 'hazard': 'drought'}, 'result': apply_dollar_policy(dict(calm), True), 'error': None,
              'invariant_validation': {'valid': True}, 'source': src}
        found = views.project(pk, src); self.assertEqual([x['metric'] for x in found], ['hazard_tier'])
        self.assertTrue(views.render(found[0], src).endswith('The expected loss is that of the April to September season of 2022, which ended at the **baseline** tier, '
                                                             'so insured crop losses stay at their background level.'))
        for call in (CD.county_d_collection, load_drought_index_day):
            self.assertTrue(call('2012-02-10'))

    def test_dry_heat_grid_layer_follows_the_half_year(self):
        """The grid layer of an October to March date runs from 1 October, as the county value does."""
        import datetime
        import numpy as np
        from Agents import Hazard_Layers as H
        from Agents.On_Demand_Weather import FLORIDA_BBOX
        provider = next(p for p in (getattr(H, n) for n in dir(H)) if isinstance(p, type) and getattr(p, 'key', None) == 'dindex')
        grid = provider().fetch(datetime.date(2017, 2, 4), FLORIDA_BBOX)
        self.assertEqual(grid.extra_metadata['half_year_start'], '2016-10-01'); self.assertIn('October to March', grid.aggregation)
        self.assertTrue(np.isfinite(grid.values).any()); self.assertGreaterEqual(float(np.nanmin(grid.values)), 0.0)


if __name__ == '__main__':
    unittest.main()


class WeatherReadingHeadlineTests(unittest.TestCase):
    def test_dry_heat_reading_inside_the_season(self):
        from Agents import Crop_Weather_Tools as W
        reading = {"payload": {"kind": "weather", "layer": "dindex", "date": "2016-08-04", "scope": "county", "metadata": {},
                               "rows": [{"county": "Wakulla", "status": "complete", "values": {"dindex": {"value": 1.103, "units": "Dz", "level": 1}}}]}}
        inside = W.headline(reading)[0]
        self.assertIn("half-year to date", inside); self.assertIn("**1.103 Dz**", inside)

    def test_minimum_temperature_date_is_passed_as_the_user_names_it(self):
        from Agents import Crop_Weather_Tools as W
        text = next(t["function"]["description"] for t in W.TOOLS if t["function"]["name"] == "get_weather")
        self.assertIn("A date the user names is that night: pass it unchanged", text)
