import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from AI_customer_service_robot.evaluation_runner import EvaluationRunner


class EvaluationRunnerTest(unittest.IsolatedAsyncioTestCase):
    async def wait_until_finished(self, runner: EvaluationRunner) -> dict:
        for _ in range(100):
            status = runner.get_status()
            if status["status"] in {"completed", "failed"}:
                return status
            await asyncio.sleep(0.02)
        self.fail("evaluation runner did not finish in time")

    async def test_runs_script_and_reports_generated_case_count(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            result_path = project_dir / "evaluation_results.json"
            script_path = project_dir / "fake_eval.py"
            script_path.write_text(
                "import json, pathlib\n"
                "pathlib.Path('evaluation_results.json').write_text("
                "json.dumps([{'id': 'T001'}, {'id': 'T002'}]), encoding='utf-8')\n",
                encoding="utf-8",
            )
            runner = EvaluationRunner(script_path=script_path, result_path=result_path)

            started = await runner.start()
            status = await self.wait_until_finished(runner)

            self.assertTrue(started)
            self.assertEqual(status["status"], "completed")
            self.assertEqual(status["result_count"], 2)
            self.assertEqual(json.loads(result_path.read_text(encoding="utf-8"))[1]["id"], "T002")

    async def test_rejects_a_second_start_while_evaluation_is_running(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            result_path = project_dir / "evaluation_results.json"
            script_path = project_dir / "slow_eval.py"
            script_path.write_text(
                "import json, pathlib, time\n"
                "time.sleep(0.2)\n"
                "pathlib.Path('evaluation_results.json').write_text(json.dumps([]), encoding='utf-8')\n",
                encoding="utf-8",
            )
            runner = EvaluationRunner(script_path=script_path, result_path=result_path)

            first_started = await runner.start()
            second_started = await runner.start()
            await self.wait_until_finished(runner)

            self.assertTrue(first_started)
            self.assertFalse(second_started)

    async def test_restores_previous_report_when_process_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            result_path = project_dir / "evaluation_results.json"
            result_path.write_text(json.dumps([{"id": "OLD"}]), encoding="utf-8")
            script_path = project_dir / "failed_eval.py"
            script_path.write_text(
                "import json, pathlib, sys\n"
                "pathlib.Path('evaluation_results.json').write_text("
                "json.dumps([{'id': 'PARTIAL'}]), encoding='utf-8')\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )
            runner = EvaluationRunner(script_path=script_path, result_path=result_path)

            await runner.start()
            status = await self.wait_until_finished(runner)

            self.assertEqual(status["status"], "failed")
            self.assertEqual(json.loads(result_path.read_text(encoding="utf-8")), [{"id": "OLD"}])

    async def test_rejects_incomplete_report_and_keeps_previous_results(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            result_path = project_dir / "evaluation_results.json"
            result_path.write_text(json.dumps([{"id": "OLD"}]), encoding="utf-8")
            script_path = project_dir / "incomplete_eval.py"
            script_path.write_text(
                "import json, pathlib\n"
                "pathlib.Path('evaluation_results.json').write_text("
                "json.dumps([{'id': 'T001'}]), encoding='utf-8')\n",
                encoding="utf-8",
            )
            runner = EvaluationRunner(
                script_path=script_path,
                result_path=result_path,
                expected_result_count=2,
            )

            await runner.start()
            status = await self.wait_until_finished(runner)

            self.assertEqual(status["status"], "failed")
            self.assertEqual(json.loads(result_path.read_text(encoding="utf-8")), [{"id": "OLD"}])


if __name__ == "__main__":
    unittest.main()
