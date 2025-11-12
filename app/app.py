import os, time, uuid, random, json
from typing import List, Dict, Any, Optional
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import pandas as pd

# ==================== PATHS ====================
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(APP_DIR, "data")
DATA_PATH = os.path.join(DATA_DIR, "quiz_questions.csv")
SCORES_PATH = os.path.join(DATA_DIR, "scores.json")

# ==================== FLASK SETUP ====================
app = Flask(__name__, static_folder="static", static_url_path="/static")
CORS(app)

# ==================== HELPERS ====================
def normalize_difficulty(x: str) -> str:
    if not isinstance(x, str):
        return "easy"
    x = x.strip().lower()
    if x in ("easy", "e", "beginner"): return "easy"
    if x in ("medium", "m", "normal"): return "medium"
    if x in ("hard", "h", "difficult", "advanced"): return "hard"
    return "easy"

def parse_incorrect(ans):
    if ans is None: return []
    if isinstance(ans, list): return [str(a) for a in ans]
    s = str(ans).strip()
    if (s.startswith('[') and s.endswith(']')):
        try:
            arr = json.loads(s); return [str(a) for a in arr]
        except Exception:
            pass
    return [a.strip() for a in s.split('|') if a.strip()]

def load_df():
    """Load quiz questions dataset safely."""
    if not os.path.exists(DATA_PATH):
        print("⚠️ Warning: quiz_questions.csv not found in data/.")
        return pd.DataFrame(columns=["category", "difficulty", "question", "correct_answer", "incorrect_answers"])
    try:
        df = pd.read_csv(DATA_PATH, encoding='utf-8')
        cols = {c.lower(): c for c in df.columns}
        def get_col(opts: List[str]):
            for n in opts:
                if n in cols: return cols[n]
            return None
        cat_col = get_col(["category","genre","topic"])
        dif_col = get_col(["difficulty","level"])
        q_col   = get_col(["question","prompt","text"])
        ca_col  = get_col(["correct_answer","correct","answer"])
        ia_col  = get_col(["incorrect_answers","incorrect","wrong_answers","options"])
        if not all([cat_col,dif_col,q_col,ca_col,ia_col]):
            raise RuntimeError("CSV must have columns: category, difficulty, question, correct_answer, incorrect_answers")
        df = df[[cat_col,dif_col,q_col,ca_col,ia_col]].dropna().copy()
        df.rename(columns={cat_col:"category", dif_col:"difficulty", q_col:"question", ca_col:"correct_answer", ia_col:"incorrect_answers"}, inplace=True)
        df["category"] = df["category"].astype(str).str.strip()
        df["difficulty"] = df["difficulty"].apply(normalize_difficulty)
        df["incorrect_answers"] = df["incorrect_answers"].apply(parse_incorrect)
        df["qid"] = df.apply(lambda r: uuid.uuid5(uuid.NAMESPACE_DNS, f"{r['category']}|{r['question']}|{r['correct_answer']}").hex, axis=1)
        print(f"✅ Loaded {len(df)} quiz questions")
        return df
    except Exception as e:
        print("⚠️ Data loading failed:", e)
        return pd.DataFrame()

df = load_df()

# ==================== GAME LOGIC ====================
sessions: Dict[str, Dict[str, Any]] = {}

def to_question_row(row: pd.Series) -> Dict[str, Any]:
    question_text = str(row["question"])
    correct = str(row["correct_answer"]).strip()
    inc_raw = row["incorrect_answers"]
    incorrect = inc_raw if isinstance(inc_raw, list) else [a.strip() for a in str(inc_raw).split("|") if a.strip()]
    if set(map(str.lower, incorrect)) == {"true","false"} or len(incorrect) == 1:
        choices = ["True","False"]
        if correct.lower() not in ("true","false"): correct = "True"
    else:
        choices = list(set(incorrect + [correct]))  # remove duplicates
    random.shuffle(choices)
    return {"id": row["qid"], "category": str(row["category"]), "difficulty": str(row["difficulty"]),
            "question": question_text, "choices": choices}

def new_session(category: Optional[str], onboarding:int=3, name:str="Player", gender:str="other") -> str:
    token = uuid.uuid4().hex
    sessions[token] = {"created_at": time.time(), "name": name.strip()[:20] or "Player",
                       "gender": gender if gender in ("female","male","other") else "other",
                       "category": category if category and str(category).lower()!="mixed" else None,
                       "asked": [], "history": [], "onboarding_left": max(0,onboarding), "skill": 0.0}
    return token

def pick_pool(sess) -> pd.DataFrame:
    pool = df
    if sess.get("category"): pool = pool[pool["category"] == sess["category"]]
    return pool

def choose_difficulty(sess) -> str:
    if sess["onboarding_left"] > 0: return "easy"
    s = sess.get("skill",0.0)
    if s < -0.5: return "easy"
    elif s < 0.8: return "medium"
    else: return "hard"

def next_question(token: str, prefer_category: Optional[str]=None, force_difficulty: Optional[str]=None):
    if df is None or df.empty: return None
    sess = sessions.get(token)
    if not sess: return None
    dif = force_difficulty or choose_difficulty(sess)
    pool = pick_pool(sess)
    if prefer_category:
        pref = pool[(pool["category"].str.lower()==str(prefer_category).lower())]
        pref = pref[(pref["difficulty"]==dif) & (~pref["qid"].isin(sess["asked"]))]
        if pref.empty:
            pref = pool[(pool["category"].str.lower()==str(prefer_category).lower()) & (~pool["qid"].isin(sess["asked"]))]
        if not pref.empty:
            row = pref.sample(1).iloc[0]
            q = to_question_row(row)
            sess["asked"].append(q["id"]); sess["current_qid"]=q["id"]; sess["current_q_started"]=time.time()
            return q
    pool = pool[(pool["difficulty"]==dif) & (~pool["qid"].isin(sess["asked"]))]
    if pool.empty:
        pool = pick_pool(sess); pool = pool[~pool["qid"].isin(sess["asked"])]
        if pool.empty: return None
    row = pool.sample(1).iloc[0]; q = to_question_row(row)
    sess["asked"].append(q["id"]); sess["current_qid"]=q["id"]; sess["current_q_started"]=time.time()
    return q

def record_answer(token: str, qid: str, answer: Optional[str], time_ms: Optional[int]):
    if df is None or df.empty: return None
    sess = sessions.get(token)
    if not sess: return None
    row = df[df["qid"]==qid]
    if row.empty: return None
    row = row.iloc[0]
    correct = (str(answer).strip()==str(row["correct_answer"]).strip()) if answer is not None else False
    sess["skill"] += 0.4 if correct else -0.5
    sess["skill"] = max(-1.5, min(2.0, sess["skill"]))
    if sess["onboarding_left"]>0: sess["onboarding_left"]-=1
    sess["history"].append({"qid":qid,"category":row["category"],"difficulty":row["difficulty"],
                            "answer":answer if answer is not None else "(timeout)",
                            "correct":bool(correct),"ms":int(time_ms or 0)})
    return {"correct":bool(correct),"correct_answer":row["correct_answer"],
            "next_difficulty":choose_difficulty(sess),"skill":sess["skill"]}

def load_scores():
    if not os.path.exists(SCORES_PATH): return []
    try:
        with open(SCORES_PATH,"r",encoding="utf-8") as f: return json.load(f)
    except Exception:
        return []

def save_score(entry: Dict[str, Any]):
    os.makedirs(DATA_DIR, exist_ok=True)
    scores = load_scores(); scores.append(entry)
    scores = sorted(scores, key=lambda x:(-x.get("score",0), -x.get("accuracy",0), -x.get("total",0)))[:500]
    with open(SCORES_PATH,"w",encoding="utf-8") as f:
        json.dump(scores, f, ensure_ascii=False, indent=2)

# ==================== ROUTES ====================
@app.route("/")
def home():
    return send_from_directory(app.static_folder, "index.html")

@app.get("/api/categories")
def categories():
    if df is None or df.empty: return jsonify({"error":"dataset_missing","categories":[]}), 503
    cats = sorted(df["category"].dropna().unique().tolist())
    return jsonify({"categories":["Mixed"]+cats})

@app.post("/api/start")
def start():
    if df is None or df.empty: return jsonify({"error":"dataset_missing"}), 503
    data = request.get_json(force=True, silent=True) or {}
    token = new_session(data.get("category"), int(data.get("onboarding",3)),
                        (data.get("name") or "Player").strip()[:20], (data.get("gender") or "other").lower())
    q = next_question(token)
    return jsonify({"token":token,"question":q,"profile":{"name":sessions[token]["name"],"gender":sessions[token]["gender"]}})

@app.get("/api/question")
def question():
    if df is None or df.empty: return jsonify({"error":"dataset_missing"}), 503
    token = request.args.get("token"); prefer = request.args.get("prefer"); force_dif = request.args.get("force_difficulty")
    q = next_question(token, prefer_category=prefer, force_difficulty=force_dif)
    return jsonify({"question": q})

@app.post("/api/answer")
def answer():
    if df is None or df.empty: return jsonify({"error":"dataset_missing"}), 503
    data = request.get_json(force=True, silent=True) or {}
    result = record_answer(data.get("token"), data.get("qid"), data.get("answer"), data.get("ms"))
    return jsonify({"result": result})

@app.get("/api/summary")
def summary():
    token = request.args.get("token"); sess = sessions.get(token)
    if not sess: return jsonify({"error":"invalid token"}), 400
    hist = sess["history"]; total = len(hist); correct = sum(1 for h in hist if h["correct"])
    acc = (correct/total*100.0) if total else 0.0
    by_diff = {}
    for h in hist:
        key = h.get("difficulty","unknown")
        by_diff.setdefault(key, {"total":0, "correct":0})
        by_diff[key]["total"] += 1
        by_diff[key]["correct"] += 1 if h.get("correct") else 0
    for d, s in by_diff.items():
        s["accuracy"] = (s["correct"]/s["total"]*100.0) if s["total"] else 0.0
    return jsonify({"total": total, "correct": correct, "accuracy": acc, "by_difficulty": by_diff,
                    "skill": sess.get("skill",0.0), "name": sess.get("name","Player"), "gender": sess.get("gender","other")})

@app.post("/api/submit_score")
def submit_score():
    data = request.get_json(force=True, silent=True) or {}
    entry = {"id": uuid.uuid4().hex, "name": (data.get("name") or "Player").strip()[:20],
             "score": int(data.get("score") or 0), "accuracy": float(data.get("accuracy") or 0.0),
             "total": int(data.get("total") or 0), "skill": float(data.get("skill") or 0.0), "timestamp": int(time.time())}
    save_score(entry)
    return jsonify({"ok": True, "entry": entry})

@app.get("/api/leaderboard")
def leaderboard(): 
    return jsonify({"scores": load_scores()[:20]})

# ==================== MAIN ====================
if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    port = int(os.environ.get("PORT", "5000"))
    print(f"🚀 Quizz Upp! Backend running on http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
