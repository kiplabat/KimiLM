"""SQLite store (one file in the data folder). Small, synchronous, guarded by a lock; JSON columns end in _json."""
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value_json TEXT);
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT DEFAULT '', folders_json TEXT DEFAULT '[]',
  default_model TEXT, default_harness TEXT, connectors_json TEXT DEFAULT '[]', memory_enabled INTEGER DEFAULT 1,
  archived INTEGER DEFAULT 0, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS chats (
  id TEXT PRIMARY KEY, project_id TEXT, title TEXT, model TEXT, harness TEXT, connectors_json TEXT DEFAULT '[]',
  folders_json TEXT DEFAULT '[]', thinking INTEGER DEFAULT 0, summary TEXT DEFAULT '', summary_upto TEXT,
  origin TEXT DEFAULT 'user', schedule_id TEXT, pinned INTEGER DEFAULT 0, archived INTEGER DEFAULT 0,
  learned_upto TEXT, created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS chats_project ON chats(project_id, updated);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT DEFAULT '', meta_json TEXT DEFAULT '{}',
  created TEXT);
CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, created);
CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY, scope TEXT NOT NULL, scope_id TEXT DEFAULT '', kind TEXT DEFAULT 'fact', text TEXT NOT NULL,
  source TEXT DEFAULT 'learned', chat_id TEXT, pinned INTEGER DEFAULT 0, uses INTEGER DEFAULT 0, created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS memories_scope ON memories(scope, scope_id);
CREATE TABLE IF NOT EXISTS models (
  id TEXT PRIMARY KEY, name TEXT, repo TEXT, files_json TEXT DEFAULT '[]', path TEXT, size INTEGER, sha256 TEXT,
  quant TEXT, meta_json TEXT DEFAULT '{}', settings_json TEXT DEFAULT '{}', bench_json TEXT DEFAULT '{}',
  added TEXT, last_used TEXT);
CREATE TABLE IF NOT EXISTS connectors (
  id TEXT PRIMARY KEY, name TEXT, transport TEXT, url TEXT, command TEXT, args_json TEXT DEFAULT '[]',
  env_json TEXT DEFAULT '{}', auth TEXT DEFAULT 'none', approval TEXT DEFAULT 'changes', enabled INTEGER DEFAULT 1,
  description TEXT DEFAULT '', tools_json TEXT DEFAULT '[]', created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT, title TEXT, status TEXT, chat_id TEXT, schedule_id TEXT, harness TEXT, model TEXT,
  payload_json TEXT DEFAULT '{}', result_json TEXT DEFAULT '{}', error TEXT, created TEXT, started TEXT, finished TEXT);
CREATE INDEX IF NOT EXISTS jobs_created ON jobs(created);
CREATE TABLE IF NOT EXISTS schedules (
  id TEXT PRIMARY KEY, name TEXT, enabled INTEGER DEFAULT 1, cron TEXT, prompt TEXT DEFAULT '', harness TEXT,
  model TEXT, project_id TEXT, inputs_json TEXT DEFAULT '{}', chat_mode TEXT DEFAULT 'new', chat_id TEXT,
  connectors_json TEXT DEFAULT '[]', auto_approve INTEGER DEFAULT 0, catch_up INTEGER DEFAULT 1,
  only_on_ac INTEGER DEFAULT 0, max_runs_per_day INTEGER DEFAULT 0, last_run TEXT, next_run TEXT,
  created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS skill_suggestions (
  id TEXT PRIMARY KEY, skill TEXT, suggestion TEXT, chat_id TEXT, status TEXT DEFAULT 'open', created TEXT);
CREATE TABLE IF NOT EXISTS plugin_state (
  id TEXT PRIMARY KEY, enabled INTEGER DEFAULT 1, settings_json TEXT DEFAULT '{}', setup_json TEXT DEFAULT '{}',
  updated TEXT);
CREATE TABLE IF NOT EXISTS item_state (
  kind TEXT, id TEXT, enabled INTEGER DEFAULT 1, PRIMARY KEY (kind, id));
CREATE TABLE IF NOT EXISTS downloads (
  id TEXT PRIMARY KEY, spec_json TEXT DEFAULT '{}', state TEXT, error TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS cloud_models (
  id TEXT PRIMARY KEY, provider TEXT NOT NULL, remote_id TEXT NOT NULL, name TEXT, enabled INTEGER DEFAULT 1,
  caps_json TEXT DEFAULT '{}', price_json TEXT DEFAULT '{}', settings_json TEXT DEFAULT '{}', added TEXT, last_used TEXT);
CREATE TABLE IF NOT EXISTS usage (
  id TEXT PRIMARY KEY, created TEXT, month TEXT, model_id TEXT, provider TEXT, chat_id TEXT, job_id TEXT, purpose TEXT,
  input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0, cost REAL DEFAULT 0, estimated INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS usage_month ON usage(month);
CREATE INDEX IF NOT EXISTS usage_chat ON usage(chat_id);
CREATE TABLE IF NOT EXISTS image_models (
  id TEXT PRIMARY KEY, kind TEXT, name TEXT, recipe TEXT DEFAULT '', provider TEXT DEFAULT '', remote_id TEXT DEFAULT '',
  files_json TEXT DEFAULT '{}', settings_json TEXT DEFAULT '{}', size INTEGER DEFAULT 0, licence TEXT DEFAULT '',
  added TEXT, last_used TEXT);
CREATE TABLE IF NOT EXISTS media (
  id TEXT PRIMARY KEY, kind TEXT, path TEXT, chat_id TEXT, prompt TEXT DEFAULT '', model TEXT, model_name TEXT,
  source TEXT, params_json TEXT DEFAULT '{}', created TEXT);
CREATE INDEX IF NOT EXISTS media_chat ON media(chat_id);
CREATE TABLE IF NOT EXISTS media_work (
  id TEXT PRIMARY KEY, kind TEXT, what TEXT, title TEXT, state TEXT, text TEXT DEFAULT '', error TEXT,
  request_json TEXT DEFAULT '{}', result_json TEXT DEFAULT '{}', job_id TEXT, created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS media_work_kind ON media_work(kind, created);
CREATE TABLE IF NOT EXISTS sound_models (
  id TEXT PRIMARY KEY, kind TEXT, role TEXT, family TEXT DEFAULT '', name TEXT, provider TEXT DEFAULT '',
  remote_id TEXT DEFAULT '', path TEXT DEFAULT '', settings_json TEXT DEFAULT '{}', size INTEGER DEFAULT 0,
  licence TEXT DEFAULT '', added TEXT, last_used TEXT);
CREATE TABLE IF NOT EXISTS voices (
  id TEXT PRIMARY KEY, name TEXT, ref_audio TEXT, ref_text TEXT DEFAULT '', consent_json TEXT DEFAULT '{}', created TEXT);
CREATE TABLE IF NOT EXISTS kb_docs (
  id TEXT PRIMARY KEY, project_id TEXT, name TEXT, path TEXT, size INTEGER DEFAULT 0, status TEXT, error TEXT,
  chunks INTEGER DEFAULT 0, chars INTEGER DEFAULT 0, added TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS kb_docs_project ON kb_docs(project_id);
CREATE TABLE IF NOT EXISTS kb_chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT, project_id TEXT, seq INTEGER, text TEXT, vec BLOB);
CREATE INDEX IF NOT EXISTS kb_chunks_doc ON kb_chunks(doc_id);
CREATE INDEX IF NOT EXISTS kb_chunks_project ON kb_chunks(project_id);
CREATE TABLE IF NOT EXISTS msg_vec (message_id TEXT PRIMARY KEY, chat_id TEXT, vec BLOB);
CREATE INDEX IF NOT EXISTS msg_vec_chat ON msg_vec(chat_id);
CREATE TABLE IF NOT EXISTS mem_vec (memory_id TEXT PRIMARY KEY, text TEXT, vec BLOB);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, chat_id TEXT, status TEXT, state_json TEXT DEFAULT '{}', resumes INTEGER DEFAULT 0,
  created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS runs_chat ON runs(chat_id);
CREATE TABLE IF NOT EXISTS eval_runs (
  id TEXT PRIMARY KEY, created TEXT, version TEXT, model TEXT, status TEXT, results_json TEXT DEFAULT '[]',
  summary_json TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS step_stats (
  key TEXT PRIMARY KEY, harness TEXT, model_id TEXT, runs INTEGER DEFAULT 0, ok INTEGER DEFAULT 0,
  calls REAL DEFAULT 0, fixed REAL DEFAULT 0, growth REAL DEFAULT 0, output REAL DEFAULT 0, seconds REAL DEFAULT 0,
  read_tps REAL DEFAULT 0, write_tps REAL DEFAULT 0, updated TEXT);
CREATE TABLE IF NOT EXISTS model_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, day TEXT, hour INTEGER, weekday INTEGER, model_id TEXT,
  online INTEGER DEFAULT 0, chat_id TEXT, job_id TEXT, purpose TEXT, harness TEXT, read_tokens INTEGER DEFAULT 0,
  cached_tokens INTEGER DEFAULT 0, written_tokens INTEGER DEFAULT 0, read_ms REAL DEFAULT 0, write_ms REAL DEFAULT 0,
  total_ms REAL DEFAULT 0, cost REAL DEFAULT 0, status TEXT DEFAULT 'ok', error TEXT, calls INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS media_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, day TEXT, what TEXT, model TEXT, online INTEGER DEFAULT 0, amount REAL DEFAULT 0,
  pieces INTEGER DEFAULT 1, worked REAL DEFAULT 0, cost REAL DEFAULT 0, status TEXT DEFAULT 'ok', error TEXT, chat_id TEXT, job_id TEXT);
CREATE INDEX IF NOT EXISTS media_calls_ts ON media_calls(ts);
CREATE TABLE IF NOT EXISTS work_energy (
  job_id TEXT PRIMARY KEY, kind TEXT, title TEXT, chat_id TEXT, status TEXT, ts REAL, day TEXT, seconds REAL, net_j REAL,
  model_j REAL, gross_j REAL, whole_j REAL, whole_scope TEXT, source TEXT, scope TEXT, samples INTEGER, temp_start REAL,
  temp_mean REAL, temp_max REAL, throttled_s REAL, fan_rpm REAL, ambient_c REAL, ambient_source TEXT);
CREATE INDEX IF NOT EXISTS work_energy_ts ON work_energy(ts);
CREATE TABLE IF NOT EXISTS trigger_events (
  id TEXT PRIMARY KEY, schedule_id TEXT, created TEXT, summary TEXT, data_json TEXT DEFAULT '{}', status TEXT,
  reason TEXT, job_id TEXT, chat_id TEXT, tries INTEGER DEFAULT 0, depth INTEGER DEFAULT 0, key TEXT, not_before TEXT,
  updated TEXT);
CREATE INDEX IF NOT EXISTS trigger_events_task ON trigger_events(schedule_id, status, created);
CREATE INDEX IF NOT EXISTS trigger_events_job ON trigger_events(job_id);
CREATE TABLE IF NOT EXISTS trigger_state (schedule_id TEXT PRIMARY KEY, state_json TEXT DEFAULT '{}', updated TEXT);
CREATE INDEX IF NOT EXISTS model_calls_ts ON model_calls(ts);
CREATE INDEX IF NOT EXISTS model_calls_chat ON model_calls(chat_id);
"""

# Full-text search (SQLite FTS5) over messages and knowledge passages, kept in step by triggers. If this SQLite has
# no FTS5, search falls back to LIKE (slower, no ranking).
FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS msg_fts USING fts5(content, content='messages', content_rowid='rowid',
  tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS msg_fts_ai AFTER INSERT ON messages BEGIN
  INSERT INTO msg_fts(rowid, content) VALUES (new.rowid, new.content); END;
CREATE TRIGGER IF NOT EXISTS msg_fts_ad AFTER DELETE ON messages BEGIN
  INSERT INTO msg_fts(msg_fts, rowid, content) VALUES ('delete', old.rowid, old.content); END;
CREATE TRIGGER IF NOT EXISTS msg_fts_au AFTER UPDATE OF content ON messages BEGIN
  INSERT INTO msg_fts(msg_fts, rowid, content) VALUES ('delete', old.rowid, old.content);
  INSERT INTO msg_fts(rowid, content) VALUES (new.rowid, new.content); END;
CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(text, content='kb_chunks', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS kb_fts_ai AFTER INSERT ON kb_chunks BEGIN
  INSERT INTO kb_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS kb_fts_ad AFTER DELETE ON kb_chunks BEGIN
  INSERT INTO kb_fts(kb_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
"""

# Columns added after the first release: (table, column, definition). Applied once, on start.
MIGRATIONS = [
    # 2.18.0: a voice from recordings keeps its takes, a note and its sample ({"takes", "note", "seconds", "sample"})
    ("voices", "detail_json", "TEXT DEFAULT '{}'"),
    ("chats", "settings_json", "TEXT DEFAULT '{}'"),        # per-chat limits (reply length, steps, time…)
    ("chats", "parent_chat_id", "TEXT"),                   # agents started by another chat (teams)
    ("chats", "agent_name", "TEXT"),
    ("projects", "notes", "TEXT DEFAULT ''"),               # living project notes (2.4.0)
    ("projects", "memory_mode", "TEXT DEFAULT 'shared'"),   # shared | isolated (2.4.0)
    # how steps of a harness fared on a model (2.8.0): judged = steps with a verdict, passed = accepted complete,
    # rounds = average rounds a step took
    ("step_stats", "judged", "INTEGER DEFAULT 0"),
    ("step_stats", "passed", "INTEGER DEFAULT 0"),
    ("step_stats", "rounds", "REAL DEFAULT 0"),
    ("eval_runs", "settings_json", "TEXT DEFAULT '{}'"),    # the settings an evaluation ran with (2.8.0)
    ("eval_runs", "tasks_json", "TEXT DEFAULT '[]'"),       # the tasks it was asked to run, to continue it (2.26.0)
    # 2.9.0: long-running tasks are saved like planned runs (kind = run | mission); a scheduled task keeps the
    # set-up its planner made (what kind of run, the team, the limits, what it may do without asking)
    ("runs", "kind", "TEXT DEFAULT 'run'"),
    ("schedules", "setup_json", "TEXT DEFAULT '{}'"),
    # 2.60.0: what a call took (energy.py): e_ net, g_ gross, in joules, while reading and while writing; e_whole_j the
    # whole computer; seconds of each; the resting watts and the share that net was made with; how it was measured
    *[("model_calls", c, "REAL") for c in ("e_read_j", "e_write_j", "g_read_j", "g_write_j", "e_whole_j", "e_read_s", "e_write_s",
                                           "e_rest_w", "e_share", "temp_start", "temp_mean", "temp_max", "throttled_s", "fan_rpm", "ambient_c")],
    *[("model_calls", c, "TEXT") for c in ("e_whole_scope", "e_source", "e_scope", "ambient_source")],
    ("model_calls", "e_samples", "INTEGER"), ("model_calls", "e_alone", "INTEGER"),
    # 2.58.0: a task that starts when something happens instead of at a time (triggers.py)
    ("schedules", "trigger_json", "TEXT DEFAULT '{}'"),
    # 2.10.0: connectors as other apps describe MCP servers: type (stdio | http | sse), the names of custom
    # headers (values are in the credential store, like env values now), a working folder, and what the server
    # said about itself when it was last connected (name, version, protocol revision, capabilities)
    ("connectors", "type", "TEXT DEFAULT ''"),
    ("connectors", "headers_json", "TEXT DEFAULT '{}'"),
    ("connectors", "cwd", "TEXT DEFAULT ''"),
    ("connectors", "info_json", "TEXT DEFAULT '{}'"),
]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")  # ms: keeps message order exact


def after(stamp):
    """The time now, and at least a millisecond after `stamp` (a stored time, or None): for what must come after it."""
    t = datetime.now(timezone.utc)
    if stamp:
        t = max(t, datetime.fromisoformat(stamp) + timedelta(milliseconds=1))
    return t.isoformat(timespec="milliseconds")


def new_id(prefix=""):
    return prefix + uuid.uuid4().hex[:16]


class DB:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)
            for table, column, definition in MIGRATIONS:
                have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if column not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            self.fts = self._setup_fts()

    def _setup_fts(self):
        try:
            new = not self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='msg_fts'").fetchone()
            self.conn.executescript(FTS_SCHEMA)
            if new:     # index what is already there (chats from before 2.4.0)
                self.conn.execute("INSERT INTO msg_fts(msg_fts) VALUES ('rebuild')")
                self.conn.execute("INSERT INTO kb_fts(kb_fts) VALUES ('rebuild')")
            return True
        except sqlite3.OperationalError:
            return False

    @staticmethod
    def _row(row):
        out = {}
        for key in row.keys():
            value = row[key]
            if key.endswith("_json"):
                out[key[:-5]] = json.loads(value) if value else None
            else:
                out[key] = value
        return out

    @staticmethod
    def _params(values):
        cols, params = [], []
        for key, value in values.items():
            if isinstance(value, (dict, list)) or (key.endswith("_json")):
                key = key if key.endswith("_json") else key + "_json"
                value = json.dumps(value, ensure_ascii=False, default=str)
            cols.append(key)
            params.append(value)
        return cols, params

    def all(self, sql, params=()):
        with self.lock:
            return [self._row(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql, params=()):
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
        return self._row(row) if row else None

    def run(self, sql, params=()):
        with self.lock:
            return self.conn.execute(sql, params)

    def insert(self, table, values):
        cols, params = self._params(values)
        with self.lock:
            self.conn.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", params)
        return values.get("id")

    def update(self, table, row_id, values, key="id"):
        if not values:
            return
        cols, params = self._params(values)
        with self.lock:
            self.conn.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE {key}=?", [*params, row_id])

    def get(self, table, row_id, key="id"):
        return self.one(f"SELECT * FROM {table} WHERE {key}=?", (row_id,))

    def delete(self, table, row_id, key="id"):
        with self.lock:
            self.conn.execute(f"DELETE FROM {table} WHERE {key}=?", (row_id,))

    # settings ------------------------------------------------------------
    def setting(self, key, default=None):
        row = self.one("SELECT value_json FROM settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key, value):
        with self.lock:
            self.conn.execute("INSERT INTO settings(key, value_json) VALUES(?, ?) "
                              "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                              (key, json.dumps(value, ensure_ascii=False)))

    def item_enabled(self, kind, item_id, default=True):
        row = self.one("SELECT enabled FROM item_state WHERE kind=? AND id=?", (kind, item_id))
        return bool(row["enabled"]) if row else default

    def set_item_enabled(self, kind, item_id, enabled):
        with self.lock:
            self.conn.execute("INSERT INTO item_state(kind, id, enabled) VALUES(?,?,?) "
                              "ON CONFLICT(kind, id) DO UPDATE SET enabled=excluded.enabled",
                              (kind, item_id, int(bool(enabled))))
