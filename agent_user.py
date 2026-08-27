from autogen_core import (
    MessageContext,
    RoutedAgent,
    message_handler,
)

from autogen_core.model_context import BufferedChatCompletionContext

from models import AgentResponse
import asyncio
import json
import os
from tools import DatabasePool
#上下文写入数据库

class UserAgent(RoutedAgent):
    def __init__(self,
                 description: str,
                 user_topic_type: str,
                 agent_topic_type: str,
                 response_queues: dict,
                 stream_done: object) -> None:
        super().__init__(description)
        self._user_topic_type = user_topic_type
        self._agent_topic_type = agent_topic_type
        self._response_queues = response_queues
        self._STREAM_DONE = stream_done

    @message_handler#如果这个 session_id 第一次出现，就 insert；如果已经存在，就 update。
    async def handle_task_result(self, message: AgentResponse, ctx: MessageContext) -> None:
        context = BufferedChatCompletionContext(buffer_size=1000, initial_messages=message.context)
        save_context = await context.save_state()

        if ctx.topic_id is None:
            raise ValueError("MessageContext.topic_id is None, cannot save chat history")

        #   解析业务存储的会话 ID 和释放链路用的请求 ID
        source_parts = ctx.topic_id.source.split("::")
        session_id = source_parts[0]
        request_id = source_parts[1] if len(source_parts) > 1 else session_id

        context_json_str = json.dumps(save_context)

        pool = DatabasePool.get_pool()
        async with pool.acquire() as conn:
            # 存储聊天记录必然按会话隔离存储
            await conn.execute("""
                INSERT INTO chat_sessions (session_id, context_data, updated_at)
                VALUES ($1, $2::jsonb, CURRENT_TIMESTAMP)
                ON CONFLICT (session_id) 
                DO UPDATE SET context_data = EXCLUDED.context_data, updated_at = CURRENT_TIMESTAMP
            """, session_id, context_json_str)

        # 结束流推送使用，请求并发隔离的 ID
        queue = self._response_queues.get(request_id)
        if queue:
            await queue.put(self._STREAM_DONE)