"""The committed crosswalks plus small `cps_occ1990dd.csv` and `occ1990dd_group.csv`,
so that tests of the production YAML do not need the built tables, which git ignores
(D-121)."""

import shutil
import tempfile
from pathlib import Path

_REAL = Path(__file__).parents[1] / "config" / "cleaning" / "crosswalks"
_BUILT = {"cps_occ1990dd.csv", "occ1990dd_group.csv"}

# Code 0 has no occupation; code 1 maps to 4.
OCCUPATION_TABLE = """start_year,end_year,code,occ1990dd,route,ambiguous_routes
1968,2025,0,,dorn,
1968,2025,1,4,dorn,false
"""

GROUP_TABLE = """start_year,end_year,occ1990dd,occ_group
1968,2025,4,1
"""

_dir = tempfile.TemporaryDirectory()
CROSSWALKS = Path(_dir.name)
for _path in _REAL.glob("*.csv"):
    if _path.name not in _BUILT:
        shutil.copy(_path, CROSSWALKS)
(CROSSWALKS / "cps_occ1990dd.csv").write_text(OCCUPATION_TABLE)
(CROSSWALKS / "occ1990dd_group.csv").write_text(GROUP_TABLE)
