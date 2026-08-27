import streamlit as st
import requests
import json
import uuid
import re

from patient_session import begin_patient_session

# 后端 FastAPI 服务的地址
API_BASE = "http://localhost:8000"

# 设置页面配置
st.set_page_config(page_title="AI 智能导诊台", page_icon="🏥", layout="centered")

# 初始化 Session State
if "session_id" not in st.session_state:
    st.session_state.session_id = f"session-{uuid.uuid4().hex[:7]}"
if "user" not in st.session_state:
    st.session_state.user = None
if "messages" not in st.session_state:
    st.session_state.messages = []


def load_chat_history(email, phone):
    """从后端拉取并解析历史聊天记录"""
    import re
    import json
    try:
        res = requests.get(f"{API_BASE}/api/chat/history", params={"email": email, "phone": phone})
        if res.status_code == 200:
            result = res.json()

            #  防止后端 asyncpg 将 JSONB 作为字符串返回，导致双重序列化
            if isinstance(result, str):
                try:
                    result = json.loads(result)
                except:
                    pass

            # 兼容多种后端返回格式 (列表直返 或 嵌套字典)
            if isinstance(result, dict):
                if "messages" in result:
                    st.session_state.messages = result["messages"]
                    return
                elif result.get("status") == "success":
                    history = result.get("data", [])
                    if isinstance(history, str):
                        history = json.loads(history)
                else:
                    history = []
            elif isinstance(result, list):
                history = result
            else:
                history = []

            msgs = []

            # 统一清洗解析 AutoGen 的历史数据格式
            for msg in history:
                if not isinstance(msg, dict):
                    continue

                msg_type = msg.get("type", "")
                msg_content = msg.get("content", "")

                if msg_type == "UserMessage":
                    raw_content = str(msg_content)

                    # 核心修改点：加入对 XML 标签 <user_input> 的提取逻辑
                    if "<user_input>" in raw_content:
                        match = re.search(r'<user_input>(.*?)</user_input>', raw_content, re.DOTALL)
                        content = match.group(1).strip() if match else raw_content
                    else:
                        # 兼容过滤旧版的系统前置信息
                        content = re.sub(r'【系统前置信息[\s\S]*?】\s*用户消息：', '', raw_content)

                    if content.strip():
                        msgs.append({"role": "user", "content": content.strip()})

                elif msg_type == "AssistantMessage" and isinstance(msg_content, str):
                    if msg_content.strip():
                        msgs.append({"role": "assistant", "content": msg_content.strip()})

            if msgs:
                st.session_state.messages = msgs
                return
    except Exception as e:
        st.error(f"拉取历史记录失败: {e}")

    # # 如果没有有效历史记录，使用默认欢迎语
    # st.session_state.messages = [{
    #     "role": "assistant",
    #     "content": "您好！我是 AI 智能导诊台。您可以描述症状、咨询挂哪个科室、查询或取消预约，也可以让我协助挂号。请问今天有什么可以帮您的？"
    # }]


def do_login(email, password):
    """处理登录请求"""
    try:
        res = requests.post(f"{API_BASE}/api/user/login", json={"email": email, "password": password})
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                user = data["data"]
                user["phone"] = user.get("phone") or "00000000000"
                begin_patient_session(st.session_state, user)
                st.rerun()
            else:
                st.error("登录失败，请重试")
        else:
            err_msg = res.json().get("detail", "账号或密码错误")
            st.error(err_msg)
    except Exception as e:
        st.error(f"网络请求失败: {e}")


def do_register(name, email, phone, password):
    """处理注册请求"""
    try:
        payload = {"name": name, "email": email, "phone": phone, "password": password}
        res = requests.post(f"{API_BASE}/api/user/register", json=payload)
        if res.status_code == 200:
            data = res.json()
            if data.get("status") == "success":
                st.success("注册成功！正在自动登录...")
                user = data["data"]
                user["phone"] = user.get("phone") or "00000000000"
                begin_patient_session(st.session_state, user)
                st.rerun()
        else:
            err_msg = res.json().get("detail", "注册失败")
            st.error(err_msg)
    except Exception as e:
        st.error(f"网络请求失败: {e}")


# ================= 界面渲染逻辑 =================

if st.session_state.user is None:
    # --- 登录/注册视图 ---
    st.markdown("<h1 style='text-align: center;'>🏥 AI 智能导诊台</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: gray;'>请先登录或注册以获取您的导诊与挂号服务</p>",
                unsafe_allow_html=True)

    tab_login, tab_register = st.tabs(["登录", "注册"])

    with tab_login:
        with st.form("login_form"):
            login_email = st.text_input("患者邮箱", value="alice@example.com")
            login_pwd = st.text_input("登录密码", type="password", value="123456")
            submit_login = st.form_submit_button("登录导诊台", use_container_width=True)
            if submit_login:
                do_login(login_email, login_pwd)

    with tab_register:
        with st.form("register_form"):
            reg_name = st.text_input("患者姓名", placeholder="您的姓名")
            reg_email = st.text_input("邮箱", placeholder="用于登录和联系")
            reg_phone = st.text_input("手机号", placeholder="11位手机号码")
            reg_pwd = st.text_input("密码", type="password", placeholder="设置登录密码")
            submit_reg = st.form_submit_button("注册新账号", use_container_width=True)
            if submit_reg:
                if not all([reg_name, reg_email, reg_phone, reg_pwd]):
                    st.warning("请填写完整所有注册信息")
                else:
                    do_register(reg_name, reg_email, reg_phone, reg_pwd)

else:
    # --- 聊天视图 ---
    user = st.session_state.user

    # 侧边栏展示用户信息和退出按钮
    with st.sidebar:
        st.title("🏥 AI 智能导诊")
        st.caption("症状初筛、科室导诊、预约挂号")
        st.divider()
        st.write(f"**患者姓名:** {user['name']}")
        st.write(f"**电子邮箱:** {user['email']}")
        st.write(f"**手机号码:** {user['phone']}")
        st.divider()
        if st.button("退出登录", use_container_width=True):
            st.session_state.user = None
            st.session_state.messages = []
            st.rerun()

    # 渲染历史消息
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 聊天输入框
    if prompt := st.chat_input("描述症状或输入挂号需求（例如：我膝盖疼，不知道挂哪个科）"):
        # 立即在界面显示用户的消息
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 发送请求并显示流式回复
        with st.chat_message("assistant"):
            response_placeholder = st.empty()
            full_response = ""

            # 准备请求后端
            payload = {
                "message": prompt,
                "conversation_id": f"{user['email']}_{user['phone']}", # 改为与读取历史一致的 ID
                "user": user
            }

            try:
                # 使用 stream=True 进行流式读取
                response = requests.post(f"{API_BASE}/chat/completions", json=payload, stream=True)

                for line in response.iter_lines():
                    if line:
                        decoded_line = line.decode('utf-8')
                        try:
                            data = json.loads(decoded_line)
                            content = data.get("content", {})

                            # 如果是普通文本内容
                            if content.get("type") == "string":
                                full_response += content.get("message", "")
                                # 更新占位符中的文本
                                response_placeholder.markdown(full_response + "▌")

                            # 如果是工具调用的状态提示
                            elif content.get("type") == "function":
                                func_msg = content.get("message", "")
                                # 使用 Markdown 渲染类似于 HTML 中蓝色小标签的效果
                                full_response += f"\n\n> *⚙️ {func_msg}...*\n\n"
                                response_placeholder.markdown(full_response + "▌")

                        except json.JSONDecodeError:
                            continue

                # 流式输出完成，移除光标并保存最终结果
                response_placeholder.markdown(full_response)
                st.session_state.messages.append({"role": "assistant", "content": full_response})

            except Exception as e:
                error_msg = f"抱歉，发生网络错误，请稍后再试。({e})"
                response_placeholder.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
