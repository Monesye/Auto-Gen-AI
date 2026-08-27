import ast
import unittest
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent


def _read(name: str) -> str:
    return (PROJECT_ROOT / name).read_text(encoding="utf-8")


class HospitalAgentStructureTest(unittest.TestCase):
    def test_hospital_agent_topics_are_declared(self):
        topics = _read("topics.py")

        self.assertIn('triage_agent_topic_type = "TriageAgent"', topics)
        self.assertIn('initial_triage_agent_topic_type = "InitialTriageAgent"', topics)
        self.assertIn('guidance_agent_topic_type = "GuidanceAgent"', topics)
        self.assertIn('registration_agent_topic_type = "RegistrationAgent"', topics)

    def test_delegate_tools_support_triage_control_loop(self):
        delegate_tools = _read("tools_delegate.py")

        self.assertIn("transfer_to_initial_triage_agent", delegate_tools)
        self.assertIn("transfer_to_guidance_agent", delegate_tools)
        self.assertIn("transfer_to_registration_agent", delegate_tools)
        self.assertIn("transfer_back_to_triage", delegate_tools)

    def test_main_registers_hospital_specialist_agents_with_return_to_triage(self):
        tree = ast.parse(_read("main.py"))
        source = _read("main.py")

        registered_types = {
            node.value.id
            for node in ast.walk(tree)
            if isinstance(node, ast.keyword)
            and node.arg == "type"
            and isinstance(node.value, ast.Name)
        }

        self.assertIn("triage_agent_topic_type", registered_types)
        self.assertIn("initial_triage_agent_topic_type", registered_types)
        self.assertIn("guidance_agent_topic_type", registered_types)
        self.assertIn("registration_agent_topic_type", registered_types)

        for marker in (
            "InitialTriageAgent",
            "GuidanceAgent",
            "RegistrationAgent",
        ):
            self.assertIn(marker, source)
        self.assertGreaterEqual(source.count("transfer_back_to_triage_tool"), 3)
        self.assertIn("自然语言医生名", source)
        self.assertIn("先调用 `transfer_to_guidance_agent`", source)
        self.assertIn("缺少 doctor_id", source)

    def test_main_uses_hospital_tool_names_directly(self):
        source = _read("main.py")

        for marker in (
            "search_departments_tool",
            "list_departments_tool",
            "recommend_doctors_tool",
            "book_appointment_tool",
            "look_up_appointment_tool",
            "cancel_appointment_tool",
        ):
            self.assertIn(marker, source)

        for legacy_marker in (
            "search_product_tool",
            "list_products_tool",
            "execute_order_tool",
            "look_up_item_tool",
            "execute_refund_tool",
            "execute_replacement_tool",
            "execute_repair_tool",
        ):
            self.assertNotIn(legacy_marker, source)

    def test_patient_ui_is_branded_as_hospital_guidance(self):
        source = _read("streamlit_app.py")

        self.assertIn("AI 智能导诊台", source)
        self.assertIn("描述症状", source)
        self.assertIn("挂哪个科", source)
        self.assertNotIn("AI 智能客服系统", source)
        self.assertNotIn("帮我查一下我的订单", source)

    def test_admin_supports_manual_appointment_cancellation(self):
        main_source = _read("main.py")
        admin_source = _read("streamlit_admin.py")
        models_source = _read("models.py")

        self.assertIn("AdminCancelAppointmentRequest", models_source)
        self.assertIn('@app.post("/api/admin/cancel-appointment")', main_source)
        self.assertIn("cancel_appointment(", main_source)
        self.assertIn("/api/admin/cancel-appointment", admin_source)
        self.assertIn("手动取消预约", admin_source)

    def test_admin_uses_native_appointment_model_without_order_compatibility(self):
        main_source = _read("main.py")
        admin_source = _read("streamlit_admin.py")
        tools_source = _read("tools.py")
        sql_source = _read("SQL_Queries.sql")

        self.assertIn('@app.get("/api/admin/appointments")', main_source)
        self.assertIn('@app.get("/api/admin/appointments/{appointment_id}")', main_source)
        self.assertIn("FROM appointments a", main_source)
        self.assertIn("/api/admin/appointments", admin_source)

        for source in (main_source, admin_source, tools_source):
            self.assertNotIn("/api/admin/orders", source)
            self.assertNotIn("FROM orders", source)
            self.assertNotIn("JOIN products", source)
            self.assertNotIn("order_items", source)
            self.assertNotIn("INSERT INTO orders", source)
            self.assertNotIn("INSERT INTO order_items", source)
            self.assertNotIn("UPDATE orders", source)

        for marker in (
            "CREATE TABLE products",
            "CREATE TABLE orders",
            "CREATE TABLE order_items",
            "INSERT INTO products",
            "INSERT INTO orders",
            "INSERT INTO order_items",
        ):
            self.assertNotIn(marker, sql_source)

    def test_admin_appointment_table_uses_renamed_created_time_column(self):
        tree = ast.parse(_read("streamlit_admin.py"))
        display_assignment = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "df_display" for target in node.targets)
        )
        fixture = pd.DataFrame([{
            "appointment_number": "APT-TEST-001",
            "patient_name": "Test Patient",
            "department_name": "Orthopedics",
            "doctor_name": "Test Doctor",
            "schedule_date": "2026-08-22",
            "time_slot": "Morning",
            "status": "Booked",
            "created_at": "2026-08-22T10:00:00",
            "appointment_id": 1,
        }])

        expression = compile(
            ast.fix_missing_locations(ast.Expression(display_assignment.value)),
            filename="streamlit_admin.py",
            mode="eval",
        )
        displayed = eval(expression, {}, {"df_appointments": fixture})

        self.assertEqual(
            list(displayed.columns),
            ["预约号", "患者名称", "科室", "医生", "就诊日期", "时间段", "预约状态", "创建时间", "appointment_id"],
        )

    def test_admin_does_not_expose_review_workflow(self):
        main_source = _read("main.py")
        admin_source = _read("streamlit_admin.py")

        for marker in (
            "pending-replacements",
            "pending-repairs",
            "pending-refunds",
            "approve-replacement",
            "approve-repair",
            "complete-repair",
            "approve-refund",
            "process_approval",
            "人工改约审核",
            "人工退号审核",
            "人工复诊/处置审核",
        ):
            self.assertNotIn(marker, main_source)
            self.assertNotIn(marker, admin_source)

    def test_eval_pipeline_preserves_route_accuracy_metric(self):
        eval_pipeline = _read("eval_pipeline.py")

        self.assertIn("expected_route", eval_pipeline)
        self.assertIn("route_match", eval_pipeline)
        self.assertIn("invoked_agents", eval_pipeline)


if __name__ == "__main__":
    unittest.main()
