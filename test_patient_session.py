import unittest


class PatientSessionTest(unittest.TestCase):
    def test_login_starts_with_only_one_welcome_message(self):
        from patient_session import WELCOME_MESSAGE, begin_patient_session

        state = {
            "user": None,
            "messages": [
                {"role": "user", "content": "取消"},
                {"role": "assistant", "content": "已为您取消预约"},
            ],
        }
        user = {
            "name": "Alice Johnson",
            "email": "alice@example.com",
            "phone": "13800138001",
        }

        begin_patient_session(state, user)

        self.assertEqual(state["user"], user)
        self.assertEqual(
            state["messages"],
            [{"role": "assistant", "content": WELCOME_MESSAGE}],
        )
        self.assertNotIn("已为您取消预约", str(state["messages"]))


if __name__ == "__main__":
    unittest.main()
