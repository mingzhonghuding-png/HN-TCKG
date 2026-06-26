import json, os, webbrowser, threading, time, sys
import urllib.request
from flask import Flask, jsonify, request, render_template
if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
app = Flask(__name__, template_folder=TEMPLATE_DIR)
DATA_PATH = os.path.join(BASE_DIR, "data.json")
if getattr(sys, 'frozen', False):
    USER_BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    USER_BASE = BASE_DIR
USER_DATA_PATH = os.path.join(USER_BASE, "user_data.json")


nodes = {}
edges = []
llm_config = {}
node_counter = {"C": 32, "P": 14, "D": 14}

def load_data():
    global nodes, edges, node_counter
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    for n in data["nodes"]:
        nodes[n["id"]] = n
    edges[:] = data["edges"]
    # Merge user-added data
    if os.path.exists(USER_DATA_PATH):
        try:
            with open(USER_DATA_PATH, "r", encoding="utf-8") as f:
                ud = json.load(f)
            for n in ud.get("nodes", []):
                nodes[n["id"]] = n
            edges.extend(ud.get("edges", []))
            print(f"[Data] Merged user data: {len(ud.get('nodes',[]))} nodes, {len(ud.get('edges',[]))} edges")
        except: pass
    # Update counters
    for nid in nodes:
        prefix = nid[0]
        num = int(nid[1:])
        if prefix in node_counter and num > node_counter[prefix]:
            node_counter[prefix] = num
    print(f"[Data] Loaded {len(nodes)} nodes, {len(edges)} edges")

load_data()

def save_user_data():
    ud = {"nodes": [], "edges": []}
    saved_ids = set()
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            orig = json.load(f)
        for n in orig["nodes"]:
            saved_ids.add(n["id"])
    except: pass
    for nid, n in nodes.items():
        if nid not in saved_ids:
            ud["nodes"].append(n)
    orig_edge_keys = set()
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            orig = json.load(f)
        for e in orig["edges"]:
            orig_edge_keys.add((e["source"], e["target"], e["relation"]))
    except: pass
    for e in edges:
        key = (e["source"], e["target"], e["relation"])
        if key not in orig_edge_keys:
            ud["edges"].append(e)
    with open(USER_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(ud, f, ensure_ascii=False, indent=2)

# ----- LLM Configuration -----
LLM_PROVIDERS = {
    "deepseek": {"endpoint": "https://api.deepseek.com/chat/completions", "default_model": "deepseek-chat"},
    "qwen": {"endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions", "default_model": "qwen-plus"},
    "openai": {"endpoint": "https://api.openai.com/v1/chat/completions", "default_model": "gpt-4o-mini"},
    "gemini": {"endpoint": "https://generativelanguage.googleapis.com/v1beta/models/", "default_model": "gemini-2.0-flash"},
}

@app.route("/api/llm/config", methods=["GET", "POST"])
def api_llm_config():
    if request.method == "POST":
        data = request.json
        provider = data.get("provider", "").lower()
        if provider not in LLM_PROVIDERS:
            return jsonify({"error": "Unsupported provider"}), 400
        llm_config["provider"] = provider
        llm_config["api_key"] = data.get("api_key", "").strip()
        llm_config["model"] = data.get("model", LLM_PROVIDERS[provider]["default_model"])
        return jsonify({"status": "ok", "provider": provider, "model": llm_config["model"]})
    return jsonify({
        "configured": "api_key" in llm_config and bool(llm_config["api_key"]),
        "provider": llm_config.get("provider"),
        "model": llm_config.get("model")
    })

@app.route("/api/llm/chat", methods=["POST"])
def api_llm_chat():
    if not llm_config.get("api_key"):
        return jsonify({"error": "LLM not configured"}), 400
    data = request.json
    messages = data.get("messages", [])
    provider = llm_config["provider"]
    api_key = llm_config["api_key"]
    model = llm_config.get("model", LLM_PROVIDERS[provider]["default_model"])

    # Build system prompt with KG context
    type_list = {}
    for n in nodes.values():
        t = n["type"]
        if t not in type_list: type_list[t] = []
        type_list[t].append(n["label"])
    kg_summary = "当前知识图谱包含以下数据：\n"
    for t, labs in type_list.items():
        kg_summary += f"\n{t}（{len(labs)}个）：{', '.join(labs[:10])}"
        if len(labs) > 10: kg_summary += f" 等共{len(labs)}个"
    kg_summary += f"\n\n共有 {len(edges)} 条关系（患有/遭受）"
    kg_summary += "\n\n用户可以通过对话查询作物的常见病虫害、病虫害危害哪些作物，以及病虫害的防治方法。请根据你的农业知识提供专业的防治建议。"

    system_msg = f"你是一个海南热带作物病虫害知识图谱助手。{kg_summary}\n请用中文回答，用自然的对话风格，就像朋友聊天一样。禁止使用任何markdown格式（不要加粗、列表符号、标题等），直接输出纯文本。回答专业但平实，结合知识图谱中的数据进行说明。"

    full_messages = [{"role": "system", "content": system_msg}] + messages
    body = json.dumps({"model": model, "messages": full_messages, "temperature": 0.7}).encode("utf-8")

    try:
        if provider == "gemini":
            gemini_body = json.dumps({"contents": [{"role": "user" if m["role"]=="user" else "model", "parts": [{"text": m["content"]}]} for m in full_messages]}).encode("utf-8")
            url = f"{LLM_PROVIDERS['gemini']['endpoint']}{model}:generateContent?key={api_key}"
            req = urllib.request.Request(url, data=gemini_body, headers={"Content-Type": "application/json"})
            resp = urllib.request.urlopen(req, timeout=60)
            result = json.loads(resp.read())
            reply = result["candidates"][0]["content"]["parts"][0]["text"]
        else:
            req = urllib.request.Request(LLM_PROVIDERS[provider]["endpoint"], data=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
            resp = urllib.request.urlopen(req, timeout=60)
            result = json.loads(resp.read())
            reply = result["choices"][0]["message"]["content"]
        return jsonify({"reply": reply})
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        err_msg = str(e) or repr(e)
        print(f"[LLM Error] {err_msg}\n{tb}")
        return jsonify({"error": err_msg, "detail": tb[-300:] if len(tb)>300 else tb}), 500
 
# ----- KG Management -----
@app.route("/api/kg/node", methods=["POST"])
def api_kg_add_node():
    data = request.json
    label = data.get("label", "").strip()
    ntype = data.get("type", "").strip()
    desc = data.get("description", "").strip()
    if not label or not ntype:
        return jsonify({"error": "label and type required"}), 400
    prefix_map = {"热带水果": "C", "热带经济作物": "C", "热带药用作物": "C", "虫害": "P", "病害": "D"}
    pref = prefix_map.get(ntype, "C")
    node_counter[pref] = node_counter.get(pref, 0) + 1
    nid = f"{pref}{node_counter[pref]:03d}"
    node = {"id": nid, "label": label, "type": ntype, "description": desc or f"用户添加的{ntype}：{label}"}
    nodes[nid] = node
    save_user_data()
    return jsonify({"status": "ok", "node": node})

@app.route("/api/kg/edge", methods=["POST"])
def api_kg_add_edge():
    data = request.json
    src, tgt, rel = data.get("source"), data.get("target"), data.get("relation")
    if not src or not tgt or not rel:
        return jsonify({"error": "source, target, relation required"}), 400
    if src not in nodes or tgt not in nodes:
        return jsonify({"error": "source or target node not found"}), 400
    edge = {"source": src, "target": tgt, "relation": rel}
    edges.append(edge)
    save_user_data()
    return jsonify({"status": "ok", "edge": edge})

@app.route("/api/kg/data")
def api_kg_data():
    return jsonify({"nodes": list(nodes.values()), "edges": edges})

@app.route("/api/nodes")
def api_nodes():
    return jsonify(list(nodes.values()))

@app.route("/api/edges")
def api_edges():
    return jsonify(edges)

@app.route("/api/node/<node_id>")
def api_node_detail(node_id):
    node = nodes.get(node_id)
    if not node:
        return jsonify({"error": "Node not found"}), 404
    conns = []
    for e in edges:
        if e["source"] == node_id:
            target = nodes.get(e["target"])
            if target:
                conns.append({"direction": "out", "target": target, "relation": e["relation"]})
        elif e["target"] == node_id:
            source = nodes.get(e["source"])
            if source:
                conns.append({"direction": "in", "source": source, "relation": e["relation"]})
    return jsonify({"node": node, "connections": conns})

@app.route("/api/search")
def api_search():
    q = request.args.get("q", "").strip().lower()
    if not q:
        return jsonify(list(nodes.values()))
    results = []
    for n in nodes.values():
        if q in n["label"].lower() or q in n["description"].lower():
            results.append(n)
    return jsonify(results)

@app.route("/api/stats")
def api_stats():
    type_count = {}
    for n in nodes.values():
        t = n["type"]
        type_count[t] = type_count.get(t, 0) + 1
    return jsonify({"total_nodes": len(nodes), "total_edges": len(edges), "type_count": type_count})

@app.route("/")
def index():
    return render_template("index.html")

def open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == "__main__":
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        threading.Thread(target=open_browser, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=False)
