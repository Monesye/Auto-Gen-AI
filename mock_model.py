import json
from typing import Any, AsyncGenerator, Mapping, Optional, Sequence, Union

from autogen_core import CancellationToken, FunctionCall
from autogen_core.models import (
    AssistantMessage,
    ChatCompletionClient,
    CreateResult,
    LLMMessage,
    ModelCapabilities,
    ModelFamily,
    ModelInfo,
    RequestUsage,
)
from autogen_core.tools import Tool, ToolSchema
from pydantic import BaseModel


class MockHospitalChatCompletionClient(ChatCompletionClient):
    """Local model used to exercise the AutoGen routing chain without API keys."""

    def __init__(self) -> None:
        self._usage = RequestUsage(prompt_tokens=0, completion_tokens=0)
        self._model_info: ModelInfo = {
            "vision": False,
            "function_calling": True,
            "json_output": False,
            "family": ModelFamily.UNKNOWN,
        }

    async def create(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = [],
        tool_choice: Tool | str = "auto",
        json_output: Optional[bool | type[BaseModel]] = None,
        extra_create_args: Mapping[str, Any] = {},
        cancellation_token: Optional[CancellationToken] = None,
    ) -> CreateResult:
        return self._next_result(messages, tools)

    async def create_stream(
        self,
        messages: Sequence[LLMMessage],
        *,
        tools: Sequence[Tool | ToolSchema] = [],
        tool_choice: Tool | str = "auto",
        json_output: Optional[bool | type[BaseModel]] = None,
        extra_create_args: Mapping[str, Any] = {},
        cancellation_token: Optional[CancellationToken] = None,
    ) -> AsyncGenerator[Union[str, CreateResult], None]:
        result = self._next_result(messages, tools)
        if isinstance(result.content, str):
            yield result.content
        yield result

    async def close(self) -> None:
        return None

    def actual_usage(self) -> RequestUsage:
        return self._usage

    def total_usage(self) -> RequestUsage:
        return self._usage

    def count_tokens(self, messages: Sequence[LLMMessage], *, tools: Sequence[Tool | ToolSchema] = []) -> int:
        return sum(len(str(getattr(message, "content", ""))) for message in messages)

    def remaining_tokens(self, messages: Sequence[LLMMessage], *, tools: Sequence[Tool | ToolSchema] = []) -> int:
        return 128000 - self.count_tokens(messages, tools=tools)

    @property
    def capabilities(self) -> ModelCapabilities:
        return {
            "vision": False,
            "function_calling": True,
            "json_output": False,
        }

    @property
    def model_info(self) -> ModelInfo:
        return self._model_info

    def _next_result(self, messages: Sequence[LLMMessage], tools: Sequence[Tool | ToolSchema]) -> CreateResult:
        system_text = str(getattr(messages[0], "content", "")) if messages else ""
        user_text = self._latest_user_text(messages)
        previous_agent = self._latest_agent_source(messages)

        if "InitialTriageAgent" in system_text:
            return self._tool_call("transfer_back_to_triage", {})

        if "GuidanceAgent" in system_text:
            return self._tool_call("transfer_back_to_triage", {})

        if "RegistrationAgent" in system_text:
            return self._text(
                "已用假数据为您完成预约：预约号 APT-MOCK-001，科室：骨科，医生：吴主任，"
                "位置：5楼508诊室，时间：明天上午。"
            )

        if "TriageAgent" in system_text:
            if previous_agent == "InitialTriageAgent":
                return self._tool_call("transfer_to_guidance_agent", {})
            if previous_agent == "GuidanceAgent":
                if self._wants_registration(user_text):
                    return self._tool_call("transfer_to_registration_agent", {})
                return self._text(
                    "根据目前信息，建议先到骨科就诊。骨科在5楼508诊室。"
                    "如疼痛剧烈、外伤后无法负重，请直接去急诊。"
                )
            if previous_agent == "RegistrationAgent":
                return self._text("导诊和挂号流程已处理完成，请按预约时间到院取号就诊。")

            if self._wants_registration(user_text) and not self._has_symptom(user_text):
                return self._tool_call("transfer_to_registration_agent", {})
            if self._needs_initial_triage(user_text):
                return self._tool_call("transfer_to_initial_triage_agent", {})
            return self._tool_call("transfer_to_guidance_agent", {})

        return self._text("本地假模型已响应。")

    def _tool_call(self, name: str, arguments: dict[str, Any]) -> CreateResult:
        return CreateResult(
            finish_reason="function_calls",
            content=[FunctionCall(id=f"mock-{name}", name=name, arguments=json.dumps(arguments, ensure_ascii=False))],
            usage=self._usage,
            cached=False,
        )

    def _text(self, content: str) -> CreateResult:
        return CreateResult(
            finish_reason="stop",
            content=content,
            usage=self._usage,
            cached=False,
        )

    def _latest_user_text(self, messages: Sequence[LLMMessage]) -> str:
        for message in reversed(messages):
            if getattr(message, "source", "") == "User":
                return str(getattr(message, "content", ""))
        return ""

    def _latest_agent_source(self, messages: Sequence[LLMMessage]) -> str:
        for message in reversed(messages):
            if isinstance(message, AssistantMessage) and isinstance(message.source, str):
                if message.source in {"InitialTriageAgent", "GuidanceAgent", "RegistrationAgent"}:
                    return message.source
        return ""

    def _has_symptom(self, text: str) -> bool:
        symptom_words = ["疼", "痛", "咳", "发热", "头晕", "胸闷", "腹泻", "皮疹", "麻"]
        return any(word in text for word in symptom_words)

    def _needs_initial_triage(self, text: str) -> bool:
        unclear_words = ["说不清", "不清楚", "不知道", "不舒服", "难受"]
        return any(word in text for word in unclear_words) or self._has_symptom(text)

    def _wants_registration(self, text: str) -> bool:
        registration_words = ["挂号", "预约", "帮我挂", "取号", "查号"]
        return any(word in text for word in registration_words)
