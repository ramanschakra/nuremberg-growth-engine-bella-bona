"""Local cache: every web page and API reply is kept so reruns cost nothing."""
import json, sqlite3, time, pathlib, threading
ROOT = pathlib.Path(__file__).resolve().parent.parent
class Store:
    def __init__(self, path=None):
        path = path or ROOT / "data" / "cache.sqlite"
        pathlib.Path(path).parent.mkdir(exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False); self.lock = threading.Lock()
        self.db.execute("create table if not exists cache(k text primary key, v text, at real)"); self.db.commit()
    def get(self, k, max_age_days=30):
        with self.lock: r = self.db.execute("select v,at from cache where k=?", (k,)).fetchone()
        return json.loads(r[0]) if r and time.time() - r[1] < max_age_days * 86400 else None
    def items(self, prefix):
        with self.lock: return [(k, json.loads(v)) for k, v in self.db.execute("select k,v from cache where k like ?", (prefix + "%",))]
    def put(self, k, v):
        with self.lock:
            self.db.execute("insert or replace into cache values(?,?,?)", (k, json.dumps(v, ensure_ascii=False), time.time())); self.db.commit()
        return v
