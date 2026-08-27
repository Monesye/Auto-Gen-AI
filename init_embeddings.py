import asyncio
import asyncpg
import os
from openai import AsyncOpenAI
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 使用硅基流动的 API_KEY 和 base_url
client = AsyncOpenAI(
    api_key=os.getenv("SILICONFLOW_API_KEY"),
    base_url="https://api.siliconflow.cn/v1"
)


async def main():
    print("正在连接数据库...")
    conn = await asyncpg.connect(
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "123456"),
        database=os.getenv("DB_NAME", "my-postgres"),
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432")
    )

    departments = await conn.fetch("""
        SELECT department_id, code, name, description, responsibilities, floor, room, emergency_keywords
        FROM departments
        WHERE embedding IS NULL
    """)

    if not departments:
        print("数据库中所有科室都已存在向量数据，无需操作。")
        await conn.close()
        return

    print(f"找到 {len(departments)} 个未向量化的科室，开始生成 Embeddings...")

    for department in departments:
        text_to_embed = (
            f"科室代码：{department['code']}。"
            f"科室名称：{department['name']}。"
            f"科室职责：{department['description']}。"
            f"常见症状：{department['responsibilities']}。"
            f"位置：{department['floor']} {department['room']}。"
            f"急症提示：{department['emergency_keywords'] or ''}"
        )

        # [修改] 调用硅基流动平台的 BAAI/bge-m3 向量模型
        response = await client.embeddings.create(
            input=text_to_embed,
            model="BAAI/bge-m3"
        )
        embedding_vector = response.data[0].embedding

        # pgvector 接受形如 '[0.1, 0.2, ...]' 的字符串格式
        vec_str = f"[{','.join(map(str, embedding_vector))}]"

        # 写入数据库
        await conn.execute(
            "UPDATE departments SET embedding = $1::vector WHERE department_id = $2",
            vec_str,
            department["department_id"],
        )
        print(f"✅ 成功向量化科室：{department['name']}")

    await conn.close()
    print("初始化完成！")


if __name__ == "__main__":
    asyncio.run(main())
