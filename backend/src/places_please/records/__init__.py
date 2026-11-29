"""Each feature's stored records: its models, where they live in the table, and its reads and writes.

A feature adds one file here, e.g. records/strike.py, and touches no shared file:

* its models subclass Model and set ENTITY and db_key(), so store.put/get/delete/query can handle them;
* a model kept under a show (PK SHOW#<showId>) also sets SHOW_PREFIX, and store.load_show then hands its
  records out with part.of(TheModel);
* the module docstring lists the rows it adds, the way keys.py lists the core ones.

load_all() imports every module here, so load_show knows every SHOW_PREFIX however the app was started.
"""

import importlib
import pkgutil
from functools import cache


@cache
def load_all() -> None:
    for info in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{info.name}")
