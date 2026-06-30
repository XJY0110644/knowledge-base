"""
llm_engine.py - 硅基流动 LLM 问答
"""

import os
from openai import OpenAI
from typing import List, Dict

MODEL = "deepseek-ai/DeepSeek-V3.2"
BASE_URL = "https://api.siliconflow.cn/v1"

_client = None
def _llm():
    global _client
    if _client is None:
        k = os.environ.get("SILICONFLOW_API_KEY", "")
        if not k:
            raise ValueError("SILICONFLOW_API_KEY 未设置")
        _client = OpenAI(api_key=k, base_url=BASE_URL)
    return _client

def _call(system, user, max_tokens=2048):
    r = _llm().chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens, temperature=0.3)
    return r.choices[0].message.content.strip()

QA_SYS = """你是一个专业的学术助手。根据提供的参考材料，准确回答用户的问题。
要求：
1. 只基于参考材料回答，不要编造
2. 如果参考材料不足以回答，说明缺少什么信息
3. 引用参考来源（标注文档名和页码）
4. 回答要简洁、准确、有条理"""

SUMMARY_SYS = """你是文档摘要专家。请对以下内容进行精炼总结：
- 核心观点（3-5点）
- 关键术语和定义
- 逻辑结构（并列/因果/递进）
输出格式：Markdown 列表"""

KEYPOINTS_SYS = """你是知识点提取专家。请从以下内容中提取重点：
1. 必须掌握的核心概念（3-5个）
2. 容易混淆的知识点
3. 常见考点/面试题
输出格式：Markdown"""

MINDMAP_SYS = """根据参考材料生成 Markdown 思维导图。
直接输出 Markdown 列表，不要额外说明。
只写思维导图内容，不要写"无法构建"或"建议"。
格式：
# 主题
- 一级节点
  - 二级节点
    - 三级节点"""

def ask(query, chunks):
    parts = []
    srcs = set()
    for i, c in enumerate(chunks):
        m = c.get("metadata", {})
        s = m.get("source", "未知")
        p = m.get("page", "")
        ps = f" (第{p}页)" if p else ""
        srcs.add(f"{s}{ps}" if p else s)
        parts.append(f"[片段{i+1} 来自 {s}{ps}]\n{c['text']}")
    ctx = "\n\n".join(parts)
    ans = _call(QA_SYS, f"参考材料：\n{ctx}\n\n用户问题：{query}")
    return {"answer": ans, "sources": list(srcs)}

def chat(messages):
    """多轮对话，messages 已包含 system 消息"""
    r = _llm().chat.completions.create(
        model=MODEL,
        messages=messages,
        max_tokens=2048, temperature=0.3)
    return r.choices[0].message.content.strip()

def summarize(text):
    return _call(SUMMARY_SYS, text, 1536)

def extract_keypoints(text):
    return _call(KEYPOINTS_SYS, text, 1536)

def generate_mindmap(text):
    return _call(MINDMAP_SYS, text, 2048)
