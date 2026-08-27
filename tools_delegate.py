from autogen_core.tools import FunctionTool
from topics import (
    guidance_agent_topic_type,
    initial_triage_agent_topic_type,
    registration_agent_topic_type,
    triage_agent_topic_type,
)
#智能体链接其实就是返回频道名
#定义四个方法把对话交给谁
def transfer_to_initial_triage_agent() -> str:
    return initial_triage_agent_topic_type


def transfer_to_guidance_agent() -> str:
    return guidance_agent_topic_type


def transfer_to_registration_agent() -> str:
    return registration_agent_topic_type


def transfer_back_to_triage() -> str:
    return triage_agent_topic_type

#用sdk提供的类把方法和简介包装一下
transfer_to_initial_triage_agent_tool = FunctionTool(
    transfer_to_initial_triage_agent,
    description="Use when the patient cannot describe symptoms clearly and needs guided symptom questioning.",
)
transfer_to_guidance_agent_tool = FunctionTool(
    transfer_to_guidance_agent,
    description="Use when symptoms are clear enough to recommend a hospital department, location, or doctor.",
)
transfer_to_registration_agent_tool = FunctionTool(
    transfer_to_registration_agent,
    description="Use for appointment booking, cancellation, or appointment lookup.",
)
transfer_back_to_triage_tool = FunctionTool(
    transfer_back_to_triage,
    description="Call this if the user brings up a task outside of your role so TriageAgent can choose the next agent.",
)
