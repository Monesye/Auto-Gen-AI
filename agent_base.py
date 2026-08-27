import json
from typing import List, Tuple

from autogen_core import (
    FunctionCall,
    MessageContext,
    RoutedAgent,
    TopicId,
    message_handler,
)
from autogen_core.models import (
    AssistantMessage,
    ChatCompletionClient,
    FunctionExecutionResult,
    FunctionExecutionResultMessage,
    SystemMessage
)
from autogen_core.tools import Tool
from models import UserTask, AgentResponse
import asyncio
import traceback


class AIAgent(RoutedAgent):#它是所有 Agent 的公共执行逻辑
    def __init__(
            self,
            description: str,
            system_message: SystemMessage,#这个 Agent 的角色说明
            model_client: ChatCompletionClient,#DeepSeek 客户端
            tools: List[Tool],#业务工具，比如查科室、挂号、取消号
            delegate_tools: List[Tool],#转接工具，比如转给导诊 Agent、挂号 Agent、回分流 Agent
            agent_topic_type: str,
            user_topic_type: str,
            response_queues: dict#把过程流式推给前端的队列
    ) -> None:
        super().__init__(description)
        self._system_message = system_message
        self._model_client = model_client
        # _tools: 工具分为两类执行工具和转接工具
        self._tools = dict([(tool.name, tool) for tool in tools])
        self._tool_schema = [tool.schema for tool in tools]
        # _delegate_tools: 路由转接工具，直接把整个对话抛给下一个 Agent
        self._delegate_tools = dict([(tool.name, tool) for tool in delegate_tools])
        self._delegate_tool_schema = [tool.schema for tool in delegate_tools]
        # 当前 Agent 的收信地址和终结归档地址
        self._agent_topic_type = agent_topic_type
        self._user_topic_type = user_topic_type
        #  存放所有活跃用户的专属流式推送队列
        self._response_queues = response_queues

    # 【监听事件总线】对应流程图中所有的“绿色虚线”
    @message_handler#收到autogen runtime  发过来的usertask后从这开始处理
    async def handle_task(self, message: UserTask, ctx: MessageContext) -> None:
        # source 格式固定为 session_id::request_id：
        source_parts = ctx.topic_id.source.split("::")
        session_id = source_parts[0]
        request_id = source_parts[1] if len(source_parts) > 1 else session_id
#session_id：用于会话历史，request_id：用于本次 SSE 队列
        # 这对应图中的青色双轨通道——Agent 获取 FastAPI 的专属队列，准备推送流式文本。
        if request_id not in self._response_queues:
            print(f"⚠️ 请求 {request_id} 的队列已断开，丢弃任务。")
            return
        queue = self._response_queues[request_id]
#Agent 把文本和工具状态写入 queue。FastAPI 从 queue 里读，再返回给前端。
        try:
            # 同时传入本地工具和委托工具。模型会根据上下文决定调用哪个工具。
            llm_stream = self._model_client.create_stream(
                messages=[self._system_message] + message.context,#历史上下文 + 当前用户输入
                tools=self._tool_schema + self._delegate_tool_schema,#当前 Agent 可用的工具 schema
                cancellation_token=ctx.cancellation_token
            )
            # 这对应图中青色虚线标注的 "异步流穿透双规通道"。
            final_response = None#流式输出怎么推给前端
            async for chunk in llm_stream:#两种情况字符串就是普通文本，final就是完整模型结果
                # 1. 如果是零碎的字符串 → 说明大模型在讲人类语言。
                if isinstance(chunk, str):
                    await queue.put({'type': "string", 'message': chunk})
                else:
                    # 2. 如果是完整的响应对象 → 保存到 final_response。
                    final_response = chunk
            assert final_response is not None, "No response from model"
            print(f"{'-' * 80}\n{self.id.type}:\n{final_response.content}", flush=True)

            # 【ReAct 核心循环】#只要大模型返回的是工具调用，就进入工具执行循环。
            while isinstance(final_response.content, list) and all(
                    isinstance(m, FunctionCall) for m in final_response.content):
                tool_call_results: List[FunctionExecutionResult] = []
                delegate_targets: List[Tuple[str, UserTask]] = []
                # 遍历大模型并发出的所有工具调用指令
                for call in final_response.content:
                    # arguments = 大模型提取出来的具体参数
                    arguments = json.loads(call.arguments)
                    # 前端可视化
                    await queue.put({"type": "function", "message": f"Executing {call.name}"})
                    # =============== 分支 A：命中【真实业务工具】 ===============
                    if call.name in self._tools:
                        result = await self._tools[call.name].run_json(arguments, ctx.cancellation_token,
                                                                       call_id=call.id)
                        # 拿到数据库执行的结果，包装成标准格式暂存在 tool_call_results 列表里
                        result_as_str = self._tools[call.name].return_value_as_string(result)
                        tool_call_results.append(
                            FunctionExecutionResult(call_id=call.id, content=result_as_str, is_error=False,
                                                    name=call.name)
                        )
                        # =============== 分支 B：命中【路由委托工具】 ===============
                    elif call.name in self._delegate_tools:
                        result = await self._delegate_tools[call.name].run_json(arguments, ctx.cancellation_token,
                                                                                call_id=call.id)
                        topic_type = self._delegate_tools[call.name].return_value_as_string(result)
                        delegate_messages = list(message.context) + [
                            AssistantMessage(content=[call], source=self.id.type),
                            FunctionExecutionResultMessage(
                                content=[
                                    FunctionExecutionResult(
                                        call_id=call.id,
                                        content=f"Transferred to {topic_type}. Adopt persona immediately.",
                                        is_error=False,
                                        name=call.name,
                                    )
                                ]
                            ),
                        ]
                        # 存入委派目标列表，稍后在循环外进行事件发布
                        delegate_targets.append((topic_type, UserTask(context=delegate_messages)))
                    else:
                        # 防止越权调用的安全兜底
                        await queue.put({"type": "function", "message": f"⚠️ 警告: 尝试越权调用 {call.name}"})
                        tool_call_results.append(
                            FunctionExecutionResult(
                                call_id=call.id,
                                content=f"Error: You do not have the tool '{call.name}'. You are restricted to your specific role.",
                                is_error=True,
                                name=call.name
                            )
                        )

                # ==================== 执行事件发布（驱动流程图连线） ====================

                # 场景 1：如果大模型调用了路由工具，触发图中的【橙色总线】
                if len(delegate_targets) > 0:
                    for topic_type, task in delegate_targets:
                        print(f"{'-' * 80}\n{self.id.type}:\nDelegating to {topic_type}", flush=True)
                        await queue.put({"type": "function", "message": f"You are now talking to {topic_type}"})
                        await self.publish_message(task, topic_id=TopicId(topic_type, source=ctx.topic_id.source))

                # 场景 2：如果大模型调用了业务工具，准备【发起第二轮思考】
                if len(tool_call_results) > 0:
                    print(f"{'-' * 80}\n{self.id.type}:\n{tool_call_results}", flush=True)
                    # 极其关键：必须把“大模型刚才要调用的指令”和“真实的数据库执行结果”成对地追加到上下文里，大模型才能根据结果进行总结
                    message.context.extend([
                        AssistantMessage(content=final_response.content, source=self.id.type),
                        FunctionExecutionResultMessage(content=tool_call_results),
                    ])
                    # 发起新一轮 LLM 请求，让大模型看着数据库的结果组织语言
                    llm_stream = self._model_client.create_stream(
                        messages=[self._system_message] + message.context,
                        tools=self._tool_schema + self._delegate_tool_schema,
                        cancellation_token=ctx.cancellation_token
                    )
                    final_response = None
                    async for chunk in llm_stream:
                        if isinstance(chunk, str):
                            await queue.put({'type': 'string', 'message': chunk})
                        else:
                            final_response = chunk
                    assert final_response is not None, "No response from model"
                    print(f"{'-' * 80}\n{self.id.type}:\n{final_response.content}", flush=True)
                else:
                    return

            # 跳出 while 循环，说明大模型已经生成完了纯文本（任务彻底结束）
            assert isinstance(final_response.content, str)
            # 把这最后一句总结归档到上下文
            message.context.append(AssistantMessage(content=final_response.content, source=self.id.type))
            # 【终结发布】：触发图中的【紫色总线】
            # 向 user_topic_type (也就是 UserAgent) 发布 AgentResponse 消息。
            # UserAgent 监听到后，会执行数据库的 JSONB 持久化，并推入 STREAM_DONE 结束符号。
            await self.publish_message(
                AgentResponse(context=message.context, reply_to_topic_type=self._agent_topic_type),
                topic_id=TopicId(self._user_topic_type, source=ctx.topic_id.source),
            )

        except Exception as e:
            # 异常容错兜底：防止单个 Agent 崩溃导致整个系统卡死无响应
            error_msg = f"智能体 [{self.id.type}] 执行异常: {str(e)}"
            print(error_msg)
            traceback.print_exc()
            await queue.put({'type': 'string', 'message': f"\n\n[系统异常：{error_msg}]"})
            await self.publish_message(
                AgentResponse(context=message.context, reply_to_topic_type=self._agent_topic_type),
                topic_id=TopicId(self._user_topic_type, source=ctx.topic_id.source)
            )