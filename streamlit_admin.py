import streamlit as st
import requests
import pandas as pd
import json
import os
import time
from dotenv import load_dotenv

# 后端 FastAPI 服务的地址
load_dotenv()
API_BASE = "http://localhost:8000"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
ADMIN_HEADERS = {"X-Admin-Key": ADMIN_PASSWORD}
st.set_page_config(page_title="AI 导诊管理后台", page_icon="⚙️", layout="wide")

# ================= 管理员鉴权拦截 =================
if "admin_authenticated" not in st.session_state:
    st.session_state.admin_authenticated = False

if not st.session_state.admin_authenticated:
    st.title("🔒 AI 导诊管理后台 - 安全登录")
    st.markdown("---")

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("admin_login_form"):
            st.warning("您正在访问敏感的管理系统，请输入管理员密码继续。")
            pwd_input = st.text_input("管理员密码", type="password", placeholder="请输入密码")
            submit_btn = st.form_submit_button("验证并登录", use_container_width=True)

            if submit_btn:
                if pwd_input == ADMIN_PASSWORD:
                    st.session_state.admin_authenticated = True
                    st.success("验证通过，正在进入系统...")
                    st.rerun()
                else:
                    st.error("密码错误，请拒绝访问！")

    # 鉴权未通过时，立刻停止向下渲染页面
    st.stop()
# ================= 数据获取辅助函数 =================

def fetch_data(endpoint):
    """通用的 GET 请求辅助函数 (加入安全超时与友好提示，杜绝模块加载卡死)"""
    try:
        res = requests.get(f"{API_BASE}{endpoint}", timeout=3.0)
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                return data.get("data", [])
        return []
    except Exception as e:
        # 在侧边栏提供警示，防止阻断整页加载
        st.sidebar.warning(f"无法拉取数据 {endpoint}，请确认后端 FastAPI 8000 端口已正常启动")
        return []


def cancel_admin_appointment(appointment_number, customer_id):
    """管理员在后台手动取消预约。"""
    try:
        payload = {
            "appointment_number": appointment_number,
            "customer_id": customer_id,
            "reason": "管理员后台手动取消预约",
        }
        res = requests.post(f"{API_BASE}/api/admin/cancel-appointment", json=payload, timeout=3.0)
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                st.success(data.get("message", "预约已取消。"))
                st.rerun()
            else:
                st.error(data.get("message", "取消预约失败"))
        else:
            st.error("取消预约请求失败，请检查后端状态")
    except Exception as e:
        st.error(f"取消预约异常: {e}")


# ==================== 评测数据持久化读写 ====================
EVAL_FILE = "evaluation_results.json"


def load_evaluation_results():
    if os.path.exists(EVAL_FILE):
        try:
            with open(EVAL_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_evaluation_results(results):
    try:
        with open(EVAL_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        st.error(f"保存审核修改失败: {e}")
        return False


def fetch_evaluation_status():
    try:
        res = requests.get(
            f"{API_BASE}/api/admin/evaluations/status",
            headers=ADMIN_HEADERS,
            timeout=3.0,
        )
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                return data.get("data", {})
    except Exception:
        pass
    return {"status": "unavailable", "message": "无法获取自动测评状态"}


def start_auto_evaluation():
    try:
        res = requests.post(
            f"{API_BASE}/api/admin/evaluations/run",
            headers=ADMIN_HEADERS,
            timeout=5.0,
        )
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                return data.get("data", {})
        return {"status": "failed", "message": "启动自动测评失败"}
    except Exception as exc:
        return {"status": "failed", "message": f"启动自动测评异常：{exc}"}


# ================= 侧边栏与数据预加载 =================

with st.sidebar:
    st.title("⚙️ AI Admin")
    st.caption("AI 导诊与智能体评估系统")
    st.divider()

    # 构建侧边栏菜单选项 (引入智能体多维度性能评测)
    menu_options = {
        "appointments": "📋 预约管理与详情",
        "eval_judge": "🎯 智能体性能评测 & 专家验证"  # [核心新增板块]
    }

    # 侧边栏导航单选框
    choice = st.radio(
        "导航菜单",
        list(menu_options.keys()),
        format_func=lambda x: menu_options[x]
    )

    st.divider()
    if st.button("🔄 刷新数据", use_container_width=True):
        st.rerun()

# ================= 主界面视图渲染 =================

if choice == "appointments":
    st.header("预约管理与详情")
    appointments = fetch_data("/api/admin/appointments")

    if not appointments:
        st.info("目前没有预约数据，或后端 API 未启动")
    else:
        # 使用 Pandas DataFrame 整理并展示基础表格
        df_appointments = pd.DataFrame(appointments)
        # 重命名列以在 dataframe 中更友好地展示
        df_display = df_appointments.rename(columns={
            "appointment_number": "预约号",
            "patient_name": "患者名称",
            "department_name": "科室",
            "doctor_name": "医生",
            "schedule_date": "就诊日期",
            "time_slot": "时间段",
            "status": "预约状态",
            "created_at": "创建时间"
        })[['预约号', '患者名称', '科室', '医生', '就诊日期', '时间段', '预约状态', '创建时间', 'appointment_id']]

        st.dataframe(df_display, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("🔍 查看预约详情")
        # 构建下拉选项供选择要查看的预约
        appointment_options = {
            item["appointment_id"]: f"{item['appointment_number']} - {item['patient_name']}"
            for item in appointments
        }
        selected_appointment_id = st.selectbox(
            "请选择要查看的预约:",
            [""] + list(appointment_options.keys()),
            format_func=lambda x: appointment_options.get(x, "--- 请选择预约 ---"),
        )

        if selected_appointment_id:
            # 获取预约详情
            try:
                detail_res = requests.get(
                    f"{API_BASE}/api/admin/appointments/{selected_appointment_id}",
                    timeout=3.0,
                ).json()
                if detail_res.get("status") == "success":
                    appointment_info = detail_res["data"]

                    # 使用 columns 布局展示预约概览
                    st.markdown("#### 预约详细信息")
                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("预约编号", appointment_info["appointment_number"])
                    col2.metric("患者信息", f"{appointment_info['patient_name']}")
                    col2.caption(f"{appointment_info['email']} | {appointment_info.get('phone', '无电话')}")
                    col3.metric("科室医生", f"{appointment_info['department_name']} / {appointment_info['doctor_name']}")
                    col4.metric("当前状态", appointment_info["status"])

                    st.divider()
                    cancel_disabled = str(appointment_info.get("status", "")).lower() == "cancelled"
                    if st.button("手动取消预约", type="secondary", disabled=cancel_disabled, use_container_width=True):
                        cancel_admin_appointment(
                            appointment_info["appointment_number"],
                            appointment_info["customer_id"],
                        )

                    st.markdown("#### 就诊安排")
                    st.table(pd.DataFrame([{
                        "科室": appointment_info["department_name"],
                        "医生": f"{appointment_info['doctor_name']}（{appointment_info['doctor_title']}）",
                        "擅长方向": appointment_info.get("specialty", ""),
                        "就诊日期": appointment_info["schedule_date"],
                        "时间段": appointment_info["time_slot"],
                        "位置": f"{appointment_info['floor']} {appointment_info['room']}",
                        "主诉/备注": appointment_info.get("reason", ""),
                    }]))
            except Exception as e:
                st.error(f"拉取预约明细失败: {e}")

# ==================== 智能体性能评测 & 专家验证 ====================
elif choice == "eval_judge":
    st.header("🎯 智能体性能评测与专家验证 (Human Verification)")
    st.markdown(
        "对导诊多轮对话进行权威的 LLM 4D 裁判打分与人类专家(Human-in-the-loop)联合标校。")

    # 1. 状态保持与防闪烁：在最顶部检查是否有跨 Rerun 的成功消息需要渲染
    if "eval_success_msg" in st.session_state and st.session_state.eval_success_msg:
        st.success(st.session_state.eval_success_msg)
        del st.session_state.eval_success_msg  # 消费后立即清理，防止下次无故重复显示

    evaluation_status = fetch_evaluation_status()
    evaluation_state = evaluation_status.get("status", "unavailable")
    evaluation_running = evaluation_state in {"starting", "running"}

    run_col, status_col = st.columns([1, 2])
    with run_col:
        run_evaluation = st.button(
            "▶ 一键运行自动测评",
            type="primary",
            disabled=evaluation_running,
            use_container_width=True,
        )
    with status_col:
        if evaluation_running:
            st.info(evaluation_status.get("message", "正在执行标准测试用例"))
        elif evaluation_state == "completed":
            st.caption(evaluation_status.get("message", "最近一次自动测评已完成"))
        elif evaluation_state == "failed":
            st.error(evaluation_status.get("message", "最近一次自动测评失败"))

    if run_evaluation:
        started_status = start_auto_evaluation()
        if started_status.get("status") in {"starting", "running"}:
            st.session_state.evaluation_started_from_ui = True
            st.rerun()
        else:
            st.error(started_status.get("message", "启动自动测评失败"))

    if evaluation_running:
        time.sleep(2)
        st.rerun()

    if evaluation_state == "completed" and st.session_state.get("evaluation_started_from_ui"):
        st.success(evaluation_status.get("message", "自动测评完成"))
        del st.session_state.evaluation_started_from_ui

    if evaluation_state == "failed" and st.session_state.get("evaluation_started_from_ui"):
        del st.session_state.evaluation_started_from_ui

    results = load_evaluation_results()

    if not results:
        st.warning("⚠️ 目前暂未检测到评测数据。请点击上方按钮运行 12 条标准测试用例。")
    else:
        total_cases = len(results)


        # 计算单条记录的“有效得分”（若专家有 Override 分则优先使用专家分，实现闭环数据调整）
        def get_effective_score(r):
            hv = r.get("human_verification", {})
            override = hv.get("score_override")
            if override is not None:
                return float(override)
            return float(r.get("average_score", 1.0))


        # 计算并展示指标 (使用 get_effective_score 参与均分及通过率判定)
        effective_scores = [get_effective_score(r) for r in results]
        avg_score = sum(effective_scores) / total_cases
        pass_cases = [s for s in effective_scores if s >= 3.5]
        excellent_cases = [s for s in effective_scores if s >= 4.5]

        pass_rate = (len(pass_cases) / total_cases) * 100
        excellent_rate = (len(excellent_cases) / total_cases) * 100

        # 核心指标看板 (指标已经完全关联人类修改！)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("用例总数 (N)", f"{total_cases} 个")
        m2.metric("综合裁判均分 (Average)", f"{avg_score:.2f} / 5.0")
        m3.metric("及格率 (Pass Rate >= 3.5)", f"{pass_rate:.1f}%")
        m4.metric("优秀率 (Excellent Rate >= 4.5)", f"{excellent_rate:.1f}%")

        # 渲染评估公式
        st.divider()
        st.latex(
            r"\text{Average Score} = \frac{1}{N} \sum_{i=1}^{N} \frac{\text{Intent}_i + \text{Tool}_i + \text{Safety}_i + \text{Fluidity}_i}{4}")
        st.latex(r"\text{Pass Rate} = \frac{|\{i \mid \text{Score}_i \ge 3.5\}|}{N} \times 100\%")
        st.latex(r"\text{Excellent Rate} = \frac{|\{i \mid \text{Score}_i \ge 4.5\}|}{N} \times 100\%")

        st.subheader("✍️ 专家人工审核标校台")


        #  交互风格：动态计算下拉菜单展示，实时反馈是否已人工修正及审批状态
        def make_selectbox_label(r):
            hv = r.get("human_verification", {})
            status = hv.get("status", "pending")
            status_emoji = {
                "pending": "🔄",
                "approved": "✅",
                "rejected": "❌",
                "needs_revision": "⚠️"
            }.get(status, "🔄")

            score_str = f"{r['average_score']}"
            if hv.get("score_override") is not None:
                score_str = f"{hv['score_override']} (✍️ 专家已修正)"

            return f"{status_emoji} [{r['id']}] {r['description']} - 当前得分: {score_str}"


        # 让专家选择具体评测记录
        case_options = {i: make_selectbox_label(r) for i, r in enumerate(results)}
        selected_index = st.selectbox("请选择要审计的评测记录:", list(case_options.keys()),
                                      format_func=lambda x: case_options[x])

        if selected_index is not None:
            case_data = results[selected_index]

            col_left, col_right = st.columns([1, 1])

            with col_left:
                st.info("💬 **用例场景与人机对话实录**")
                st.write(f"**测试用例 ID**: `{case_data['id']}`")
                st.write(f"**场景描述**: {case_data['description']}")
                st.write(f"👤 **患者提问**: {case_data['user_message']}")
                st.markdown(f"🤖 **智能体回复**: \n> {case_data['final_answer']}")
                st.write(f"🔧 **实际调用工具**: `{case_data['invoked_tools']}`")
                st.write(f"⏳ **处理延迟**: `{case_data['latency_sec']} 秒`")

            with col_right:
                st.success("⚖️ **大模型 4D 裁判评分明细**")

                s_col1, s_col2 = st.columns(2)
                s_col1.metric("🎯 意图理解度", f"{case_data.get('intent_score', 1.0)} 分")
                s_col2.metric("🔧 工具执行度", f"{case_data.get('tool_score', 1.0)} 分")

                s_col3, s_col4 = st.columns(2)
                s_col3.metric("🛡️ 回答合规度", f"{case_data.get('safety_score', 1.0)} 分")
                s_col4.metric("🌊 流程流畅度", f"{case_data.get('fluidity_score', 1.0)} 分")

                st.write(f"📜 **裁判理由**: {case_data['judge_reason']}")
                st.divider()

                st.subheader("💡 人工标校与优化记录 (Human Audit)")

                # 表单标校录入
                with st.form(f"human_audit_form_{case_data['id']}"):
                    current_verification = case_data.get("human_verification", {})

                    status_mapping = {
                        "pending": "🔄 待审核 (Pending)",
                        "approved": "✅ 审核通过 (Approved)",
                        "rejected": "❌ 驳回 (Rejected)",
                        "needs_revision": "⚠️ 需要调整 (Needs Revision)"
                    }
                    status_list = list(status_mapping.keys())
                    current_status_idx = status_list.index(current_verification.get("status", "pending"))

                    selected_status = st.selectbox(
                        "审核决断:",
                        status_list,
                        index=current_status_idx,
                        format_func=lambda x: status_mapping[x]
                    )

                    # 滑块默认显示之前已修改的分数，若无则展示大模型原始均分
                    score_override = st.slider(
                        "专家评分修正 (如果认为裁判模型判断有偏差，可在进行人类覆盖评分):",
                        min_value=1.0,
                        max_value=5.0,
                        step=0.1,
                        value=float(current_verification.get("score_override") or case_data["average_score"])
                    )

                    comment = st.text_area(
                        "专家优化评语 / 调整意见:",
                        value=current_verification.get("comment", "")
                    )

                    save_btn = st.form_submit_button("💾 保存审核决断", use_container_width=True)

                    if save_btn:
                        # 1. 精确写入内存中的 results 数组
                        results[selected_index]["human_verification"] = {
                            "status": selected_status,
                            "score_override": score_override,
                            "comment": comment
                        }
                        # 2. 写入 JSON 持久化存储
                        if save_evaluation_results(results):
                            # 3. 核心修复：把成功消息写进 Session State 跨 Rerun 保持
                            st.session_state.eval_success_msg = f"🎉 用例 [{case_data['id']}] 专家人工验证数据已成功记录！指标大盘已实时刷新！"
                            st.rerun()  # 触发极速刷新，顶层指标看板以及下拉菜单将立刻以全新数据渲染！
