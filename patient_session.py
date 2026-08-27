WELCOME_MESSAGE = (
    "您好！我是 AI 智能导诊台。您可以描述症状、咨询挂哪个科室、查询或取消预约，"
    "也可以让我协助挂号。请问今天有什么可以帮您的？"
)


def begin_patient_session(session_state, user):
    """登录后开启新的页面会话，不回显数据库中的历史消息。"""
    session_state["user"] = user
    session_state["messages"] = [
        {"role": "assistant", "content": WELCOME_MESSAGE}
    ]
