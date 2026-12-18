# 物业管理系统（EstateManager）

基于 Flask、SQL Server 与 Vue 3 的住宅小区物业管理系统，采用 B/S 架构，面向业主、物业工作人员和管理员提供统一业务入口。

## 开发团队

- 赵紫超
- 贺子安
- 王璐

## 功能概览

| 角色 / 模块 | 主要功能 |
| --- | --- |
| 管理员 | 业主信息新增、查询、修改与删除 |
| 业主 | 维修申请与撤销、维修评价与投诉、账单查询与缴费、账单疑惑反馈、异常水电用量查询 |
| 水费代表 / 电费代表 | 水电表读数录入、用量与异常审核、账单生成、疑惑工单处理、物业费维护 |
| 维修代表 | 维修工单查询、委派与取消委派、费用填写与工单清理 |
| 普通维修人员 | 工单处理、维修照片上传、维修结果与材料费用提交 |

## 技术栈

- 后端：Python、Flask、Flask-Cors、pyodbc
- 数据库：Microsoft SQL Server（ODBC Driver 17 for SQL Server）
- 前端：HTML、Vue 3、Axios（通过 CDN 引入）

## 项目结构

```text
.
├─ app.py                       # Flask 应用入口
├─ config.py                    # 环境变量配置与数据库连接串
├─ init_tables.sql              # 功能扩展：新增表与字段
├─ requirements.txt             # Python 依赖
├─ login.html                   # 统一登录页
├─ *子系统.html                 # 各角色前端页面
├─ doc/需求规格说明书.md        # 需求规格说明书
├─ routes/                      # 各业务模块 API（Blueprint）
├─ utils/                       # 数据库连接等公共工具
└─ uploads/                     # 维修照片等运行时上传文件（不入库）
```

## 本地运行

### 1. 安装依赖

要求 Python 3.8+。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. 配置数据库

1. 准备 SQL Server 中的 `propertyManagement` 数据库。仓库中的 `init_tables.sql` 是扩展初始化脚本，假定基础表、基础字段、存储过程及初始数据已存在；首次部署需先准备好基础数据库，再在目标库中执行该脚本。
2. 复制环境变量模板并填入实际的数据库密码：

   ```powershell
   Copy-Item .env.example .env
   ```

3. 按需修改 `.env` 中的 `DB_SERVER`、`DB_NAME`、`DB_USER`、`DB_PASSWORD` 和 `DB_DRIVER`。`.env` 已被忽略，不会被提交到 Git。

### 3. 启动后端

```powershell
python app.py
```

后端默认监听 `http://127.0.0.1:5000`。

### 4. 打开前端

在项目根目录启动一个静态文件服务（另开一个终端）：

```powershell
python -m http.server 8000
```

然后访问 `http://127.0.0.1:8000/login.html`。各前端页面默认请求 `http://127.0.0.1:5000` 的后端接口。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DB_SERVER` | `HZA\SQLEXPRESS` | SQL Server 实例 |
| `DB_NAME` | `propertyManagement` | 数据库名 |
| `DB_USER` | `sa` | 数据库登录账号 |
| `DB_PASSWORD` | 无，必须配置 | 数据库登录密码 |
| `DB_DRIVER` | `ODBC Driver 17 for SQL Server` | ODBC 驱动名称 |

## 协作约定

- 首次克隆后设置自己的提交身份：`git config user.name "你的姓名"`、`git config user.email "你的 GitHub 邮箱"`。
- `main` 分支保持可运行；新功能或修复从 `main` 拉出 `feature/<功能名>` 或 `fix/<问题名>` 分支开发。
- 提交前确认未包含 `.env`、`uploads/` 上传文件、Python 缓存和本地 IDE 配置。
- 通过 Pull Request 合并到 `main`，提交信息简明说明改动目的。
- 公共配置写入 `.env.example`，真实凭据只放在本地 `.env` 或部署环境变量中。
