# Source check of Florida hurricane agricultural losses before 2017 (2026-10-04, sub-agent survey)

**Result: the county-level loss reports of UF/IFAS FRED start with Irma 2017. The program (EIAP) states that it began collecting tropical-cyclone agricultural losses only after Irma. There are no county-level reports on the same basis for 2004–2016.**
The correct report directory page: https://fred.ifas.ufl.edu/extension/economic-impact-analysis-program/disaster-impact-analysis/agricultural-impacts/ . The hurricane entries are Irma, Michael, Sally, Ian, Idalia, Debby, Helene, Milton, consistent with the 8 storms already in the repository. The rumored Hodges/Mulkey "2004 hurricanes agricultural economic impact" report was not found in EDIS, FSHS, UFDC, AgEcon Search or FRED, and is treated as nonexistent.

## County-level dollar figures found for 2004–2016 (bases differ, usable only with a source flag)
| Storm | Source | County-level figures |
|---|---|---|
| Charley 2004 | NCEI Storm Events | Charlotte $150M, DeSoto $125M, Lee $10M (crops) |
| Frances / Jeanne 2004 | NCEI Storm Events | Palm Beach inland $70M+$30M, St. Lucie $47M, Martin $21M, Indian River $20M, Glades $20M, Brevard $4M+$8M |
| Katrina 2005 | FDACS press release / NCEI | Miami-Dade >$400M / $423M |
| Wilma 2005 | NWS Miami post-event report / NCEI | Miami-Dade crops $222M. Martin $21M, St. Lucie $23M, Indian River $22M. Hendry $300M (county commission minutes, unverified) |
| Matthew 2016 | FSU climate center | Putnam + St. Johns $1.6M |
| Hermine 2016, Fay 2008, Debby 2012 | None | No county-level or state-level agricultural dollar estimate found |

NCEI coverage depends on each NWS office: Wilma has no entry for Miami-Dade/Collier/Hendry/Palm Beach, and Charley has none for Hardee/Polk. So it is a scattered partial label and not a panel. This agrees with the September 28 conclusion to reject it as a unified label.

## Statewide or industry-level figures (scale check only)
2004 season: FDACS >$2 billion (nursery $530–600 million, citrus >$400 million, forestry >$150 million). Florida Senate analysis $2.1 billion. 2005 season: FDACS >$2 billion, nursery >$1 billion. FE675 (Hodges & Haydu 2006) environmental horticulture 2004+2005 combined $2.12 billion, with no county split.
Citrus: Albrigo et al. 2005 (FSHS 118) give regional/county percentage losses for the four 2004 hurricanes. The NASS 2004-05 Citrus Summary contains special post-disaster census acreage losses for DeSoto, Hardee, Indian River, Martin, Palm Beach and St. Lucie.

## Meaning for label expansion
The only systematic, same-basis, county-by-county outcome before 2017 is still NASS county-level citrus production (see `../nass_citrus_county_panel/`).
The scattered NCEI/FDACS/NWS county-level dollars suit only as external check points for the citrus production anomalies of the two seasons 2004 and 2005.
The file list and SHA-256 are in `sources/` (15 PDFs + 15 FDACS press-release texts). The FSA 2004 citrus disaster grading definition (≥75%, 50–74%, 35–49%, tree damage ≥15%) can serve as a reference basis for historical tier labels.
