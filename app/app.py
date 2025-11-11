import os, time, uuid, random, json
from typing import List, Dict, Any, Optional
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import pandas as pd
import numpy as np
from collections import defaultdict, deque

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(APP_DIR, "data", "quiz_questions.csv")
SCORES_PATH = os.path.join(APP_DIR, "data", "scores.json")
ML_MODEL_PATH = os.path.join(APP_DIR, "data", "user_patterns.json")

app = Flask(__name__, static_folder="static", static_url_path="/static")
CORS(app)

# ==================== ML MODEL ====================
class QuestionRecommender:
    """ML-based question recommendation engine"""
    
    def __init__(self):
        self.user_patterns = defaultdict(lambda: {
            'performance_by_category': defaultdict(lambda: {'correct': 0, 'total': 0}),
            'performance_by_difficulty': defaultdict(lambda: {'correct': 0, 'total': 0}),
            'avg_response_time': defaultdict(list),  # by difficulty
            'question_history': [],  # last 10 questions
            'weak_categories': [],
            'strong_categories': [],
            'preferred_difficulty': 'easy'
        })
        self.load_patterns()
    
    def load_patterns(self):
        """Load saved user patterns"""
        if os.path.exists(ML_MODEL_PATH):
            try:
                with open(ML_MODEL_PATH, 'r') as f:
                    saved = json.load(f)
                    for user_id, data in saved.items():
                        self.user_patterns[user_id] = data
            except Exception as e:
                print(f"Error loading ML patterns: {e}")
    
    def save_patterns(self):
        """Save user patterns to disk"""
        try:
            with open(ML_MODEL_PATH, 'w') as f:
                json.dump(dict(self.user_patterns), f, indent=2)
        except Exception as e:
            print(f"Error saving ML patterns: {e}")
    
    def update_user_pattern(self, token: str, question_data: Dict, correct: bool, time_ms: int):
        """Update user pattern after each answer"""
        pattern = self.user_patterns[token]
        
        category = question_data['category']
        difficulty = question_data['difficulty']
        
        # Update category performance
        pattern['performance_by_category'][category]['total'] += 1
        if correct:
            pattern['performance_by_category'][category]['correct'] += 1
        
        # Update difficulty performance
        pattern['performance_by_difficulty'][difficulty]['total'] += 1
        if correct:
            pattern['performance_by_difficulty'][difficulty]['correct'] += 1
        
        # Track response time
        pattern['avg_response_time'][difficulty].append(time_ms)
        if len(pattern['avg_response_time'][difficulty]) > 20:
            pattern['avg_response_time'][difficulty].pop(0)
        
        # Update question history (keep last 10)
        pattern['question_history'].append({
            'qid': question_data['qid'],
            'category': category,
            'difficulty': difficulty,
            'correct': correct
        })
        if len(pattern['question_history']) > 10:
            pattern['question_history'].pop(0)
        
        # Analyze performance to find weak/strong categories
        self._analyze_categories(pattern)
        
        # Determine preferred difficulty
        self._determine_preferred_difficulty(pattern)
        
        self.save_patterns()
    
    def _analyze_categories(self, pattern: Dict):
        """Identify weak and strong categories"""
        category_scores = {}
        for cat, perf in pattern['performance_by_category'].items():
            if perf['total'] >= 3:  # Need at least 3 questions
                accuracy = perf['correct'] / perf['total']
                category_scores[cat] = accuracy
        
        if category_scores:
            sorted_cats = sorted(category_scores.items(), key=lambda x: x[1])
            pattern['weak_categories'] = [c for c, s in sorted_cats[:3] if s < 0.6]
            pattern['strong_categories'] = [c for c, s in sorted_cats[-3:] if s > 0.7]
    
    def _determine_preferred_difficulty(self, pattern: Dict):
        """Determine user's current skill level"""
        recent = pattern['question_history'][-5:]  # Last 5 questions
        if len(recent) < 3:
            pattern['preferred_difficulty'] = 'easy'
            return
        
        correct_count = sum(1 for q in recent if q['correct'])
        accuracy = correct_count / len(recent)
        
        if accuracy >= 0.8:
            pattern['preferred_difficulty'] = 'hard'
        elif accuracy >= 0.6:
            pattern['preferred_difficulty'] = 'medium'
        else:
            pattern['preferred_difficulty'] = 'easy'
    
    def get_next_question_smart(self, token: str, df: pd.DataFrame, asked_qids: List[str]) -> Optional[pd.Series]:
        """ML-powered question selection"""
        pattern = self.user_patterns[token]
        
        # Filter out already asked questions
        available = df[~df['qid'].isin(asked_qids)]
        
        if available.empty:
            return None
        
        # Step 1: Decide strategy (70% adaptive, 20% weak category, 10% random exploration)
        rand = random.random()
        
        if rand < 0.7:  # Adaptive difficulty
            difficulty = pattern['preferred_difficulty']
            candidates = available[available['difficulty'] == difficulty]
            
            # If not enough questions at preferred difficulty, broaden search
            if len(candidates) < 5:
                candidates = available
        
        elif rand < 0.9 and pattern['weak_categories']:  # Focus on weak categories
            weak_cat = random.choice(pattern['weak_categories'])
            candidates = available[available['category'] == weak_cat]
            
            if candidates.empty:
                candidates = available
        
        else:  # Random exploration (discover new patterns)
            candidates = available
        
        # Step 2: Apply diversity filter - avoid recently seen categories/difficulties
        if len(pattern['question_history']) >= 3:
            recent_categories = [q['category'] for q in pattern['question_history'][-3:]]
            recent_difficulties = [q['difficulty'] for q in pattern['question_history'][-3:]]
            
            # Try to avoid repetition
            diverse = candidates[
                ~candidates['category'].isin(recent_categories) | 
                ~candidates['difficulty'].isin(recent_difficulties)
            ]
            
            if not diverse.empty:
                candidates = diverse
        
        # Step 3: Final selection with slight randomness
        if len(candidates) > 1:
            # Add slight preference for categories with fewer attempts
            category_attempts = {cat: data['total'] 
                               for cat, data in pattern['performance_by_category'].items()}
            
            candidates = candidates.copy()
            candidates['weight'] = candidates['category'].apply(
                lambda c: 1.0 / (category_attempts.get(c, 0) + 1)
            )
            
            # Weighted random selection
            weights = candidates['weight'].values
            weights = weights / weights.sum()
            
            selected_idx = np.random.choice(candidates.index, p=weights)
            return candidates.loc[selected_idx]
        
        return candidates.iloc[0] if not candidates.empty else None

# Initialize ML recommender
recommender = QuestionRecommender()

# ==================== EXISTING FUNCTIONS (MODIFIED) ====================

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
        except Exception: pass
    return [a.strip() for a in s.split('|') if a.strip()]

def load_df():
    if not os.path.exists(DATA_PATH):
        raise RuntimeError("Missing data/quiz_questions.csv")
    df = pd.read_csv(DATA_PATH)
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
        raise RuntimeError("CSV must have: category, difficulty, question, correct_answer, incorrect_answers")
    
    df = df[[cat_col,dif_col,q_col,ca_col,ia_col]].dropna().copy()
    df.rename(columns={cat_col:"category", dif_col:"difficulty", q_col:"question", 
                       ca_col:"correct_answer", ia_col:"incorrect_answers"}, inplace=True)
    
    df["category"] = df["category"].astype(str).str.strip()
    df["difficulty"] = df["difficulty"].apply(normalize_difficulty)
    df["incorrect_answers"] = df["incorrect_answers"].apply(parse_incorrect)
    df["qid"] = df.apply(lambda r: uuid.uuid5(uuid.NAMESPACE_DNS, 
                         f"{r['category']}|{r['question']}|{r['correct_answer']}").hex, axis=1)
    
    # Remove exact duplicates based on qid
    df = df.drop_duplicates(subset=['qid'], keep='first')
    
    return df

df = None
try:
    df = load_df()
    print(f"✅ Loaded {len(df)} unique questions")
except Exception as e:
    df = None
    print("DATA WARNING:", e)

def to_question_row(row: pd.Series) -> Dict[str, Any]:
    question_text = str(row["question"])
    correct = str(row["correct_answer"]).strip()
    inc_raw = row["incorrect_answers"]
    incorrect = inc_raw if isinstance(inc_raw, list) else [a.strip() for a in str(inc_raw).split("|") if a.strip()]
    
    # Remove duplicates and filter out correct answer from incorrect list
    incorrect = [i for i in incorrect if i.strip().lower() != correct.strip().lower()]
    
    if set(map(str.lower, incorrect)) == {"true","false"} or len(incorrect) == 1:
        choices = ["True","False"]
        if correct.lower() not in ("true","false"): correct = "True"
    else:
        choices = list(set(incorrect + [correct]))  # Remove duplicates
    
    random.shuffle(choices)
    return {
        "id": row["qid"], 
        "category": str(row["category"]), 
        "difficulty": str(row["difficulty"]), 
        "question": question_text, 
        "choices": choices
    }

sessions: Dict[str, Dict[str, Any]] = {}

def new_session(category: Optional[str], onboarding:int=3, name:str="Player", gender:str="other") -> str:
    token = uuid.uuid4().hex
    sessions[token] = {
        "created_at": time.time(), 
        "name": name.strip()[:20] or "Player", 
        "gender": gender if gender in ("female","male","other") else "other",
        "category": category if category and str(category).lower()!="mixed" else None, 
        "asked": [],  # List of question IDs
        "history": [], 
        "onboarding_left": max(0, onboarding), 
        "skill": 0.0,
        "total_questions": len(df) if df is not None else 0,  # Track total available
        "questions_remaining": len(df) if df is not None else 0
    }
    return token

def next_question_ml(token: str) -> Optional[Dict]:
    """ML-powered next question selection"""
    if df is None: 
        return None
    
    sess = sessions.get(token)
    if not sess: 
        return None
    
    # Check if all questions exhausted
    available_count = len(df[~df['qid'].isin(sess['asked'])])
    sess['questions_remaining'] = available_count
    
    if available_count == 0:
        return None  # All questions asked
    
    # Use ML recommender for smart selection
    row = recommender.get_next_question_smart(token, df, sess['asked'])
    
    if row is None:
        return None
    
    q = to_question_row(row)
    sess["asked"].append(q["id"])
    sess["current_qid"] = q["id"]
    sess["current_q_started"] = time.time()
    sess["current_q_data"] = {
        'qid': q['id'],
        'category': q['category'],
        'difficulty': q['difficulty']
    }
    
    return q

def record_answer_ml(token: str, qid: str, answer: Optional[str], time_ms: Optional[int]):
    """Record answer with ML pattern learning"""
    if df is None: 
        return None
    
    sess = sessions.get(token)
    if not sess: 
        return None
    
    row = df[df["qid"]==qid]
    if row.empty: 
        return None
    
    row = row.iloc[0]
    correct = (str(answer).strip()==str(row["correct_answer"]).strip()) if answer is not None else False
    
    # Update traditional skill score
    sess["skill"] += 0.4 if correct else -0.5
    sess["skill"] = max(-1.5, min(2.0, sess["skill"]))
    
    if sess["onboarding_left"] > 0: 
        sess["onboarding_left"] -= 1
    
    # Record in history
    sess["history"].append({
        "qid": qid,
        "category": row["category"],
        "difficulty": row["difficulty"],
        "answer": answer if answer is not None else "(timeout)",
        "correct": bool(correct),
        "ms": int(time_ms or 0)
    })
    
    # ⭐ UPDATE ML MODEL
    if 'current_q_data' in sess:
        recommender.update_user_pattern(
            token, 
            sess['current_q_data'], 
            correct, 
            time_ms or 0
        )
    
    # Get ML-recommended next difficulty
    pattern = recommender.user_patterns[token]
    next_difficulty = pattern['preferred_difficulty']
    
    return {
        "correct": bool(correct),
        "correct_answer": row["correct_answer"],
        "next_difficulty": next_difficulty,
        "skill": sess["skill"],
        "questions_remaining": sess.get('questions_remaining', 0),
        "ml_insights": {
            "weak_categories": pattern['weak_categories'][:2],  # Top 2 weak
            "strong_categories": pattern['strong_categories'][:2],  # Top 2 strong
            "preferred_difficulty": pattern['preferred_difficulty']
        }
    }

# ==================== EXISTING HELPER FUNCTIONS ====================

def load_scores():
    if not os.path.exists(SCORES_PATH): return []
    try:
        with open(SCORES_PATH,"r",encoding="utf-8") as f: return json.load(f)
    except Exception: return []

def save_score(entry: Dict[str, Any]):
    scores = load_scores()
    scores.append(entry)
    scores = sorted(scores, key=lambda x:(-x.get("score",0), -x.get("accuracy",0), -x.get("total",0)))[:500]
    with open(SCORES_PATH,"w",encoding="utf-8") as f:
        json.dump(scores, f, ensure_ascii=False, indent=2)

# ==================== API ROUTES ====================

@app.route("/")
def index(): 
    return send_from_directory(app.static_folder, "index.html")

@app.get("/api/categories")
def categories():
    if df is None: 
        return jsonify({"error":"dataset_missing","categories":[]}), 503
    cats = sorted(df["category"].dropna().unique().tolist())
    return jsonify({"categories": ["Mixed"] + cats})

@app.post("/api/start")
def start():
    if df is None: 
        return jsonify({"error":"dataset_missing"}), 503
    
    data = request.get_json(force=True, silent=True) or {}
    token = new_session(
        data.get("category"), 
        int(data.get("onboarding", 3)), 
        (data.get("name") or "Player").strip()[:20], 
        (data.get("gender") or "other").lower()
    )
    
    q = next_question_ml(token)
    sess = sessions[token]
    
    return jsonify({
        "token": token,
        "question": q,
        "profile": {
            "name": sess["name"],
            "gender": sess["gender"]
        },
        "total_questions": sess['total_questions'],
        "questions_remaining": sess['questions_remaining']
    })

@app.get("/api/question")
def question():
    if df is None: 
        return jsonify({"error":"dataset_missing"}), 503
    
    token = request.args.get("token")
    q = next_question_ml(token)
    
    sess = sessions.get(token)
    remaining = sess['questions_remaining'] if sess else 0
    
    return jsonify({
        "question": q,
        "questions_remaining": remaining
    })

@app.post("/api/answer")
def answer():
    if df is None: 
        return jsonify({"error":"dataset_missing"}), 503
    
    data = request.get_json(force=True, silent=True) or {}
    result = record_answer_ml(
        data.get("token"), 
        data.get("qid"), 
        data.get("answer"), 
        data.get("ms")
    )
    
    return jsonify({"result": result})

@app.get("/api/summary")
def summary():
    token = request.args.get("token")
    sess = sessions.get(token)
    
    if not sess: 
        return jsonify({"error":"invalid token"}), 400
    
    hist = sess["history"]
    total = len(hist)
    correct = sum(1 for h in hist if h["correct"])
    acc = (correct/total*100.0) if total else 0.0
    
    by_diff = {}
    for h in hist:
        key = h.get("difficulty","unknown")
        by_diff.setdefault(key, {"total":0, "correct":0})
        by_diff[key]["total"] += 1
        by_diff[key]["correct"] += 1 if h.get("correct") else 0
    
    for d, s in by_diff.items():
        s["accuracy"] = (s["correct"]/s["total"]*100.0) if s["total"] else 0.0
    
    # Get ML insights
    pattern = recommender.user_patterns.get(token, {})
    
    return jsonify({
        "total": total, 
        "correct": correct, 
        "accuracy": acc, 
        "by_difficulty": by_diff,
        "skill": sess.get("skill", 0.0), 
        "name": sess.get("name", "Player"), 
        "gender": sess.get("gender", "other"),
        "questions_answered": total,
        "questions_total": sess.get('total_questions', 0),
        "ml_insights": {
            "weak_categories": pattern.get('weak_categories', []),
            "strong_categories": pattern.get('strong_categories', []),
            "preferred_difficulty": pattern.get('preferred_difficulty', 'easy')
        }
    })

@app.post("/api/submit_score")
def submit_score():
    data = request.get_json(force=True, silent=True) or {}
    entry = {
        "id": uuid.uuid4().hex, 
        "name": (data.get("name") or "Player").strip()[:20], 
        "score": int(data.get("score") or 0),
        "accuracy": float(data.get("accuracy") or 0.0), 
        "total": int(data.get("total") or 0),
        "skill": float(data.get("skill") or 0.0), 
        "timestamp": int(time.time())
    }
    save_score(entry)
    return jsonify({"ok": True, "entry": entry})

@app.get("/api/leaderboard")
def leaderboard(): 
    return jsonify({"scores": load_scores()[:20]})

# ==================== NEW: ML STATS ENDPOINT ====================

@app.get("/api/ml_stats")
def ml_stats():
    """Get ML model statistics for debugging"""
    token = request.args.get("token")
    
    if token and token in recommender.user_patterns:
        pattern = recommender.user_patterns[token]
        return jsonify({
            "user_pattern": pattern,
            "total_users_tracked": len(recommender.user_patterns)
        })
    
    return jsonify({
        "total_users_tracked": len(recommender.user_patterns),
        "message": "No pattern found for this token"
    })
if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    print(f"🚀 ML-Powered Quiz Backend starting on port {port}")
    print(f"📊 Tracking {len(recommender.user_patterns)} user patterns")
    app.run(host="0.0.0.0", port=port, debug=False)

