from dataclasses import replace
from datetime import date
from unittest import TestCase, main
from unittest.mock import patch
import json
import numpy as np
from rasterio.transform import from_origin
from Agents.On_Demand_Weather import RasterGrid, OnDemandWeatherService, FLORIDA_BBOX, WeatherDataError
from Agents.Weather_Counties import county_summary, bin_index, BIN_EDGES, display_value, display_bins, summarize_moments


def example(values):
    a = np.array(values, dtype='float32')
    affine = from_origin(0, a.shape[0]*1000, 1000, 1000)
    g = RasterGrid(a, affine, 'EPSG:5070', 'dimensionless', 'test', 'daily', ('a',), (), expected_source_samples=1)
    f = {'type':'Feature','geometry':{'type':'Polygon','coordinates':[]},'properties':{'NAME':'Example','COUNTY':'001'}}
    return g, ([f], np.ones(a.shape,dtype='uint16'),affine)


class CountyTests(TestCase):
    def test_zero_is_a_value_and_missing_is_not(self):
        g,d = example([[0,0],[0,0]])
        p=county_summary(g,'precip','2024-10-09',d)['features'][0]['properties']
        self.assertAlmostEqual(p['mean'],0)
        self.assertEqual(p['bin'],0)
        g=replace(g,values=np.full((2,2),np.nan,dtype='float32'))
        r=county_summary(g,'precip','2024-10-09',d)
        p=r['features'][0]['properties']
        self.assertIsNone(p['mean']);self.assertIsNone(p['bin'])
        self.assertAlmostEqual(p['coverage_fraction'],0)
        json.dumps(r,allow_nan=False)

    def test_missing_area_not_a_zero_and_coverage_gate(self):
        g,d=example([[1,3],[5,np.nan]])
        p=county_summary(g,'precip','2024-10-09',d)['features'][0]['properties']
        self.assertEqual(p['available_area_mean'],3)
        self.assertEqual(p['coverage_fraction'],.75)
        self.assertIsNone(p['mean'])
        self.assertIsNone(p['bin'])

    def test_ninety_five_percent_coverage_retains_mean(self):
        a=np.full((2,10),7,dtype='float32');a[0,0]=np.nan
        g,d=example(a)
        p=county_summary(g,'precip','2024-10-09',d)['features'][0]['properties']
        self.assertEqual(p['mean'],7)
        self.assertAlmostEqual(p['coverage_fraction'],.95)

    def test_partial_temporal_window_never_binned(self):
        g,d=example([[10,10]])
        g=replace(g,expected_source_samples=2)
        p=county_summary(g,'precip','2024-10-09',d)['features'][0]['properties']
        self.assertIsNone(p['mean']);self.assertIsNone(p['bin'])
        self.assertEqual(p['status'],'incomplete_time')

    def test_bins_are_fixed_lower_inclusive_with_open_top(self):
        e=BIN_EDGES['hindex']
        self.assertEqual([bin_index(x,e) for x in [0,.499,.5,1,2,4,8,1000]],[0,0,1,2,3,4,5,5])
        self.assertIsNone(bin_index(None,e))

    def test_all_display_scales_have_six_levels_and_exact_boundaries(self):
        for name, edges in BIN_EDGES.items():
            levels = list(range(1, len(edges) + 1))
            self.assertEqual([b['level'] for b in display_bins(edges)], levels)
            self.assertEqual([display_value(v, edges)['level'] for v in edges], levels)
            self.assertEqual(display_value(1e9, edges)['level'], len(edges))
            if name != 'tmin':   # temperature has no zero floor: 0 degC sits inside the scale
                self.assertEqual(display_value(0, edges)['level'], 1)
            for i, edge in enumerate(edges[1:], 1):
                self.assertEqual(display_value(np.nextafter(float(edge), -np.inf), edges)['level'], i)
            for missing in (None, np.nan, np.inf):
                self.assertIsNone(display_value(missing, edges)['level'])

    def test_weights_are_valid_area_not_count_of_valid_cells(self):
        means,cov,_=summarize_moments(np.array([[1.,9.]]),np.array([[.5,1.]]),np.ones((1,2),'uint16'),1)
        self.assertAlmostEqual(means[1],10/1.5)
        self.assertEqual(cov[1],.75)

    def test_county_and_drilldown_share_full_domain_fetch(self):
        g,_=example([[1,2]])
        class Provider:
            def __init__(self):self.calls=[]
            def fetch(self,day,bbox):self.calls.append((day,bbox));return g
            def catalog_entry(self):return {'source':'fake'}
        provider=Provider();s=OnDemandWeatherService({'wind':provider},renderer=lambda *a:{'metadata':{}})
        with patch('Agents.Weather_Counties.county_summary',return_value={'features':[]}):
            s.counties('wind','2024-10-09')
            s.overlay('wind','2024-10-09',(-82,27,-81,28))
        self.assertEqual(provider.calls,[(date(2024,10,9),FLORIDA_BBOX)])
        with self.assertRaises(WeatherDataError):s.counties('wind','bad')
        self.assertEqual(len(provider.calls),1)


if __name__=='__main__':main()
