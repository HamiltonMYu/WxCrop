# V. Comparison of three definitions of the RMA label: damaged area vs loss cost vs deductible-inverted d (2026-10-05)

Motivation: an external summary suggested borrowing the "damaged area" field of Lazin 2025 as an intermediate quantity closer to physical loss. First check what this field is in the Florida data.

## What the damaged area field is
The Cause of Loss `net determined quantity` (column name `damaged_quantity` in this repository), in rows with payments, equals the planted area of the unit exactly in 75% of rows, with a median ratio of 1.0 and a 90th percentile of 1.06. It records the **area of the insurance unit that filed the claim** and not the damaged part of the area within the unit. After summing by county × crop × month it therefore equals "the share of insured area that filed claims" (claim share), a breadth measure with no severity.

## Relation of the three labels on the same units (Florida 2004–2025, hurricane-type causes, 798 county × crop × storm months)
- The Spearman between claim share and loss cost is 0.948: almost the same information.
- Loss cost ÷ claim share (severity per claimed acre) has a median of 0.58, consistent with the deductible structure (above the deductible at 50–75% coverage, most of it is paid).

## Consistency with the NASS yield loss rate (citrus, 72 county × seasons with all three)
| Label | Spearman with NASS d_prod |
|---|---|
| claim share (damaged area definition) | 0.36 |
| loss cost (payment ÷ insured amount) | 0.47 |
| **deductible-inverted d** | **0.58** |

Result: the damaged area field is not severity. In Florida it is claim breadth. Its consistency with yield loss is the worst, loss cost is in the middle, and d inverted by mixing over coverage levels is the best. The label definition currently used by this project is better than both alternatives.
The only additional use of damaged area: as a breadth measure of "whether a claim is filed", it can be used to test the calibration of π in the zero-inflated model (predicted probability of exceeding the deductible vs actual claim share).
