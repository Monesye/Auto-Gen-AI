# AI Customer Service Robot

基于 AutoGen Core、FastAPI、Streamlit、PostgreSQL/pgvector 的医院智能导诊与挂号项目。

## 新电脑拉取

```powershell
git clone <你的 GitHub 仓库地址>
cd AI_customer_service_robot
copy model_config_template.yaml model_config.yaml
```

然后打开 `model_config.yaml`，填入自己的模型 `api_key`、`base_url` 和模型名。真实 `model_config.yaml` 已被 `.gitignore` 排除，不会上传到 GitHub。

## 安装依赖

如果使用本机 Python：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果使用 Docker：

```powershell
docker compose up -d
docker exec -it python-dev sh
cd /app/AI_customer_service_robot
pip install -r requirements.txt
```

## 启动

后端：

```powershell
python main.py
```

患者端：

```powershell
streamlit run streamlit_app.py --server.port 8501
```

管理端：

```powershell
streamlit run streamlit_admin.py --server.port 8502
```

## 本地配置

- `model_config_template.yaml`：可提交的配置模板。
- `model_config.yaml`：本地真实模型配置，包含密钥，不提交。
- `docker-compose.yaml`：启动 pgvector 数据库和 Python 开发容器。

如果只想跑通链路而不调用真实大模型，可以设置：

```powershell
$env:USE_MOCK_LLM="1"
```
