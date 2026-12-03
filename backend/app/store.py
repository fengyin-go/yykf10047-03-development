"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class _Transaction:
    """活跃写入事务：同一连接、按需加载各模块快照；提交时回写所有读过的模块。"""

    def __init__(self, db):
        self.db = db
        self._cache: dict[str, list[dict]] = {}

    def records(self, module):
        # 同一事务内必须返回同一个列表对象，内存里的改动才能在提交时回写。
        if module not in self._cache:
            self._cache[module] = Store.read(self.db, module)
        return self._cache[module]


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 事务内复用同一连接，避免同一请求重复加锁；模块快照按需加载。
        self._transaction: ContextVar[_Transaction | None] = ContextVar(
            "workbench_transaction", default=None)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def _write(self):
        """开一个写事务；嵌套调用直接复用外层事务。"""
        current = self._transaction.get()
        if current is not None:
            yield current
            return
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = _Transaction(db)
            token = self._transaction.set(current)
            try:
                yield current
                # 事务里读过的模块整体回写：跨模块钩子直接操作 rows() 也能落盘。
                for name, records in current._cache.items():
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(records, ensure_ascii=False), name),
                    )
                # 语句出错时 sqlite3 的上下文管理器不会自动回滚，显式回滚保证
                # 中断的回执/确认不会留下半截写入，原事项可以重新恢复。
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            finally:
                self._transaction.reset(token)

    @contextmanager
    def edit(self, module):
        """单模块写入；已在写入事务中时复用该事务与快照。"""
        with self._write() as current:
            yield current.records(module)

    @contextmanager
    def transaction(self, *modules):
        """跨模块写入：同时持有多个模块的快照，嵌套调用复用外层事务。"""
        with self._write() as current:
            for module in modules:
                current.records(module)
            yield current

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        current = self._transaction.get()
        if current is not None:
            return current.records(module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
