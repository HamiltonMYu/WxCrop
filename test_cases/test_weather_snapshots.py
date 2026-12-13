"""Full-state snapshot caching, projection alignment, and independent source I/O."""
import base64
import io
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest import TestCase, main
from unittest.mock import patch
import numpy as np
from PIL import Image
from rasterio.transform import from_bounds
from Agents.On_Demand_Weather import FLORIDA_BBOX, OnDemandWeatherService, RasterGrid, render_overlay


def sample(key='wind'):
    return RasterGrid(np.ones((10,10),dtype='float32'),from_bounds(*FLORIDA_BBOX,10,10),
        'EPSG:4326','unit',key,'daily',('a',),(),expected_source_samples=1)


class Source:
    def __init__(self):self.calls=[]
    def fetch(self,day,bbox):self.calls.append((day,bbox));return sample()
    def catalog_entry(self):return {'source':'test'}


class SnapshotTests(TestCase):
    def test_snapshot_coalesces_and_reuses_county_grid(self):
        source=Source();s=OnDemandWeatherService({'wind':source})
        g=s._county_grid('wind',date(2024,10,9),fetch=True)
        with patch('Agents.On_Demand_Weather.render_overlay',return_value={'metadata':{}}) as render:
            with ThreadPoolExecutor(4) as pool:
                results=list(pool.map(lambda _:s.snapshot('wind','2024-10-09'),range(4)))
            self.assertEqual(render.call_count,1)
            self.assertTrue(all(r is results[0] for r in results))
        self.assertEqual(source.calls,[(date(2024,10,9),FLORIDA_BBOX)])

    def test_slow_other_source_does_not_block_warm_grid(self):
        entered=threading.Event();release=threading.Event()
        class Slow(Source):
            def fetch(self,*args):
                entered.set();release.wait(3);return sample()
        s=OnDemandWeatherService({'wind':Source(),'precip':Slow()})
        warm=s._county_grid('wind',date(2024,10,9),fetch=True)
        with ThreadPoolExecutor(2) as pool:
            cold=pool.submit(s._county_grid,'precip',date(2024,10,9),fetch=True)
            self.assertTrue(entered.wait(1))
            try:
                cached=pool.submit(s._county_grid,'wind',date(2024,10,9))
                self.assertIs(cached.result(timeout=.5),warm)
            finally:release.set()
            cold.result(timeout=3)

    def test_snapshot_geographic_boundary_matches_web_mercator_position(self):
        from rasterio.warp import transform
        # Northern half is in the display geometry; south is transparent.
        grid=sample()
        from dataclasses import replace
        grid=replace(grid,display_geometry={'type':'Polygon','coordinates':[[
            [-87.8,28],[-79.8,28],[-79.8,31.2],[-87.8,31.2],[-87.8,28]]]})
        result=render_overlay(grid,'hindex',FLORIDA_BBOX,image_width=1024,display_crs='EPSG:3857')
        rgba=np.array(Image.open(io.BytesIO(base64.b64decode(result['image_url'].split(',')[1]))))
        _,ys=transform('EPSG:4326','EPSG:3857',[0,0,0],[31.2,28,24.2])
        expected=(ys[0]-ys[1])/(ys[0]-ys[2])*rgba.shape[0]
        last=np.flatnonzero(rgba[:,rgba.shape[1]//2,3])[-1]
        self.assertLessEqual(abs(last-expected),1.5)
        self.assertEqual(result['metadata']['display_crs'],'EPSG:3857')
        self.assertEqual(result['metadata']['image_width'],1024)
        self.assertEqual(result['bounds'],[[24.2,-87.8],[31.2,-79.8]])


if __name__=='__main__':main()
