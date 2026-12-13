import copy
import unittest

from Agents import Crop_Tool_Selections as views
from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk

SRC = {'fsaid_dataset': 'FSAID VII', 'fsaid_base_year': 2018, 'fsaid_source_selection': {'source_id': 'fsaid7', 'version': 'FSAID VII', 'base_year': 2018}}


def packet(result, county, date):
    return {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': {'county': county, 'date': date, 'hazard': 'hurricane'},
            'result': result, 'error': None, 'invariant_validation': {'valid': True}, 'source': SRC}


class StormToolViewTests(unittest.TestCase):
    def test_severe_county_gets_tier_and_loss_views(self):
        p = packet(assess_storm_risk('Manatee', '2022-09-28', 3), 'Manatee', '2022-09-28')
        v = {x['metric']: x for x in views.project(p, SRC)}
        self.assertEqual(set(v), {'hazard_tier', 'loss_by_group'})
        text = views.render(v['hazard_tier'], SRC)
        self.assertIn('H = 19.30', text); self.assertIn('severe', text); self.assertIn('81%', text)   # AU refit 2026-10-19
        table = views.render(v['loss_by_group'], SRC)
        self.assertIn('| citrus |', table); self.assertNotIn('$', table.replace('$100k', ''))

    def test_baseline_county_gets_tier_view_only(self):
        p = packet(assess_storm_risk('Jackson', '2022-09-28', 3), 'Jackson', '2022-09-28')
        v = views.project(p, SRC)
        self.assertEqual([x['metric'] for x in v], ['hazard_tier'])
        self.assertIn('no different from months without a storm', views.render(v[0], SRC))
        self.assertIn('stay at their background level', views.render(v[0], SRC))

    def test_tier_must_follow_from_index_and_thresholds(self):
        r = assess_storm_risk('Manatee', '2022-09-28', 3); r = copy.deepcopy(r); r['tier']['level'] = 'baseline'
        self.assertEqual(views.project(packet(r, 'Manatee', '2022-09-28'), SRC), [])

    def test_index_and_tier_are_those_of_the_date_and_the_loss_covers_the_window(self):
        r = assess_storm_risk('Holmes', '2009-12-21', 30)                       # a quiet day 19 days after the strongest day of its window
        v = {x['metric']: x for x in views.project(packet(r, 'Holmes', '2009-12-21'), SRC)}
        text = views.render(v['hazard_tier'], SRC)
        self.assertRegex(text, r'^Holmes County, 2009-12-21: hurricane hazard index \*\*H = 0(?:\.\d{1,3})?\*\*, tier \*\*baseline\*\*')
        self.assertIn('Inputs on the date:', text)
        for word in ('30 days', '1.626', '2009-12-02', 'elevated ('):                 # an index or tier answer says nothing about the window
            self.assertNotIn(word, text)
        self.assertNotIn('answer ends here', text)                               # the window holds an elevated day, so a loss table follows
        table = views.render(v['loss_by_group'], SRC)
        self.assertTrue(table.startswith("Holmes County, 30 days to 2009-12-21: expected loss as a share of each crop group's expected season value "
                                         "(hurricane hazard, peak day 2009-12-02, H = 1.626, tier **elevated**; insured units)."))
        line = views.named_group_loss([v['loss_by_group']], 'expected loss for ' + v['loss_by_group']['groups'][0]['group'].replace('_', ' '))
        self.assertTrue(line and line[0].startswith('Holmes County, 30 days to 2009-12-21, '))

    def test_the_tier_of_the_date_must_follow_from_the_index_of_the_date(self):
        r = copy.deepcopy(assess_storm_risk('Holmes', '2009-12-21', 30)); r['tier_on_date']['level'] = 'elevated'
        self.assertEqual(views.project(packet(r, 'Holmes', '2009-12-21'), SRC), [])

    def test_probabilities_must_be_valid(self):
        r = copy.deepcopy(assess_storm_risk('Manatee', '2022-09-28', 3)); r['crop_groups'][0]['claim_probability'] = 1.7
        metrics = [x['metric'] for x in views.project(packet(r, 'Manatee', '2022-09-28'), SRC)]
        self.assertIn('hazard_tier', metrics)
        loss = [x for x in views.project(packet(r, 'Manatee', '2022-09-28'), SRC) if x['metric'] == 'loss_by_group']
        self.assertTrue(all(g['probability'] <= 1 for x in loss for g in x['groups']))

    def test_groups_the_tool_marks_not_modelled_show_no_loss_figure(self):
        from Agents.Geospatial_Loss_Reporting_Agent import assess_drought_risk
        r = assess_drought_risk('Suwannee', '2011-08-31', 0)
        flagged = [g['group'] for g in r['crop_groups'] if 'not modelled' in str(g.get('confidence'))]
        self.assertTrue(flagged)
        p = {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': {'county': 'Suwannee', 'date': '2011-08-31', 'hazard': 'drought'},
             'result': r, 'error': None, 'invariant_validation': {'valid': True}, 'source': SRC}
        table = views.render({x['metric']: x for x in views.project(p, SRC)}['loss_by_group'], SRC)
        for g in flagged: self.assertIn(f"| {g.replace('_', ' ')} | not modelled | not modelled |", table)
        self.assertIn('does not cover the crop groups marked not modelled', table); self.assertIn('| peanut | **', table)
        self.assertLess(table.index('| peanut |'), table.index('not modelled'))                      # covered groups come first



class ModelOpeningTests(unittest.TestCase):
    """A request of a kind the host has no sentence for: the model writes the opening, the host checks its numbers and counties."""
    RENDERED = ('Lee County, 2022-09-28: Daily maximum sustained wind (HURDAT2 storm field) **62.503 m s-1** (display level 7).\n'
                '| Lee | wind | 62.503 | m s-1 | 7 | complete |\n| Polk | wind | 30.118 | m s-1 | 6 | complete |\nTier boundaries on H: elevated ≥ 1, likely ≥ 2, severe ≥ 4.')
    ASK = 'Was the wind in Lee County on 28 September 2022 more than twice that in Polk County?'

    def test_numbers_and_counties_of_the_results_pass(self):
        from Agents import Answer_Wording as wording
        ok = 'Yes: Lee County had 62.503 m s-1 on 2022-09-28, more than twice the 30.118 m s-1 of Polk County.'
        self.assertEqual(wording.verified_opening(ok, self.RENDERED, self.ASK), ok)
        self.assertEqual(wording.verified_opening('Yes, 62.5 m s-1 in Lee County against 30.1 m s-1 in Polk County.', self.RENDERED, self.ASK),
                         'Yes, 62.5 m s-1 in Lee County against 30.1 m s-1 in Polk County.')      # a correct rounding of a shown value

    def test_a_difference_or_ratio_of_two_values_in_the_sentence_passes(self):
        from Agents import Answer_Wording as wording
        for ok in ('Lee County was 32.385 m s-1 above Polk County: 62.503 m s-1 against 30.118 m s-1.',
                   'Yes: 62.503 m s-1 in Lee County is 2.08 times the 30.118 m s-1 of Polk County.',
                   'Lee County was about 32.4 m s-1 higher (62.5 m s-1 against 30.1 m s-1 in Polk County).'):
            self.assertEqual(wording.verified_opening(ok, self.RENDERED, self.ASK), ok)
        loss = 'DeSoto County, citrus: expected hurricane loss **83.2%** of expected season value.'      # the results are shown rounded; the model may hold the unrounded value
        self.assertTrue(wording.verified_opening('Yes, the expected loss was 83.17%, above 20%.', loss, 'Was the loss above 20 percent?'))
        self.assertIsNone(wording.verified_opening('Yes, the expected loss was 83.7%, above 20%.', loss, 'Was the loss above 20 percent?'))

    def test_a_computed_or_foreign_number_or_county_is_dropped(self):
        from Agents import Answer_Wording as wording
        for bad in ('Yes, the wind in Lee County was 2.075 times that in Polk County.',            # a ratio the model computed
                    'Yes: 63.9 m s-1 in Lee County against 30.118 m s-1 in Polk County.',            # not a value of the results
                    'Yes, and Collier County was higher still at 62.503 m s-1.',                    # a county that is not in the results
                    'Lee County was 30.385 m s-1 above Polk County.',                                # a difference whose two values are not in the sentence
                    'Lee County was 33.5 m s-1 above Polk County: 62.503 m s-1 against 30.118 m s-1.',      # a wrong difference
                    'Yes.\n| a | b |', ''):
            self.assertIsNone(wording.verified_opening(bad, self.RENDERED, self.ASK), bad)


if __name__ == '__main__':
    unittest.main()


class ComparisonTests(unittest.TestCase):
    """The host states which selected assessment is highest; the views carry only what the line needs."""
    def view(self, county, kind, value, tier, date='2022-09-28', label='H', unit=''):
        return {'tool': 'storm_assessment', 'metric': 'hazard_tier', 'hazard_type': kind, 'county': county, 'date': date,
                'window_days': 30, 'value': value, 'tier': tier, 'label': label, 'unit': unit}

    def dry(self, county, date, value, tier, year, status, season_dz, season_tier):
        """A dry-heat view of an October to March date: the index and tier of the date's own half-year, and the April to September season the loss follows."""
        return dict(self.view(county, 'drought', value, tier, date=date, label='Dz'), window_days=None, peak_value=season_dz, peak_tier=season_tier,
                    loss_season={'year': year, 'status': status, 'season_end': f'{year}-09-30' if status == 'final' else None, 'Dz': season_dz, 'tier': season_tier})

    def test_one_assessment_or_other_tools_give_no_line(self):
        self.assertEqual(views.comparison([self.view('Lee', 'hurricane', 26.2, 'severe')]), [])
        self.assertEqual(views.comparison([{'tool': 'crop_stats', 'metric': 'crop_acres'}] * 2), [])

    def test_counties_are_compared_on_one_hazard_and_date(self):
        lines = views.comparison([self.view('Seminole', 'hurricane', 4.4, 'severe'), self.view('Volusia', 'hurricane', 7.31, 'severe')])
        self.assertEqual(lines, ['**Volusia County** has the higher hurricane hazard index for 2022-09-28: H = 7.31, against 4.4 in Seminole County.'])
        pair = [self.view('Seminole', 'hurricane', 4.4, 'severe'), self.view('Volusia', 'hurricane', 7.3149, 'severe')]
        self.assertEqual(views.comparison(pair, 'lowest'),
                         ['**Seminole County** has the lower hurricane hazard index for 2022-09-28: H = 4.4, against 7.315 in Volusia County.'])
        self.assertEqual(views.comparison(pair + [self.view('Lee', 'hurricane', 26.2, 'severe')], 'highest'),
                         ['**Lee County** has the highest hurricane hazard index for 2022-09-28 (H = 26.2), ahead of Volusia County (7.315), Seminole County (4.4).'])
        other_day = views.comparison([self.view('Seminole', 'hurricane', 4.4, 'severe'), self.view('Volusia', 'hurricane', 7.31, 'severe', date='2022-09-29')])
        self.assertEqual(other_day, [])

    def test_equal_values_are_not_ranked(self):
        lines = views.comparison([self.view('Seminole', 'hurricane', 1.0, 'elevated'), self.view('Volusia', 'hurricane', 1.0, 'elevated')])
        self.assertEqual(len(lines), 1); self.assertIn('equal at the top', lines[0]); self.assertNotIn('Highest', lines[0])

    def test_hazards_of_one_county_are_compared_by_tier(self):
        three = lambda a, b, c: [self.view('Polk', 'hurricane', 2.7, a), self.view('Polk', 'freeze', 0.0, b, label='Fz', unit=' °C'), self.view('Polk', 'drought', 1.2, c, label='Dz')]
        self.assertEqual(views.comparison(three('likely', 'baseline', 'baseline')),
                         ['**Hurricane** has the highest risk tier for Polk County on 2022-09-28 (likely). Others: freeze baseline, drought baseline.'])
        self.assertEqual(views.comparison(three('baseline', 'baseline', 'baseline')),
                         ['All three hazards are at the baseline tier for Polk County on 2022-09-28, so none stands above the others.'])
        shared = views.comparison(three('likely', 'baseline', 'likely'))[0]
        self.assertIn('is shared by hurricane and drought', shared); self.assertIn('Others: freeze baseline', shared)


    def test_hazards_are_compared_by_the_loss_of_a_named_crop_group(self):
        """No crop named: the tier of the date. A crop group named: its expected loss over the loss period (user rule 2026-12-10)."""
        tiers = [dict(self.view('Collier', 'hurricane', 0.0, 'baseline'), peak_tier='severe'), dict(self.view('Collier', 'freeze', 0.0, 'baseline', label='Fz', unit=' °C'), peak_tier='baseline'),
                 self.view('Collier', 'drought', 1.9, 'likely', label='Dz')]
        table = lambda kind, groups: {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': kind, 'county': 'Collier', 'date': '2022-09-28', 'window_days': 30, 'groups': groups}
        storm = table('hurricane', [{'group': 'citrus', 'expected': 0.655, 'probability': 0.913}, {'group': 'vegetable', 'expected': 0.423, 'probability': 0.669}])
        dry = table('drought', [{'group': 'vegetable', 'expected': 0.021, 'probability': 0.3}, {'group': 'citrus', 'expected': 0.0, 'probability': 0.0, 'not_modelled': True}])
        by_tier = '**Drought** has the highest risk tier for Collier County on 2022-09-28 (likely). Others: hurricane baseline, freeze baseline.'
        ask = 'Which hazard posed the highest risk to {} in Collier County on September 28, 2022?'
        self.assertEqual(views.comparison(tiers + [storm, dry], 'highest', ask.format('crops')), [by_tier])            # no crop named
        self.assertEqual(views.comparison(tiers + [storm, dry], 'highest', ask.format('citrus')),
                         ['Collier County, citrus: **hurricane** has the only expected loss above the background level, **65.5%** of expected season value (30 days to 2022-09-28). '
                          'Freeze stays at the baseline tier, so its insured losses stay at the background level. The drought model does not cover this crop group.'])
        self.assertEqual(views.comparison(tiers + [storm, dry], 'highest', ask.format('vegetables')),
                         ['Collier County, vegetable: **hurricane** has the higher expected loss, **42.3%** of expected season value (30 days to 2022-09-28), '
                          'against 2.1% for drought (season to 2022-09-28). Freeze stays at the baseline tier, so its insured losses stay at the background level.'])
        places = set(); views.comparison(tiers + [storm, dry], 'highest', ask.format('citrus'), places)
        self.assertEqual(places, {('Collier', '2022-09-28')})
        self.assertEqual(views.named_group_loss([storm, dry], ask.format('citrus'), 'highest', places), [])            # the comparison already states the row
        self.assertEqual(len(views.named_group_loss([storm, dry], ask.format('citrus'), 'highest')), 2)
        self.assertEqual(views.comparison(tiers + [storm], 'highest', ask.format('citrus')), [by_tier])                 # the drought table exists and is not selected
        self.assertEqual(views.comparison(tiers + [storm, dry], 'highest', ask.format('citrus and vegetables')), [by_tier])   # two groups named
        self.assertEqual(views.comparison(tiers, 'highest', ask.format('citrus')), [by_tier])                           # no loss table selected


    def test_a_crop_of_a_group_is_answered_by_the_loss_of_its_group(self):
        """A request that names a crop is answered from the loss model (user rule 2026-12-10). The loss models are fitted per crop group, so a
        crop is answered by the group that holds it; a crop outside every group has no loss figure and keeps the comparison by tier."""
        group = views.request_group
        self.assertEqual(group('risk to tomatoes in Manatee County'), ('vegetable', 'tomatoes'))
        self.assertEqual(group('risk to oranges in Orange County'), ('citrus', 'oranges'))
        self.assertEqual(group('risk to sweet corn in Palm Beach County'), ('vegetable', 'sweet corn'))
        self.assertEqual(group('risk to corn in Jackson County'), ('grain_oilseed', 'corn'))
        self.assertEqual(group('risk to blueberries in Alachua County'), ('other_fruit', 'blueberries'))
        self.assertEqual(group('risk to tomatoes and other vegetables'), ('vegetable', None))
        self.assertEqual(group('risk to citrus in Citrus County'), ('citrus', None))
        for text in ('risk to strawberries in Hillsborough County', 'risk to watermelon in Suwannee County', 'risk to sweet potatoes', 'risk to crops in Orange County',
                     'risk to crops in Citrus County', 'risk to tomatoes and oranges'):
            self.assertIsNone(group(text), text)
        date = '2024-10-10'
        tiers = [dict(self.view('Manatee', 'hurricane', 9.1, 'severe', date=date), peak_tier='severe'), dict(self.view('Manatee', 'freeze', 0.0, 'baseline', date=date, label='Fz', unit=' °C'), peak_tier='baseline')]
        off = self.dry('Manatee', date, 0.3, 'baseline', 2024, 'final', 0.9, 'baseline')      # October: the 2024 season ended at the baseline tier
        storm = {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': 'hurricane', 'county': 'Manatee', 'date': date, 'window_days': 30,
                 'groups': [{'group': 'vegetable', 'expected': 0.31, 'probability': 0.7}, {'group': 'other_fruit', 'expected': 0.12, 'probability': 0.4}]}
        ask = 'Which hazard was the bigger threat to {} in Manatee County on October 10, 2024?'
        lead = {}
        self.assertEqual(views.comparison(tiers + [off, storm], 'highest', ask.format('tomatoes'), None, lead),
                         ['Manatee County, vegetable (the crop group that holds tomatoes): **hurricane** has the only expected loss above the background level, **31.0%** of expected season value '
                          '(30 days to 2024-10-10). Freeze and drought stay at the baseline tier, so their insured losses stay at the background level.'])
        self.assertEqual(lead, {('Manatee', date): 'hurricane'})
        self.assertIsNone(views.crop_question(tiers + [off], ask.format('tomatoes')))
        by_tier = ['**Hurricane** has the highest risk tier for Manatee County on 2024-10-10 (severe). Others: freeze baseline, drought baseline.']
        self.assertEqual(views.comparison(tiers + [off, storm], 'highest', ask.format('strawberries')), by_tier)      # strawberries are in no group
        self.assertEqual(views.comparison(tiers + [off, storm], 'highest', ask.format('watermelon')), by_tier)
        for crop in ('strawberries', 'watermelon', 'sweet potatoes', 'pecans', 'carrots'):      # a crop outside every group is named: the request is not open, no closing question
            self.assertIsNone(views.crop_question(tiers + [off], ask.format(crop)), crop)
        self.assertEqual(views.crop_question(tiers + [off], ask.format('crops')), views.CROP_QUESTION)
        self.assertEqual(views.crop_question(tiers + [off], ask.format('farms')), views.CROP_QUESTION)
        self.assertFalse(views.names_outside_crop('risk to peanuts and green beans in Hay Springs'.replace('Hay Springs', 'Levy County')))
        # every compared hazard at the baseline over its loss period: the sentence is still about the loss of the named group
        calm = [dict(self.view('Suwannee', 'freeze', 0.0, 'baseline', date='2007-05-09', label='Fz', unit=' °C'), peak_tier='baseline'),
                dict(self.view('Suwannee', 'drought', 0.2, 'baseline', date='2007-05-09', label='Dz'), peak_tier='baseline')]
        quiet = {}
        self.assertEqual(views.comparison(calm, 'highest', 'Freeze or drought: which was worse for peanuts in Suwannee County on May 9, 2007?', None, quiet),
                         ['Suwannee County, peanut: freeze and drought stay at the baseline tier over their loss periods, so none of them has an expected loss above the background level.'])
        self.assertEqual(quiet, {('Suwannee', '2007-05-09'): None})
        # the season that ended above the baseline: its final loss is compared, and named as the loss of that season
        hot = dict(self.dry('Manatee', date, 0.3, 'baseline', 2024, 'final', 2.1, 'likely'), has_loss_table=True)
        hot_table = {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': 'drought', 'county': 'Manatee', 'date': date, 'window_days': None, 'tier': 'likely', 'label': 'Dz', 'unit': '',
                     'peak_value': 2.1, 'loss_season': hot['loss_season'], 'groups': [{'group': 'vegetable', 'expected': 0.021, 'probability': 0.3}]}
        self.assertEqual(views.comparison(tiers + [hot, storm, hot_table], 'highest', ask.format('tomatoes')),
                         ['Manatee County, vegetable (the crop group that holds tomatoes): **hurricane** has the higher expected loss, **31.0%** of expected season value (30 days to 2024-10-10), '
                          'against 2.1% for drought (April to September season of 2024, final). Freeze stays at the baseline tier, so its insured losses stay at the background level.'])
        self.assertEqual(views.comparison(tiers + [hot, storm], 'highest', ask.format('tomatoes')), by_tier)      # the drought table exists and is not selected
        self.assertEqual(views.named_group_loss([hot_table], 'What drought loss is expected for tomatoes in Manatee County on October 10, 2024?'),
                         ['Manatee County, April to September season of 2024, final, vegetable (the crop group that holds tomatoes): expected drought loss **2.1%** of expected season value; '
                          'probability of an insured loss **30.0%**.'])
        # a county without the crop group: no row in the table, or no table at all above the baseline
        self.assertEqual(views.comparison(tiers + [off, storm], 'highest', ask.format('oranges')),
                         ['Manatee County, citrus (the crop group that holds oranges): the records behind the loss models hold no value for this crop group in the county, so no expected loss is given for it.'])
        bare = [dict(tiers[0], has_loss_table=False), tiers[1]]
        self.assertEqual(views.comparison(bare, 'highest', ask.format('citrus')),
                         ['Manatee County, citrus: the records behind the loss models hold no value for this crop group in the county, so no expected loss is given for it.'])
        self.assertEqual(views.comparison([dict(tiers[0], has_loss_table=True), tiers[1]], 'highest', ask.format('citrus')), ['**Hurricane** has the highest risk tier for Manatee County on 2024-10-10 (severe). Others: freeze baseline.'])
        # one hazard, one crop: the row of its group, named as the group
        self.assertEqual(views.named_group_loss([storm], 'What hurricane loss is expected for tomatoes in Manatee County on October 10, 2024?'),
                         ['Manatee County, 30 days to 2024-10-10, vegetable (the crop group that holds tomatoes): expected hurricane loss **31.0%** of expected season value; probability of an insured loss **70.0%**.'])
        self.assertEqual(views.named_group_loss([storm], 'What hurricane loss is expected for strawberries in Manatee County on October 10, 2024?'), [])


    def test_a_hazard_comparison_without_a_crop_closes_with_the_question(self):
        """The default answer is the comparison by tier. The request may also mean one crop, so the answer asks (user rule 2026-12-10)."""
        three = [self.view('Polk', 'hurricane', 2.7, 'likely'), self.view('Polk', 'freeze', 0.0, 'baseline', label='Fz', unit=' °C'), self.view('Polk', 'drought', 1.2, 'baseline', label='Dz')]
        ask = 'Which hazard posed the highest {} in Polk County on September 28, 2022: hurricane, freeze or drought?'
        self.assertEqual(views.crop_question(three, ask.format('crop risk')), views.CROP_QUESTION)
        self.assertEqual(views.crop_question(three, ask.format('crop risk'), chinese=True), views.CROP_QUESTION_ZH)
        self.assertIsNone(views.crop_question(three, ask.format('risk to citrus')))                     # a crop group is named
        self.assertIsNone(views.crop_question(three, ask.format('risk to non-citrus fruit')))
        in_citrus = [dict(v, county='Citrus') for v in three]                                           # Citrus County is a place, not a crop
        self.assertEqual(views.crop_question(in_citrus, ask.format('crop risk').replace('Polk', 'Citrus')), views.CROP_QUESTION)
        self.assertIsNone(views.crop_question(in_citrus, ask.format('risk to citrus').replace('Polk', 'Citrus')))
        named = lambda text: [g['group'] for g in views._named_groups([{'group': g} for g in views._CROP_GROUPS], text)]
        self.assertEqual(named('expected loss for vegetables in Citrus County'), ['vegetable'])
        self.assertEqual(named('expected loss for non-citrus fruit in Lake County'), ['other_fruit'])
        self.assertEqual(named('expected loss for citrus in Citrus County'), ['citrus'])
        self.assertIsNone(views.crop_question(three, ask.format('risk tier')))                          # the tier is what is asked for
        self.assertIsNone(views.crop_question(three[:1], ask.format('crop risk')))                      # one hazard only
        two_counties = [self.view('Seminole', 'hurricane', 4.4, 'severe'), self.view('Volusia', 'hurricane', 7.31, 'severe')]
        self.assertIsNone(views.crop_question(two_counties, 'Which county faced the higher hurricane hazard?'))
        for word in ('hurricane', 'freeze', 'drought', 'highest', 'baseline', 'elevated', 'likely', 'severe'):      # the line states no result
            self.assertNotIn(word, views.CROP_QUESTION)


    def test_a_dry_heat_date_before_the_season_is_part_of_the_comparison(self):
        """2026-12-10 (user): the dry-heat index has two half-years, so a January date has an index and a tier of its own and takes part in
        the comparison by tier. The loss is that of the crop year: the April to September season has not started, so it is zero so far."""
        day = '2010-01-11'
        new = self.dry('Citrus', day, 1.5, 'elevated', 2010, 'not started', 0.0, 'baseline')
        frz = lambda tier: dict(self.view('Citrus', 'freeze', 7.0 if tier != 'baseline' else 0.0, tier, date=day, label='Fz', unit=' °C'), peak_tier=tier)
        hur = dict(self.view('Citrus', 'hurricane', 0.0, 'baseline', date=day), peak_tier='baseline')
        self.assertEqual(views.comparison([frz('severe'), new], 'highest'), ['**Freeze** has the highest risk tier for Citrus County on 2010-01-11 (severe). Others: drought elevated.'])
        self.assertEqual(views.comparison([frz('baseline'), new], 'highest'), ['**Drought** has the highest risk tier for Citrus County on 2010-01-11 (elevated). Others: freeze baseline.'])
        self.assertEqual(views.comparison([hur, frz('baseline'), dict(new, value=0.4, tier='baseline')], 'highest'),
                         ['All three hazards are at the baseline tier for Citrus County on 2010-01-11, so none stands above the others.'])
        self.assertEqual(views.comparison([new], 'highest'), [])
        ask = 'On January 11, 2010, what was the bigger danger to {} in Citrus County, the freeze or the drought?'
        self.assertEqual(views.crop_question([frz('severe'), new], ask.format('crops')), views.CROP_QUESTION)
        self.assertIsNone(views.crop_question([frz('severe')], ask.format('crops')))
        table = {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': 'freeze', 'county': 'Citrus', 'date': day, 'window_days': 30, 'groups': [{'group': 'citrus', 'expected': 0.2, 'probability': 0.6}]}
        tail = ' The April to September dry-heat season of 2010 has not started, so the expected dry-heat loss is 0.0% so far.'
        self.assertEqual(views.comparison([frz('severe'), new, table], 'highest', ask.format('oranges')),
                         ['Citrus County, citrus (the crop group that holds oranges): **freeze** has the only expected loss above the background level, **20.0%** of expected season value '
                          '(30 days to 2010-01-11).' + tail])
        self.assertEqual(views.comparison([frz('baseline'), new], 'highest', ask.format('oranges')),
                         ['Citrus County, citrus (the crop group that holds oranges): freeze stays at the baseline tier over its loss period, so it has no expected loss above the background level.' + tail])
        self.assertFalse(hasattr(views, 'OFF_SEASON'))


    def test_a_model_opening_must_agree_with_the_comparison_of_hazards(self):
        three = lambda a, b, c: [self.view('Polk', 'hurricane', 2.7, a), self.view('Polk', 'freeze', 0.0, b, label='Fz', unit=' °C'), self.view('Polk', 'drought', 1.2, c, label='Dz')]
        lead = {}; views.comparison(three('likely', 'baseline', 'elevated'), 'other', '', None, lead)
        self.assertEqual(lead, {('Polk', '2022-09-28'): 'hurricane'})
        self.assertTrue(views.opening_agrees('Hurricane has the highest hazard index, ahead of drought and freeze.', lead))
        self.assertFalse(views.opening_agrees('Drought with heat was the bigger concern than the hurricane.', lead))
        none = {}; views.comparison(three('baseline', 'baseline', 'baseline'), 'other', '', None, none)
        self.assertEqual(none, {('Polk', '2022-09-28'): None})
        self.assertFalse(views.opening_agrees('Drought with heat was the bigger concern than freeze, although both were in the baseline tier.', none))
        self.assertFalse(views.opening_agrees('Cold nights were the main threat.', none))
        self.assertTrue(views.opening_agrees('No. Neither one stood out on that date.', none))
        self.assertTrue(views.opening_agrees('Drought was the bigger concern.', {}))                      # the host compared no hazards
        table = {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': 'hurricane', 'county': 'Polk', 'date': '2022-09-28', 'window_days': 30, 'groups': []}
        ask = 'Which hazard was the main threat to strawberries in Polk County on September 28, 2022?'
        self.assertIsNone(views.crop_question(three('likely', 'baseline', 'baseline'), ask))             # strawberries are named: no closing question
        ask = ask.replace('strawberries', 'farms')
        self.assertEqual(views.crop_question(three('likely', 'baseline', 'baseline'), ask), views.CROP_QUESTION)
        self.assertIsNone(views.crop_question(three('likely', 'baseline', 'baseline') + [table], ask))   # the answer shows a loss table already


class OpeningLineTests(unittest.TestCase):
    def loss(self, groups):
        return {'tool': 'storm_assessment', 'metric': 'loss_by_group', 'hazard_type': 'freeze', 'county': 'Collier', 'date': '2015-03-07', 'groups': groups}

    def test_the_named_crop_group_is_stated_before_the_table(self):
        groups = [{'group': 'vegetable', 'expected': 0.2, 'probability': 0.45}, {'group': 'citrus', 'expected': 0.101, 'probability': 0.406},
                  {'group': 'grain_oilseed', 'expected': 0.03, 'probability': 0.2, 'not_modelled': True}]
        self.assertEqual(views.named_group_loss([self.loss(groups)], 'What is the expected freeze loss for citrus in Collier County on March 7, 2015?'),
                         ['Collier County, 2015-03-07, citrus: expected freeze loss **10.1%** of expected season value; probability of an insured loss **40.6%**.'])
        # the chance of a loss is asked for, so the probability comes first
        self.assertEqual(views.named_group_loss([self.loss(groups)], 'What is the chance of a freeze insurance claim for citrus in Collier County on March 7, 2015?', 'payout_probability'),
                         ['Collier County, 2015-03-07, citrus: probability of an insured loss **40.6%**; expected freeze loss **10.1%** of expected season value.'])
        self.assertIn('does not cover this crop group', views.named_group_loss([self.loss(groups)], 'Expected loss for grain and oilseed crops?')[0])
        self.assertEqual(views.named_group_loss([self.loss(groups)], 'Which crops lose most, citrus or vegetables?'), [])
        self.assertEqual(views.named_group_loss([self.loss(groups)], 'What crop losses are expected in Collier County?'), [])

    def test_one_crop_for_the_view_and_the_state_gives_two_lines(self):
        crop = {'canonical': 'Grazing Land'}
        pair = [{'metric': 'view_crop_acres', 'crop_filter': crop, 'value': 3228.627743}, {'metric': 'crop_acres', 'scope': 'Florida (statewide)', 'crop_filter': crop, 'value': 4117420.908736}]
        self.assertEqual(views.area_pair(pair), ['Current map view, Grazing Land: **3,228.628 mapped acres**.', 'Whole state, Grazing Land: **4,117,420.909 mapped acres**.'])
        self.assertEqual(views.area_pair(pair[:1]), [])
