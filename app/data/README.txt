# 📚 QUIZZ UPP!! — Dataset README

This folder contains the quiz data and learning memory used by **QUIZZ UPP!!**, an AI-powered quiz game built in 4 days by **Sameer** for fun and experimentation.  

---

## 🧠 Dataset File
**`quiz_questions.csv`**  
Main dataset that feeds all quiz questions to the game.

### Columns
| Column | Description |
|---------|--------------|
| `category` | Quiz topic (e.g., History, Sports, Music). Helps the AI track user strengths and weaknesses. |
| `difficulty` | Question level: `easy`, `medium`, or `hard`. Adjusted dynamically by the ML engine. |
| `question` | The actual question text. |
| `correct_answer` | The correct option for the question. |
| `incorrect_answers` | Wrong options separated by `|` (pipe symbol). |

---

## 🧬 ML Learning Data
**`user_patterns.json`**  
Automatically generated file that stores how each player performs:
- Accuracy by category and difficulty  
- Average response times  
- Weak & strong categories  
- Preferred difficulty level  

*(You don’t need to edit this file — it updates itself while the game runs.)*

---

## ⚙️ Usage
The backend (`app.py`) reads `quiz_questions.csv` at startup and serves questions through Flask APIs.  
As users play, `user_patterns.json` grows, allowing the quiz to personalize difficulty and focus areas.

---

> 🧾 *This dataset is for learning and entertainment only. Not intended for commercial use.*

