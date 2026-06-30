"""
app.py - AI 知识库
"""

import os, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
import streamlit as st
import streamlit.components.v1 as components

# ── 读 .env ─────────────────────────────────────────────
_env = os.path.join(os.environ.get("HERMES_HOME", os.path.expanduser("~/AppData/Local/hermes")), ".env")
if os.path.exists(_env):
    with open(_env) as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k, v)

from kb import import_all, delete_all, search, all_chunks, count, doc_list, delete_doc
from llm_engine import ask, chat, summarize, extract_keypoints, generate_mindmap

# ── Session ────────────────────────────────────────────
for k in ["chat", "summary", "keypoints", "mm_html", "mm_md"]:
    if k not in st.session_state:
        st.session_state[k] = None if k != "chat" else []

# ── 页面 ───────────────────────────────────────────────
st.set_page_config(page_title=" 知识库", layout="wide")
st.sidebar.title("📚  知识库")

# 上传
st.sidebar.header("📤 上传文件")
files = st.sidebar.file_uploader("选择 PDF/Word/Markdown", type=["pdf","docx","doc","md","markdown"], accept_multiple_files=True)
if files:
    for f in files:
        p = os.path.join(os.path.dirname(__file__), "docs", f.name)
        with open(p, "wb") as fh:
            fh.write(f.getbuffer())
    st.sidebar.success(f"已保存 {len(files)} 个文件，点击下方按钮导入")

# 文档列表 + 导入
docs = doc_list()
if docs:
    if st.sidebar.button("📥 导入到知识库", use_container_width=True):
        n = import_all()
        if n:
            st.sidebar.success(f"已导入 {n} 个片段")
        else:
            st.sidebar.warning("没有提取到内容")
    
    with st.sidebar.expander("删除文档"):
        for f in docs:
            if st.button(f"🗑️ {f[:25]}", key=f"d_{f}"):
                delete_doc(f)
                delete_all()
                if [d for d in doc_list() if d != f]:
                    import_all()
        if st.button("🗑️ 删除全部"):
            import shutil
            shutil.rmtree(os.path.join(os.path.dirname(__file__), "docs"), ignore_errors=True)
            os.makedirs(os.path.join(os.path.dirname(__file__), "docs"), exist_ok=True)
            delete_all()

st.sidebar.markdown("---")
n = count()
st.sidebar.info(f"片段数: {n}" + (f" | 文档: {len(docs)}" if docs else ""))

# ── 主界面 ─────────────────────────────────────────────
st.markdown("# 🧠  知识库")
t1, t2, t3, t4 = st.tabs(["💬 问答", "📝 总结", "🎯 划重点", "🧠 思维导图"])

# ── 问答 ──────────────────────────────────────────────
with t1:
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("s"):
                with st.expander("📎 来源"):
                    for s in m["s"]:
                        st.caption(f"- {s}")
    if st.button("🗑️ 清空对话"):
        st.session_state.chat = []
    if q := st.chat_input("提问"):
        with st.chat_message("user"):
            st.markdown(q)
        st.session_state.chat.append({"role": "user", "content": q, "s": []})
        with st.spinner(""):
            r = search(q, 5)
            if not r:
                a = "知识库为空，请先上传文档"
                with st.chat_message("assistant"):
                    st.markdown(a)
                st.session_state.chat.append({"role": "assistant", "content": a, "s": []})
            else:
                # 组装上下文：检索片段 + 最近的对话历史
                ctx = "\n\n".join(f"[片段{i+1}] {c['text']}" for i, c in enumerate(r))
                
                # 收集最近 6 条对话（不含本次 user 消息 和 最后一条 assistant）
                recent = st.session_state.chat[-7:-1]  # 去掉刚加的 user
                msgs = [{"role": m["role"], "content": m["content"]} for m in recent]
                
                # 把上下文和问题拼成一条 system 消息
                sys_content = f"以下是与用户的对话历史，请结合最新检索到的文档内容回答问题。\n\n检索到的文档内容：\n{ctx}"
                full_msgs = [{"role": "system", "content": sys_content}] + msgs + [{"role": "user", "content": q}]
                
                ans = chat(full_msgs)
                resp = {"answer": ans, "sources": [c["metadata"].get("source","") for c in r]}

                with st.chat_message("assistant"):
                    st.markdown(resp["answer"])
                    if resp["sources"]:
                        with st.expander("📎 来源"):
                            for s in resp["sources"]:
                                st.caption(f"- {s}")
                    with st.expander("🔗 原文"):
                        for i, c in enumerate(r):
                            m = c.get("metadata", {})
                            src = m.get("source","?")
                            pg = m.get("page","")
                            lbl = f"{src}" + (f" (第{pg}页)" if pg else "")
                            st.caption(f"**{i+1}** {lbl}")
                            st.text(c["text"][:300])
                st.session_state.chat.append({"role": "assistant", "content": resp["answer"], "s": resp["sources"]})

# ── 总结 ──────────────────────────────────────────────
with t2:
    c = all_chunks(50)
    if not c:
        st.info("知识库为空")
    else:
        sc = sorted(c, key=lambda x: (x["metadata"].get("source",""), x["metadata"].get("page","")))
        st.caption(f"共 {len(sc)} 个片段")
        if st.button("📝 生成总结"):
            txt = "\n\n".join(x["text"] for x in sc)
            if len(txt) > 10000:
                txt = txt[:10000] + "\n\n[截取]"
            with st.spinner(""):
                st.session_state.summary = summarize(txt)
        if st.session_state.summary:
            st.markdown(st.session_state.summary)
            st.download_button("📥 下载", st.session_state.summary, file_name="summary.md")

# ── 划重点 ────────────────────────────────────────────
with t3:
    c = all_chunks(50)
    if not c:
        st.info("知识库为空")
    else:
        sc = sorted(c, key=lambda x: (x["metadata"].get("source",""), x["metadata"].get("page","")))
        st.caption(f"共 {len(sc)} 个片段")
        if st.button("🎯 提取重点"):
            txt = "\n\n".join(x["text"] for x in sc)
            if len(txt) > 12000:
                txt = txt[:12000] + "\n\n[截取]"
            with st.spinner(""):
                st.session_state.keypoints = extract_keypoints(txt)
        if st.session_state.keypoints:
            st.markdown(st.session_state.keypoints)
            st.download_button("📥 下载", st.session_state.keypoints, file_name="keypoints.md")

# ── 思维导图 ──────────────────────────────────────────
with t4:
    c = all_chunks(50)
    if not c:
        st.info("知识库为空")
    else:
        sc = sorted(c, key=lambda x: (x["metadata"].get("source",""), x["metadata"].get("page","")))
        st.caption(f"共 {len(sc)} 个片段")
        if st.button("🧠 生成"):
            txt = "\n\n".join(x["text"] for x in sc)
            if len(txt) > 12000:
                txt = txt[:12000] + "\n\n[截取]"
            with st.spinner(""):
                md = generate_mindmap(txt)
            html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8">
<script src="https://cdn.jsdelivr.net/npm/markmap-autoloader"></script>
<script src="https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"></script>
<style>body{{margin:0}}#mc{{width:100%;min-height:500px;padding:10px}}.markmap{{width:100%;min-height:500px}}</style></head>
<body><div id="mc"><div class="markmap"><script type="text/template">{md}</script></div></div>
<div style="text-align:center;margin-top:10px">
<button onclick="html2canvas(document.getElementById('mc'),{{scale:3,useCORS:true,backgroundColor:'#fff'}}).then(c=>{{var a=document.createElement('a');a.download='mindmap.png';a.href=c.toDataURL('image/png');a.click()}})" style="padding:8px 20px;cursor:pointer;background:#4CAF50;color:#fff;border:none;border-radius:4px">📥 下载 PNG</button></div></body></html>"""
            st.session_state.mm_html = html
            st.session_state.mm_md = md
        
        if st.session_state.mm_html:
            components.html(st.session_state.mm_html, height=650, scrolling=True)
            with st.expander("源码"):
                st.markdown(f"```markdown\n{st.session_state.mm_md}\n```")
