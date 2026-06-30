"""
kb.py - 知识库核心：文档解析、向量存储、检索
所有日志写入 storage/kb.log，不影响 Streamlit
"""

import os, re, json, hashlib, math, time
from typing import List, Dict

import chromadb
from chromadb.config import Settings

# ── 路径 ─────────────────────────────────────────────────
BASE = os.path.dirname(__file__)
DOCS_DIR = os.path.join(BASE, "docs")
VDB_DIR = os.path.join(BASE, "vector_db")
LOG_FILE = os.path.join(BASE, "storage", "kb.log")
os.makedirs(DOCS_DIR, exist_ok=True)
os.makedirs(VDB_DIR, exist_ok=True)
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

# ── 日志写文件 ──────────────────────────────────────────
def _log(msg: str):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    except:
        pass

# ── 嵌入 ─────────────────────────────────────────────────
EMBED_DIM = 128

def _hash_embed(text: str) -> List[float]:
    vec = [0.0] * EMBED_DIM
    for word in text.lower().split():
        h = hashlib.md5(word.encode("utf-8")).digest()
        for i in range(min(len(h), EMBED_DIM // 8)):
            vec[(h[i] * 8 + i) % EMBED_DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec] if norm else vec

def embed_texts(texts: List[str]) -> List[List[float]]:
    return [_hash_embed(t) for t in texts]

# ── ChromaDB ────────────────────────────────────────────
_chroma = None
def _db():
    global _chroma
    if _chroma is None:
        _chroma = chromadb.PersistentClient(path=VDB_DIR, settings=Settings(anonymized_telemetry=False))
    return _chroma

def _col(name="knowledge"):
    db = _db()
    try:
        return db.get_collection(name)
    except:
        return db.create_collection(name, metadata={"hnsw:space": "cosine"})

def delete_all():
    try:
        _db().delete_collection("knowledge")
    except:
        pass
    _log("已清空知识库")

# ── PDF 解析 ────────────────────────────────────────────
def parse_pdf(path):
    import fitz
    chunks = []
    doc = fitz.open(path)
    for pno in range(len(doc)):
        page = doc[pno]
        lines = []
        for block in page.get_text("dict")["blocks"]:
            if block["type"] != 0:
                continue
            for line in block["lines"]:
                t = "".join(s["text"] for s in line["spans"]).strip()
                if t:
                    lines.append((line["bbox"][1], t))
        lines.sort(key=lambda x: x[0])
        text = ""
        py = None
        for y, t in lines:
            if py is not None and y - py > 20 and text:
                text += "\n"
            text += (" " if text and not text.endswith("\n") else "") + t
            py = y
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if len(para) < 15:
                continue
            if len(para) > 1000:
                for sub in re.split(r"(?<=[。.!?！？])\s+", para):
                    sub = sub.strip()
                    if len(sub) >= 15:
                        chunks.append({"text": sub, "page": pno + 1, "source": os.path.basename(path)})
            else:
                chunks.append({"text": para, "page": pno + 1, "source": os.path.basename(path)})
    doc.close()
    return chunks

# ── Word 解析 ───────────────────────────────────────────
def parse_docx(path):
    from docx import Document
    return [{"text": p.text.strip(), "page": None, "source": os.path.basename(path)}
            for p in Document(path).paragraphs if len(p.text.strip()) >= 10]

# ── Markdown 解析 ──────────────────────────────────────
def parse_md(path):
    with open(path, encoding="utf-8") as f:
        content = f.read()
    chunks = []
    for sec in re.split(r"(?=^#{1,3}\s)", content, flags=re.MULTILINE):
        sec = sec.strip()
        if len(sec) >= 20:
            chunks.append({"text": sec, "page": None, "source": os.path.basename(path)})
    return chunks

# ── 统一解析 ────────────────────────────────────────────
def parse_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return parse_pdf(path)
    elif ext in (".docx", ".doc"):
        return parse_docx(path)
    elif ext in (".md", ".markdown"):
        return parse_md(path)
    return []

def import_all():
    """扫描 docs 目录，解析所有文件，导入向量库"""
    chunks = []
    for fname in os.listdir(DOCS_DIR):
        ext = os.path.splitext(fname)[1].lower()
        if ext not in (".pdf", ".docx", ".doc", ".md", ".markdown"):
            continue
        fpath = os.path.join(DOCS_DIR, fname)
        try:
            c = parse_file(fpath)
            chunks.extend(c)
            _log(f"[OK] {fname}: {len(c)} 段")
        except Exception as e:
            _log(f"[ERR] {fname}: {e}")
    if not chunks:
        _log("没有找到可导入的内容")
        return 0
    texts = [c["text"] for c in chunks]
    meta = [{"page": str(c.get("page","")), "source": c.get("source","")} for c in chunks]
    ids = [f"k_{i}" for i in range(len(chunks))]
    _log(f"生成 {len(texts)} 条嵌入...")
    emb = embed_texts(texts)
    col = _col()
    # 清空旧数据再导入
    try:
        col.delete(where={})
    except:
        pass
    col.add(ids=ids, embeddings=emb, documents=texts, metadatas=meta)
    _log(f"已导入 {len(chunks)} 个片段")
    return len(chunks)

# ── 检索 ─────────────────────────────────────────────────
def search(query, k=5):
    try:
        col = _col()
        qv = embed_texts([query])[0]
        r = col.query(query_embeddings=[qv], n_results=k)
        hits = []
        if r["ids"] and r["ids"][0]:
            for i in range(len(r["ids"][0])):
                hits.append({
                    "text": r["documents"][0][i],
                    "score": r["distances"][0][i] if r.get("distances") else None,
                    "metadata": r["metadatas"][0][i] if r.get("metadatas") else {},
                })
        return hits
    except:
        return []

def all_chunks(limit=50):
    try:
        col = _col()
        n = col.count()
        if n == 0:
            return []
        r = col.get(limit=min(n, limit))
        return [{"text": r["documents"][i], "metadata": r["metadatas"][i] if r.get("metadatas") else {}}
                for i in range(len(r["ids"]))]
    except:
        return []

def count():
    try:
        return _col().count()
    except:
        return 0

def doc_list():
    files = []
    if os.path.exists(DOCS_DIR):
        for ext in ("*.pdf", "*.docx", "*.doc", "*.md", "*.markdown"):
            import glob
            files.extend(glob.glob(os.path.join(DOCS_DIR, ext)))
    return sorted(os.path.basename(p) for p in files)

def delete_doc(fname):
    fpath = os.path.join(DOCS_DIR, fname)
    if os.path.exists(fpath):
        os.remove(fpath)
        _log(f"已删除文件: {fname}")
        return True
    return False
