import asyncio
import json
import sys
from pathlib import Path
from typing import Any


class EvaluationRunner:
    """Run the existing evaluation pipeline once and expose its current status."""

    def __init__(
        self,
        script_path: Path,
        result_path: Path,
        expected_result_count: int | None = None,
    ):
        self.script_path = Path(script_path).resolve()
        self.result_path = Path(result_path).resolve()
        self.expected_result_count = expected_result_count
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._previous_result: bytes | None = None
        self._state: dict[str, Any] = {
            "status": "idle",
            "result_count": 0,
            "message": "尚未运行自动测评",
        }

    async def start(self) -> bool:
        async with self._lock:
            if self._task is not None and not self._task.done():
                return False

            self._previous_result = self.result_path.read_bytes() if self.result_path.exists() else None
            self._state = {
                "status": "starting",
                "result_count": 0,
                "message": "正在启动自动测评",
            }
            self._task = asyncio.create_task(self._run())
            return True

    def get_status(self) -> dict[str, Any]:
        return dict(self._state)

    async def _run(self) -> None:
        self._state["status"] = "running"
        self._state["message"] = "正在执行标准测试用例"
        output = ""

        try:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                str(self.script_path),
                cwd=str(self.script_path.parent),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await process.communicate()
            output = stdout.decode("utf-8", errors="replace") if stdout else ""

            if process.returncode != 0:
                raise RuntimeError(f"评测进程退出码为 {process.returncode}")

            results = json.loads(self.result_path.read_text(encoding="utf-8"))
            if not isinstance(results, list):
                raise ValueError("评测结果不是列表格式")
            if self.expected_result_count is not None and len(results) != self.expected_result_count:
                raise ValueError(
                    f"评测结果不完整：期望 {self.expected_result_count} 条，实际 {len(results)} 条"
                )

            self._state = {
                "status": "completed",
                "result_count": len(results),
                "message": f"自动测评完成，共生成 {len(results)} 条结果",
            }
        except Exception as exc:
            self._restore_previous_result()
            detail = output[-2000:].strip()
            message = f"自动测评失败：{exc}"
            if detail:
                message = f"{message}\n{detail}"
            self._state = {
                "status": "failed",
                "result_count": 0,
                "message": message,
            }

    def _restore_previous_result(self) -> None:
        if self._previous_result is None:
            if self.result_path.exists():
                self.result_path.unlink()
            return

        restore_path = self.result_path.with_suffix(f"{self.result_path.suffix}.restore")
        restore_path.write_bytes(self._previous_result)
        restore_path.replace(self.result_path)
