"""Shared by Build 3: settings, folders and a spending limit of its own. Product facts are read from Build 2, never copied."""
import pathlib, yaml
from outreach import common as b2
from outreach.common import SpendLimit, env, load, now, save  # noqa: F401  same helpers, same behaviour

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
DATA, OUT = ROOT / "data" / "creative", ROOT / "output" / "creatives"
SETTINGS = yaml.safe_load((HERE / "settings.yaml").read_text())
FACTS, FACT_NUMBERS, NEVER = b2.SETTINGS["product_facts"], b2.SETTINGS["allowed_numbers"], b2.SETTINGS["never"]


class Ledger(b2.Ledger):
    """Build 3's own money box: the worst case of a call is set aside before the call, then corrected to the real cost."""

    def __init__(self, path=None, limit=None):
        super().__init__(path or DATA / "spend.json", SETTINGS["spend"]["limit_usd"] if limit is None else limit); self.ad = None

    def reserve(self, key, usd, what):
        try: super().reserve(key, usd, what)
        except SpendLimit as e: raise SpendLimit(str(e).replace("Build 2", "Build 3")) from None
        if self.ad:                     # "batch/ad": several runs share one money box, so each entry says which ad it was for
            with self._open() as d: d["entries"][key]["ad"] = self.ad

    def cost(self, ad): return round(sum(e["usd"] for e in self.entries().values() if e.get("ad") == ad), 6)

    def entries(self): return load(self.path, {"entries": {}})["entries"]
