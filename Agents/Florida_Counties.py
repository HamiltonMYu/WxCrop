"""Florida counties: map centre and zoom level for the chat's zoom_to_county action."""
from __future__ import annotations

import difflib
from typing import Tuple

FL_COUNTIES = {
    "alachua":(29.67,-82.33,9),"baker":(30.33,-82.29,10),"bay":(30.24,-85.62,9),
    "bradford":(29.95,-82.17,10),"brevard":(28.26,-80.72,9),"broward":(26.15,-80.45,9),
    "calhoun":(30.41,-85.20,10),"charlotte":(26.94,-81.98,10),"citrus":(28.84,-82.47,10),
    "clay":(30.00,-81.85,10),"collier":(26.04,-81.40,9),"columbia":(30.22,-82.62,10),
    "desoto":(27.18,-81.83,10),"dixie":(29.58,-83.13,10),"duval":(30.35,-81.66,9),
    "escambia":(30.63,-87.34,9),"flagler":(29.37,-81.20,10),"franklin":(29.81,-84.88,10),
    "gadsden":(30.57,-84.61,10),"gilchrist":(29.72,-82.80,10),"glades":(26.96,-81.19,10),
    "gulf":(29.92,-85.20,10),"hamilton":(30.49,-83.00,10),"hardee":(27.50,-81.82,10),
    "hendry":(26.61,-81.20,10),"hernando":(28.56,-82.47,10),"highlands":(27.34,-81.34,9),
    "hillsborough":(27.90,-82.35,9),"holmes":(30.87,-85.82,10),"indian river":(27.71,-80.57,10),
    "jackson":(30.70,-85.22,9),"jefferson":(30.42,-83.89,10),"lafayette":(29.99,-83.18,10),
    "lake":(28.76,-81.71,9),"lee":(26.56,-81.86,9),"leon":(30.45,-84.26,9),
    "levy":(29.26,-82.79,9),"liberty":(30.23,-84.89,10),"madison":(30.46,-83.47,10),
    "manatee":(27.48,-82.40,9),"marion":(29.21,-82.05,9),"martin":(27.09,-80.37,10),
    "miami-dade":(25.55,-80.42,9),"monroe":(24.70,-81.50,8),"nassau":(30.61,-81.77,10),
    "okaloosa":(30.65,-86.61,9),"okeechobee":(27.36,-80.88,10),"orange":(28.51,-81.33,9),
    "osceola":(27.96,-81.04,9),"palm beach":(26.71,-80.39,9),"pasco":(28.29,-82.40,9),
    "pinellas":(27.88,-82.74,10),"polk":(27.95,-81.67,9),"putnam":(29.63,-81.70,10),
    "santa rosa":(30.69,-87.03,9),"sarasota":(27.18,-82.42,9),"seminole":(28.72,-81.21,10),
    "st. johns":(29.95,-81.45,10),"st. lucie":(27.35,-80.40,10),"sumter":(28.72,-82.09,10),
    "suwannee":(30.19,-82.99,10),"taylor":(30.05,-83.62,10),"union":(30.05,-82.38,10),
    "volusia":(29.03,-81.16,9),"wakulla":(30.10,-84.37,10),"walton":(30.62,-86.17,9),
    "washington":(30.61,-85.67,10),
}


def find_county(name: str) -> Tuple[str, Tuple[float, float, int]]:
    """(canonical lower-case name, (lat, lon, zoom)) for a county name, with or without the word 'County'."""
    key = name.lower().strip()
    if key.endswith(" county"):
        key = key[:-len(" county")].strip()
    if key in FL_COUNTIES:
        return key, FL_COUNTIES[key]
    matches = difflib.get_close_matches(key, FL_COUNTIES.keys(), n=1, cutoff=0.5)
    if matches:
        return matches[0], FL_COUNTIES[matches[0]]
    raise ValueError(f"County not found: {name!r}.")
