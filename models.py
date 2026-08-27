from typing import List
from autogen_core.models import LLMMessage
from pydantic import BaseModel

class UserTask(BaseModel):
    context: List[LLMMessage]

class AgentResponse(BaseModel):
    reply_to_topic_type: str
    context: List[LLMMessage]

# 以下是之前在 main.py 中或者新增的请求体模型，现已统一迁移至此
class ClearRequest(BaseModel):
    email: str
    phone: str

class LoginRequest(BaseModel):
    email: str
    password: str

class RegisterRequest(BaseModel):
    name: str
    email: str
    phone: str
    password: str

class AdminCancelAppointmentRequest(BaseModel):
    appointment_number: str
    customer_id: int
    reason: str = "管理员手动取消"
