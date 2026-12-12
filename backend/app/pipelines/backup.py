"""Create or restore a verified SQLite copy without overwriting an existing database."""

import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from app.core.config import settings
from sqlalchemy.engine import make_url


def copy_database(source: Path, destination: Path) -> str:
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if not source.is_file():
        raise ValueError("备份源必须为 SQLite 文件")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=10)) as original,
            closing(sqlite3.connect(destination, timeout=10)) as copy,
        ):
            original.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite 完整性检查失败")
            if copy.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("SQLite 外键检查失败")
            revision = copy.execute("SELECT version_num FROM alembic_version").fetchone()
            if not revision:
                raise ValueError("备份中缺少数据库迁移版本")
        return revision[0]
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source", type=Path, help="默认使用当前 SQLite；可指定备份文件来恢复")
    args = parser.parse_args()
    url = make_url(settings().db_url)
    if args.source is None and (url.get_backend_name() != "sqlite" or not url.database):
        parser.error("当前备份命令仅支持文件型 SQLite")
    revision = copy_database(args.source or Path(url.database), args.destination)
    print(f"{args.destination} SQLite revision {revision}")


if __name__ == "__main__":
    main()
