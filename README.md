# 上海入学助手 🎓

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

> 基于多智能体架构的智能教育咨询系统，帮助家长查询学校信息、判断入学资格、解读招生政策



## ✨ 功能特性

### 🏫 学校信息查询
- 学校简介：办学规模、办学特色、联系方式
- 招生计划：招生班级数、招生人数
- 对口小区：学区范围、对口小区列表
- 升学路径：小学对口初中、升学方式说明

### 🤖 AI 入学资格判断
- 智能收集用户信息（户籍、房产、孩子年龄等）
- 基于招生政策自动判断入学资格
- 风险等级评估与建议生成
- 支持多轮对话与信息补全

### 📋 政策智能解读
- 人户一致、人户分离等政策概念解释
- 招生公告个性化解读
- 区镇入学政策查询

### 💬 多轮对话支持
- 上下文感知的意图识别
- 用户画像记忆与延续
- 智能推荐后续问题

---



## 🏗️ 技术架构

### 系统架构图

```
┌─────────────────────────────────────────────────────────────┐
│                        微信小程序                             │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐         │
│  │学校列表  │  │学校详情  │  │ AI查询  │  │  我的   │           │
│  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘         │
└───────┼────────────┼────────────┼────────────┼──────────────┘
        │            │            │            │
        └────────────┴─────┬──────┴────────────┘
                           │ HTTPS
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI 后端服务                           │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Orchestrator（编排器）                   │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐          │   │
│  │  │Intent识别│  │Agent调度  │  │响应格式化│          │   │
│  │  └──────────┘  └──────────┘  └──────────┘          │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              多智能体系统                             │   │
│  │  ┌──────────────────┐  ┌──────────────────────┐    │   │
│  │  │ SchoolIntroAgent │  │ EnrollmentJudgeAgent │    │   │
│  │  │   (学校介绍)      │  │   (ReAct入学判断)    │    │   │
│  │  └──────────────────┘  └──────────────────────┘    │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              记忆系统                                │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐          │   │
│  │  │会话记忆  │  │用户画像  │  │长期记忆  │          │   │
│  │  └──────────┘  └──────────┘  └──────────┘          │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                     外部服务                                 │
│  ┌──────────┐  ┌──────────┐                                │
│  │ 通义千问  │  │ 智谱GLM  │                                │
│  └──────────┘  └──────────┘                                │
└─────────────────────────────────────────────────────────────┘
```

### 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI + Uvicorn |
| 前端 | 微信小程序 + Android (Kotlin) |
| LLM | 通义千问 (Qwen) / 智谱 GLM |
| Agent 架构 | ReAct 模式 + 意图识别微调 |
| 数据存储 | SQLite + Redis (可选) |
| 部署 | 微信云托管 / Docker |

以下环境变量需要自己配置：

```bash
# ========== LLM API 配置（必需） ==========

# 通义千问 API Key（用于意图识别和对话生成）
DASHSCOPE_API_KEY=your_dashscope_api_key

# 智谱 GLM API Key（可选，用于备用模型）
GLM_API_KEY=your_glm_api_key

# ========== 微信小程序配置（必需） ==========

# 微信小程序 AppID
WX_APPID=your_wechat_appid

# 微信小程序 Secret
WX_SECRET=your_wechat_secret

# ========== 系统配置（可选） ==========

# LLM 类型：qwen 或 glm
LLM_TYPE=qwen

# 存储类型：memory 或 redis
STORAGE_TYPE=memory

# 调试模式开关
DEBUG_LOGGING=false
```

**获取 API Key：**
- 通义千问：[阿里云 DashScope](https://dashscope.aliyuncs.com/)
- 智谱 GLM：[智谱开放平台](https://open.bigmodel.cn/)



### 小程序配置

修改 `MiniProgram/config/api.js`：

```javascript
const env = {
  dev: {
    apiBaseUrl: 'http://localhost:8000',
    description: '开发环境'
  },
  prod: {
    apiBaseUrl: 'https://your-domain.com',
    description: '生产环境'
  }
}

const currentEnv = 'dev'  // 开发时使用 dev
```

---



## 📁 项目结构

```
shanghaischool/
├── backend/                    # 后端服务
│   ├── agents/                 # 智能体模块
│   │   ├── school_intro_agent.py       # 学校介绍 Agent
│   │   ├── react_enrollment_agent.py   # ReAct 入学判断 Agent
│   │   └── planner.py                  # 规划器
│   │   └── general_agent.py            # 通用问答 Agent
│   ├── workflow/               # 工作流模块
│   │   ├── Orchestrator.py             # 核心编排器
│   │   ├── Intent.py                   # 意图识别
│   │   ├── agent_dispatcher.py         # Agent 调度器
│   │   ├── enrollment_workflow.py      # 入学判断工作流
│   │   └── react_state.py              # ReAct 状态管理
│   ├── llm/                    # LLM 接口
│   │   ├── base_llm.py                 # LLM 基类
│   │   ├── qwen_llm.py                 # 通义千问实现
│   │   └── glm_llm.py                  # 智谱 GLM 实现
│   ├── memory/                 # 记忆系统
│   │   ├── session_memory.py           # 会话记忆
│   │   ├── user_memory.py              # 用户记忆
│   │   └── memory_extractor.py         # 记忆提取器
│   ├── prompts/                # Prompt 模板
│   │   ├── intent/                      # 意图识别 Prompt
│   │   ├── school_intro/               # 学校介绍 Prompt
│   │   ├── enrollment_judge/           # 入学判断 Prompt
│   │   └── profile_extractor/         # 画像提取 Prompt
│   ├── provider/               # 数据提供者
│   │   ├── SchoolProfileProvider.py    # 学校信息
│   │   ├── SchoolEnrollmentProvider.py # 招生信息
│   │   ├── TownAdmissionNoticeProvider.py # 镇招生公告
│   │   └ SQLiteProvider.py            # SQLite 数据访问
│   ├── tools/                  # Agent 工具
│   │   ├── enrollment_check_tool.py    # 入学检查工具
│   │   └ react_tools.py               # ReAct 工具集
│   ├── routers/                # API 路由
│   │   ├── query.py                    # 查询接口
│   │   ├── school.py                   # 学校接口
│   │   ├── session.py                  # 会话接口
│   │   └── user.py                     # 用户接口
│   ├── core/                   # 核心配置
│   │   └ config.py                    # 配置管理
│   │   └ dependencies.py              # 依赖注入
│   ├── data/                   # 数据目录（闭源，详见下方说明）
│   ├── evaluation/             # 评估系统
│   │   ├── evaluators/                 # 评估器
│   │   ├── llm_judge/                  # LLM 评判
│   │   └ dataset/                      # 评估数据集
│   ├── fastapi_main.py         # FastAPI 入口
│   ├── requirements.txt        # Python 依赖
│   └── DEPLOYMENT.md           # 部署指南
│
├── MiniProgram/                # 微信小程序
│   ├── pages/                  # 页面
│   │   ├── school_list/               # 学校列表
│   │   ├── school_detail/             # 学校详情
│   │   ├── ai/                         # AI 查询
│   │   ├── mine/                       # 我的
│   │   └── feedback/                  # 反馈
│   ├── components/             # 组件
│   │   └ navigation-bar/              # 导航栏
│   ├── config/                 # 配置
│   │   ├── api.js                       # API 配置
│   │   ├── map.js                       # 地图配置
│   ├── utils/                  # 工具
│   │   ├── request.js                  # 请求封装
│   │   ├── util.js                      # 通用工具
│   ├── towxml/                 # Markdown 渲染
│   └ app.json                  # 小程序配置
│   └ app.js                    # 小程序入口
│
├── Android/                    # Android 应用（Kotlin）
│   └ app/src/main/             # 主模块
│   └ build.gradle              # 构建配置
│
└── README.md                   # 项目文档
```





## 📊 数据准备说明（闭源）

### ⚠️ 重要说明

本项目的 `backend/data/` 目录下的数据文件**不随开源代码发布**，属于闭源业务数据。

### 

## 🤝 贡献指南

欢迎贡献代码、提出问题或建议！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 创建 Pull Request

### 代码规范

- Python: 遵循 PEP 8
- 提交信息: 使用约定式提交格式

---

## 📄 许可证

本项目采用 [Apache License 2.0](https://opensource.org/licenses/Apache-2.0) 许可证开源。

```
Copyright 2024 McoyJiang

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
```

---

## 📧 联系方式

- GitHub Issues: [提交问题](https://github.com/McoyJiang/shanghaischool/issues)
- GitHub: [@McoyJiang](https://github.com/McoyJiang)

---

## 🙏 致谢

- [FastAPI](https://fastapi.tiangolo.com/) - 现代高效的 Python Web 框架
- [通义千问](https://dashscope.aliyuncs.com/) - 阿里云大语言模型
- [智谱 AI](https://open.bigmodel.cn/) - GLM 大语言模型
- [微信小程序](https://developers.weixin.qq.com/miniprogram/dev/framework/) - 前端平台