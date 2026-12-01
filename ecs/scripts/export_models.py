# -*- coding: utf-8 -*-
"""根据 MySQL 表结构重新生成 ecs/core/orm.py。

用法：
    pip install pymysql sqlacodegen
    python ecs/scripts/export_models.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from ecs.core.db import URL


def export_models(run: bool = False) -> None:
    if not run:
        return
    output_path = PROJECT_ROOT / "ecs" / "core" / "orm.py"
    result = subprocess.run(
        [sys.executable, "-m", "sqlacodegen", URL],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr or "sqlacodegen 执行失败")
    output_path.write_text(result.stdout, encoding="utf-8")
    print(f"已生成: {output_path}")


if __name__ == "__main__":
    export_models(True)
