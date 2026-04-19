# 🤖 Gemini 6-Agent Autonomous Build System

An autonomous AI coding system powered by **Google Gemini** that uses 6 specialized agents to research, build, test, and fix code — automatically.

---

## ✨ What It Does

You type a request like *"build me a weather app"* and the system:

1. **Plans** the task using past memory
2. **Searches the web** for 2026 best practices
3. **Writes production-ready code** with no placeholders
4. **Reviews the UI/UX** and improves it
5. **Runs the code** and auto-fixes any errors
6. **Learns** from mistakes for next time

---

## 🧠 The 6 Agents

| Agent | Role |
|---|---|
| **LEADER** | Orchestrates all agents, reads memory, builds execution plan |
| **RESEARCH** | Searches the web for latest practices and library versions |
| **BUILDER** | Writes complete, production-ready code (no TODOs) |
| **SURGEON** | Fixes only the broken lines — never rewrites working code |
| **UI/UX** | Reviews and polishes all visual output |
| **RUNNER** | Executes code and loops with Surgeon until it works |

---

## 🚀 Quick Start

### 1. Clone the repo
```bash
git clone https://github.com/YOUR_USERNAME/multiagent.git
cd multiagent
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Set your Gemini API key
```bash
# Windows
set GEMINI_API_KEY=your_key_here

# Mac / Linux
export GEMINI_API_KEY=your_key_here
```

> **Free API key:** https://aistudio.google.com

### 4. Run
```bash
python multiagent.py
```

---

## 💡 Example Requests

```
▶ What should I build? a snake game with pygame
▶ What should I build? a REST API for a todo app using FastAPI
▶ What should I build? a file organizer that sorts downloads by type
```

---

## 🧠 Memory System

The system remembers mistakes and improvements across sessions in `lessons_learned.json`. The Leader reads this before every task and avoids past errors automatically.

---

## 📁 Output

All generated files are saved to the `workspace/` folder.

---

## 📋 Requirements

- Python 3.10+
- Google Gemini API key (free tier works)
- Windows / Mac / Linux

---

## 🤝 Contributing

PRs welcome! If you find a bug or want to add a new agent:

1. Fork the repo
2. Create a branch: `git checkout -b fix/your-fix`
3. Commit and push
4. Open a Pull Request

---

## 📄 License

MIT — free to use, modify, and sell. See [LICENSE](LICENSE).

---

## ⭐ Star this repo if it helped you!
