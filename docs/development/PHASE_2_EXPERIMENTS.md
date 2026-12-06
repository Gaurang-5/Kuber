# Phase 2 experiments

Run: 6 Dec 2026 (IST), `.venv-kuber`, `.venv-kuber/bin/python -m kuber.orchestration.experiments`.  
The scheduler cache was cleared first so the initial demo run was not already a hit. Source dataset objects were left in place. Guarded hashes of the baseline JSON, release JSON, response table, baseline metrics, raw WTI, and French zip matched before and after.

## A. Financial demo, cold scheduler

Status `success`. 5 nodes. Edges `etf_returns → financial_report` and `macro_changes → financial_report`.

Order: `etf_returns`, `french_factors`, `legacy_response_check`, `macro_changes`, `financial_report`.

| Task                  | Status  | Seconds |
| --------------------- | ------- | ------: |
| etf_returns           | SUCCESS |  0.0203 |
| french_factors        | SUCCESS |  0.0393 |
| legacy_response_check | SUCCESS |  0.0058 |
| macro_changes         | SUCCESS |  0.0330 |
| financial_report      | SUCCESS |  0.0015 |

Total 0.111 seconds. 5 new objects. 1,273 bytes written.

## B. Identical repeat

All five tasks `CACHED`. Output hashes matched the initial run. Elapsed 0.00591 seconds. Extra verification of those blobs 0.000270 seconds. New objects 0.

Speedup `0.11066 / 0.00591 = 18.7`. Required tasks 5, executed on the repeat 0, recomputation avoided `100 * (5 - 0) / 5 = 100` percent.

## C. Synthetic FRED change

Isolated platform. Original files were not edited. After a new FRED version, `fred_branch` and `report` were `SUCCESS` and `french_branch` was `CACHED`. The French normalized hash did not change. Version 1 of the fixture still reads `2020-04-20,-36.98`.

## D. Cycle

Rejected. Diagnostic: `extract → normalize → features → extract`. Tasks executed 0. Runs recorded 0. Objects 0.

## E. Failure and recovery

Policy `continue_independent`. Failed task `FAILED`. Child `BLOCKED` and not called. Independent task `SUCCESS`. Objects after the failure: 1. After the corrected run: 3, status `success`.

## F. Corrupt cache

Second status `FAILED`. Not reused. Error: object `7117fff2d0fd294462b3c802b7cb8753579f23f3946b99cf55f38e873f013f10` is corrupt and the bytes hash to `d121be3103007b41edf96f8262925f8c7d61894afe9a041843b631f69445bc57`. The store did not replace the object.

## G. Synthetic graphs

Median of 5. Density is edges per node. No task function ran.

|  Nodes |  Edges | Density | Construction s | Topo sort s | Descendant walk s |
| -----: | -----: | ------: | -------------: | ----------: | ----------------: |
|    100 |    108 |    1.08 |       0.000387 |     2.39e-5 |           1.26e-5 |
|  1,000 |  1,098 |   1.098 |         0.0105 |     2.46e-4 |           1.33e-4 |
| 10,000 | 10,998 |  1.0998 |          0.764 |     0.00261 |           0.00160 |

Construction grew faster than the node count. This measurement does not show linear construction cost. Sort and the descendant walk grew much more slowly than construction, and closer to the node ratio, but five medians are not a proof of linear scaling.

## H. Full versus incremental

Same demo and machine as A and B. Full 0.111 seconds, incremental 0.00591 seconds, verification 0.000270 seconds, tasks avoided 5 of 5, bytes written on the repeat 0, speedup 18.7, avoided 100 percent.
