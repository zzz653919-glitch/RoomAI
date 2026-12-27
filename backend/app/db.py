import os, sqlite3, uuid, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = pathlib.Path(os.getenv("DATA_DIR", ROOT / "data"))
UPLOADS = DATA / "uploads"

def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

def new_id() -> str:
    return uuid.uuid4().hex

def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DATA / "interia.db", timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def q(sql: str, *args) -> list[dict]:
    c = connect()
    try:
        with c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()

def one(sql: str, *args) -> dict | None:
    rows = q(sql, *args)
    return rows[0] if rows else None

def init() -> None:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    c = connect()
    for f in sorted((ROOT / "migrations").glob("*.sql")):
        c.executescript(f.read_text())
    c.close()
