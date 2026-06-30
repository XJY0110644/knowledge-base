# AI 知识库

基于 RAG（检索增强生成）的本地知识库系统。上传 PDF / Word / Markdown 文档，即可提问、总结、划重点、生成思维导图。

## 功能

- 文档解析：PDF 双栏论文 / Word / Markdown
- 语义检索：基于 ChromaDB 的向量搜索
- 多轮对话：追着上下文提问
- 文档总结、划重点、思维导图（可视化 + 下载 PNG）
- 完全离线嵌入（无需 GPU / 网络）
- 所有数据持久化，重启不丢失

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 启动
streamlit run app.py --server.port 8501
```

浏览器打开 `http://localhost:8501`

## 使用流程

1. 侧边栏上传文档
2. 点击"导入到知识库"
3. 问答 Tab 提问
4. 总结 / 划重点 / 思维导图 Tab 自动生成

## 技术栈

| 组件 | 技术 |
|---|---|
| 前端 | Streamlit |
| 向量数据库 | ChromaDB（持久化） |
| 嵌入 | 本地哈希嵌入（零依赖） |
| LLM | 硅基流动 DeepSeek-V3.2 |
| PDF 解析 | PyMuPDF |
| Word 解析 | python-docx |

## 项目结构

```
D:\RAG\
├── app.py              # Streamlit 前端
├── kb.py               # 核心逻辑（解析+向量+检索）
├── llm_engine.py       # LLM 调用
├── requirements.txt    # 依赖
├── start.bat           # 一键启动
├── docs/               # 上传的文档
├── vector_db/          # 向量数据库（自动生成）
└── storage/            # 日志、缓存（自动生成）
```

## 注意事项

- 使用前需在 `.env` 中配置 `SILICONFLOW_API_KEY`
- 日志写入 `storage/kb.log`，不输出到控制台
- 仅支持 Windows（路径硬编码为 Windows 格式）
