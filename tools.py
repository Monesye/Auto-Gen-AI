import os
from typing import Any, Dict, List, Optional, Union

import asyncpg
from autogen_core.tools import FunctionTool
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

_openai_client: Optional[AsyncOpenAI] = None

#调用大模型接口SiliconFlow BGE-M3：embedding 和语义缓存
def get_openai_client() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = AsyncOpenAI(
            api_key=os.getenv("SILICONFLOW_API_KEY"),
            base_url="https://api.siliconflow.cn/v1",
        )
    return _openai_client

#创建数据连接池
class DatabasePool:
    _pool: Optional[asyncpg.Pool] = None

    @classmethod
    async def init_pool(cls):
        if cls._pool is None:
            cls._pool = await asyncpg.create_pool(
                user=os.getenv("DB_USER", "postgres"),
                password=os.getenv("DB_PASSWORD", "123456"),
                database=os.getenv("DB_NAME", "my-postgres"),
                host=os.getenv("DB_HOST", "localhost"),
                port=os.getenv("DB_PORT", "5432"),
                min_size=1,
                max_size=10,
            )

    @classmethod
    async def close_pool(cls):
        if cls._pool is not None:
            await cls._pool.close()
            cls._pool = None

    @classmethod
    def get_pool(cls) -> asyncpg.Pool:
        if cls._pool is None:
            raise RuntimeError("Database pool is not initialized.")
        return cls._pool

#列出科室
async def list_departments(limit: int = 30) -> Dict[str, Union[str, List[Dict[str, Any]]]]:
    """List hospital departments with location and common symptoms."""
    pool = DatabasePool.get_pool()
    async with pool.acquire() as conn:
        records = await conn.fetch(
            """
            SELECT department_id, code, name, description, responsibilities, floor, room, emergency_keywords
            FROM departments
            ORDER BY department_id
            LIMIT $1
            """,
            limit,
        )
    return {
        "status": "success",
        "results": [_department_row_to_dict(row) for row in records],
    }

#根据症状查科室相关资料
async def search_departments(search_term: str) -> Dict[str, Union[str, List[Dict[str, Any]]]]:
    """Search departments by symptoms or department text."""
    pool = DatabasePool.get_pool()
    search_term = (search_term or "").strip()
    expanded_terms = _expand_search_terms(search_term)#中文症状扩展
    patterns = [f"%{term}%" for term in expanded_terms] or ["%%"]

    async with pool.acquire() as conn:
        records = await conn.fetch(
            """
            SELECT department_id, code, name, description, responsibilities, floor, room, emergency_keywords
            FROM departments
            WHERE $1
               OR name ILIKE ANY($2::text[])
               OR code ILIKE ANY($2::text[])
               OR description ILIKE ANY($2::text[])
               OR responsibilities ILIKE ANY($2::text[])
               OR emergency_keywords ILIKE ANY($2::text[])
            ORDER BY
                CASE
                    WHEN name ILIKE ANY($2::text[]) THEN 0
                    WHEN code ILIKE ANY($2::text[]) THEN 1
                    WHEN responsibilities ILIKE ANY($2::text[]) THEN 2
                    ELSE 2
                END,
                department_id
            LIMIT 8
            """,
            not bool(search_term),
            patterns,
        )

        if not records:
            records = await conn.fetch(
                """
                SELECT department_id, code, name, description, responsibilities, floor, room, emergency_keywords
                FROM departments
                ORDER BY department_id
                LIMIT 6
                """
            )

        results = []
        for row in records:
            item = _department_row_to_dict(row)
            doctors = await conn.fetch(
                """
                SELECT doctor_id, name, title, specialty, profile
                FROM doctors
                WHERE department_id = $1
                ORDER BY doctor_id
                LIMIT 3
                """,
                row["department_id"],
            )
            item["recommended_doctors"] = [_doctor_row_to_dict(doctor) for doctor in doctors]
            results.append(item)

    return {"status": "found" if results else "not_found", "results": results}

#按科室推荐医生
async def recommend_doctors(department_name: str = "", department_id: int = 0) -> Dict[str, Union[str, List[Dict[str, Any]]]]:
    """Recommend doctors in one hospital department."""
    pool = DatabasePool.get_pool()
    async with pool.acquire() as conn:
        if department_id:
            records = await conn.fetch(
                """
                SELECT d.doctor_id, d.name, d.title, d.specialty, d.profile,
                       dep.name AS department_name, dep.floor, dep.room
                FROM doctors d
                JOIN departments dep ON d.department_id = dep.department_id
                WHERE d.department_id = $1
                ORDER BY d.doctor_id
                """,
                department_id,
            )
        else:
            records = await conn.fetch(
                """
                SELECT d.doctor_id, d.name, d.title, d.specialty, d.profile,
                       dep.name AS department_name, dep.floor, dep.room
                FROM doctors d
                JOIN departments dep ON d.department_id = dep.department_id
                WHERE dep.name ILIKE $1 OR dep.code ILIKE $1
                ORDER BY d.doctor_id
                """,
                f"%{department_name}%",
            )

    return {
        "status": "found" if records else "not_found",
        "results": [
            {
                "doctor_id": row["doctor_id"],
                "doctor_name": row["name"],
                "title": row["title"],
                "specialty": row["specialty"],
                "profile": row["profile"],
                "department_name": row["department_name"],
                "location": f"{row['floor']} {row['room']}",
            }
            for row in records
        ],
    }

#挂号工具
async def book_appointment(
    doctor_id: int,
    customer_id: int,
    symptoms: str = "",
    schedule_id: int = 0,
) -> Dict[str, Union[str, int]]:
    """Book one appointment for the current patient."""
    pool = DatabasePool.get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            patient = await _get_patient_for_customer(conn, customer_id)
            if not patient:
                return {"status": "Failed", "message": "未找到当前登录患者信息，无法挂号。"}

            if schedule_id:
                schedule = await conn.fetchrow(
                    """
                    SELECT s.schedule_id, s.doctor_id, s.schedule_date, s.time_slot, s.available_slots,
                           d.name AS doctor_name, dep.name AS department_name, dep.floor, dep.room
                    FROM doctor_schedules s
                    JOIN doctors d ON s.doctor_id = d.doctor_id
                    JOIN departments dep ON d.department_id = dep.department_id
                    WHERE s.schedule_id = $1 AND s.doctor_id = $2
                    FOR UPDATE OF s
                    """,
                    schedule_id,
                    doctor_id,
                )
            else:
                schedule = await conn.fetchrow(
                    """
                    SELECT s.schedule_id, s.doctor_id, s.schedule_date, s.time_slot, s.available_slots,
                           d.name AS doctor_name, dep.name AS department_name, dep.floor, dep.room
                    FROM doctor_schedules s
                    JOIN doctors d ON s.doctor_id = d.doctor_id
                    JOIN departments dep ON d.department_id = dep.department_id
                    WHERE s.doctor_id = $1
                      AND s.schedule_date >= CURRENT_DATE
                      AND s.available_slots > 0
                    ORDER BY s.schedule_date, s.time_slot
                    LIMIT 1
                    FOR UPDATE OF s
                    """,
                    doctor_id,
                )

            if not schedule:
                return {"status": "Failed", "message": "未找到可预约号源，请更换医生或日期。"}
            if schedule["available_slots"] <= 0:
                return {"status": "Failed", "message": "该号源已约满，请更换时间。"}

            appointment_id = await conn.fetchval(
                """
                INSERT INTO appointments (appointment_number, patient_id, doctor_id, schedule_id, reason, status)
                VALUES ('APT-AI-' || EXTRACT(EPOCH FROM NOW())::INT, $1, $2, $3, $4, 'Booked')
                RETURNING appointment_id
                """,
                patient["patient_id"],
                doctor_id,
                schedule["schedule_id"],
                symptoms,
            )
            await conn.execute(
                "UPDATE doctor_schedules SET available_slots = available_slots - 1 WHERE schedule_id = $1",
                schedule["schedule_id"],
            )

            appointment = await conn.fetchrow(
                "SELECT appointment_number FROM appointments WHERE appointment_id = $1",
                appointment_id,
            )

    return {
        "status": "Successful",
        "appointment_id": appointment_id,
        "appointment_number": appointment["appointment_number"],
        "department_name": schedule["department_name"],
        "doctor_name": schedule["doctor_name"],
        "schedule_date": str(schedule["schedule_date"]),
        "time_slot": schedule["time_slot"],
        "location": f"{schedule['floor']} {schedule['room']}",
    }

#查预约查询预约时，我不是按用户输入的姓名查，而是先用系统确认的 customer_id 映射到 patient_id，
#再限定 a.patient_id = 当前患者。
async def look_up_appointment(search_query: str, customer_id: int) -> Dict[str, Union[str, List[Dict[str, Any]]]]:
    """Look up appointments for the current patient."""
    pool = DatabasePool.get_pool()
    query = (search_query or "").strip()
    pattern = f"%{query}%"
    async with pool.acquire() as conn:
        patient = await _get_patient_for_customer(conn, customer_id)
        if not patient:
            return {"status": "not_found", "message": "未找到当前登录患者信息。"}

        records = await conn.fetch(
            """
            SELECT a.appointment_id, a.appointment_number, a.reason, a.status,
                   s.schedule_date, s.time_slot,
                   d.name AS doctor_name, d.title,
                   dep.name AS department_name, dep.floor, dep.room
            FROM appointments a
            JOIN doctors d ON a.doctor_id = d.doctor_id
            JOIN departments dep ON d.department_id = dep.department_id
            JOIN doctor_schedules s ON a.schedule_id = s.schedule_id
            WHERE a.patient_id = $1
              AND ($2 = ''
                   OR a.appointment_number ILIKE $3
                   OR dep.name ILIKE $3
                   OR d.name ILIKE $3
                   OR a.reason ILIKE $3)
            ORDER BY a.created_at DESC
            LIMIT 10
            """,
            patient["patient_id"],
            query,
            pattern,
        )

    return {
        "status": "found" if records else "not_found",
        "appointments": [
            {
                "appointment_id": row["appointment_id"],
                "appointment_number": row["appointment_number"],
                "department_name": row["department_name"],
                "doctor_name": row["doctor_name"],
                "doctor_title": row["title"],
                "schedule_date": str(row["schedule_date"]),
                "time_slot": row["time_slot"],
                "location": f"{row['floor']} {row['room']}",
                "reason": row["reason"],
                "status": row["status"],
            }
            for row in records
        ],
    }

#cancel_appointment：取消预约
async def cancel_appointment(appointment_number: str, customer_id: int, reason: str = "患者取消") -> Dict[str, str]:
    """Cancel one appointment owned by the current patient."""
    pool = DatabasePool.get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            patient = await _get_patient_for_customer(conn, customer_id)
            if not patient:
                return {"status": "Failed", "message": "未找到当前登录患者信息。"}

            appointment = await conn.fetchrow(
                """
                SELECT appointment_id, schedule_id, status
                FROM appointments
                WHERE appointment_number = $1 AND patient_id = $2
                FOR UPDATE
                """,
                appointment_number,
                patient["patient_id"],
            )
            if not appointment:
                return {"status": "Failed", "message": "未找到该患者名下的预约记录。"}
            if appointment["status"] == "Cancelled":
                return {"status": "Failed", "message": "该预约已经取消。"}

            await conn.execute(
                """
                UPDATE appointments
                SET status = 'Cancelled'
                WHERE appointment_id = $1
                """,
                appointment["appointment_id"],
            )
            await conn.execute(
                "UPDATE doctor_schedules SET available_slots = available_slots + 1 WHERE schedule_id = $1",
                appointment["schedule_id"],
            )

    return {"status": "Successful", "message": f"预约 {appointment_number} 已取消。", "reason": reason}

#get_patient_for_customer：身份映射，把登录系统里的 customer_id 映射到医院患者 patient_id。
async def _get_patient_for_customer(conn: asyncpg.Connection, customer_id: int):
    return await conn.fetchrow(
        """
        SELECT p.patient_id, p.name, p.email, p.phone
        FROM customers c
        JOIN patients p ON p.email = c.email
        WHERE c.customer_id = $1
        """,
        customer_id,
    )


def _department_row_to_dict(row) -> Dict[str, Any]:
    return {
        "department_id": row["department_id"],
        "department_code": row["code"],
        "department_name": row["name"],
        "description": row["description"],
        "common_symptoms": row["responsibilities"],
        "floor": row["floor"],
        "room": row["room"],
        "location": f"{row['floor']} {row['room']}",
        "emergency_keywords": row["emergency_keywords"],
    }


def _doctor_row_to_dict(row) -> Dict[str, Any]:
    return {
        "doctor_id": row["doctor_id"],
        "doctor_name": row["name"],
        "title": row["title"],
        "specialty": row["specialty"],
        "profile": row["profile"],
    }

#_expand_search_terms：中文症状扩展
def _expand_search_terms(search_term: str) -> List[str]:
    terms = [search_term] if search_term else []
    synonym_groups = {
        ("膝", "腿疼", "腿痛", "关节", "扭伤", "骨折", "腰痛", "颈肩"): ["骨科", "关节痛", "扭伤", "Orthopedics"],
        ("咳", "痰", "发热", "嗓子疼", "咽痛", "气喘", "胸闷"): ["呼吸内科", "咳嗽", "发热", "Respiratory"],
        ("胃", "腹痛", "肚子疼", "腹泻", "恶心", "呕吐", "反酸"): ["消化内科", "腹痛", "胃痛", "Gastroenterology"],
        ("头晕", "头痛", "麻木", "失眠", "偏头痛"): ["神经内科", "头晕", "头痛", "Neurology"],
        ("胸痛", "心悸", "高血压", "气短"): ["心血管内科", "胸痛", "Cardiology"],
        ("皮疹", "瘙痒", "过敏", "红斑", "痤疮"): ["皮肤科", "皮疹", "Dermatology"],
        ("眼", "视力", "干眼", "结膜炎"): ["眼科", "eye pain", "Ophthalmology"],
        ("耳", "鼻", "喉", "鼻塞", "耳鸣", "听力"): ["耳鼻喉科", "咽痛", "ENT"],
    }
    for triggers, synonyms in synonym_groups.items():
        if any(trigger in search_term for trigger in triggers):
            terms.extend(synonyms)
    return list(dict.fromkeys(term for term in terms if term))

#这一步是把普通 Python 函数包装成大模型可调用的工具
search_departments_tool = FunctionTool(
    search_departments,
    description="根据患者症状或科室关键词查询本院真实科室、楼层房间和推荐医生。",
)
list_departments_tool = FunctionTool(
    list_departments,
    description="列出本院可挂号科室、位置和常见负责症状。",
)
recommend_doctors_tool = FunctionTool(
    recommend_doctors,
    description="根据科室名称或科室 ID 推荐本院医生。",
)
book_appointment_tool = FunctionTool(
    book_appointment,
    description="为当前登录患者挂号。必须使用系统上下文中的 customer_id，且必须确认 doctor_id。",
)
look_up_appointment_tool = FunctionTool(
    look_up_appointment,
    description="查询当前登录患者的预约或挂号记录。只查当前患者，不能跨账号查询。",
)
cancel_appointment_tool = FunctionTool(
    cancel_appointment,
    description="取消当前登录患者名下的预约。必须提供 appointment_number 和 customer_id。",
)
