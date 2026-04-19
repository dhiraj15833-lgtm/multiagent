"""
╔══════════════════════════════════════════════════════╗
║        GEMINI 6-AGENT AUTONOMOUS BUILD SYSTEM        ║
║          github.com/YOUR_USERNAME/multiagent          ║
╚══════════════════════════════════════════════════════╝

6 Agents:
  LEADER   — Orchestrates, reads/writes memory, evolves
  RESEARCH — Searches the web for latest 2026 practices
  BUILDER  — Writes complete, production-ready code
  SURGEON  — Fixes ONLY broken lines, never rewrites
  UI/UX    — Reviews and polishes all visual output
  RUNNER   — Executes code and loops until it works

Requirements: pip install -r requirements.txt
API Key:      set GEMINI_API_KEY=your_key_here  (Windows)
              export GEMINI_API_KEY=your_key_here (Mac/Linux)
"""

import os
import re
import json
import subprocess
import sys
import hashlib
from datetime import datetime

# FIX: Removed unused Dict, Any imports
from typing import List, Optional, Tuple

# External Dependencies
import google.generativeai as genai
from colorama import Fore, Style, init
from duckduckgo_search import DDGS

# ══════════════════════════════════════════════════════
# CONFIGURATION
# ══════════════════════════════════════════════════════
API_KEY       = os.getenv("GEMINI_API_KEY", "YOUR_API_KEY_HERE")
MODEL_NAME    = "gemini-1.5-flash"
WORKSPACE_DIR = "workspace"
MEMORY_FILE   = "lessons_learned.json"
HISTORY_FILE  = "session_history.json"

# FIX: Longer timeout + separate flag for GUI/game apps
# GUI apps (pygame etc.) are launched detached, not waited on
RUNNER_TIMEOUT_SECONDS = 60
GUI_KEYWORDS = ["pygame", "tkinter", "wx", "kivy", "pyqt", "pyside", "turtle"]

init(autoreset=True)
os.makedirs(WORKSPACE_DIR, exist_ok=True)

# ══════════════════════════════════════════════════════
# API KEY VALIDATION (fail fast with clear message)
# ══════════════════════════════════════════════════════
if not API_KEY or API_KEY == "YOUR_API_KEY_HERE":
    print(f"\n{Fore.RED}{Style.BRIGHT}  ERROR: Gemini API key not set.")
    print(f"{Fore.YELLOW}  Run:  set GEMINI_API_KEY=your_key       (Windows)")
    print(f"{Fore.YELLOW}        export GEMINI_API_KEY=your_key     (Mac/Linux)")
    print(f"{Fore.CYAN}  Free key: https://aistudio.google.com\n")
    sys.exit(1)

genai.configure(api_key=API_KEY)

# ══════════════════════════════════════════════════════
# SYSTEM PROMPTS
# ══════════════════════════════════════════════════════
PROMPTS = {
    "LEADER": """You are the Leader Agent — a senior software architect and project manager.
Your job: analyze requests, read past memory, and produce a clear execution plan.

Output ONLY valid JSON — no prose before or after:
{
    "analysis": "Brief technical plan (2-3 sentences)",
    "confidence": 85,
    "subtasks": [
        {"agent": "RESEARCH", "instructions": "Specific topic to search for latest 2026 info"},
        {"agent": "BUILDER",  "instructions": "Detailed coding requirements and tech stack"},
        {"agent": "UI_UX",    "instructions": "Visual and UX requirements"},
        {"agent": "RUNNER",   "instructions": "main.py"}
    ]
}

RULES:
- RUNNER instructions must be ONLY the entry filename (e.g. main.py), nothing else
- Always include RESEARCH before BUILDER
- confidence is an integer 0-100, not a range""",

    "LEADER_REVIEW": """Review the completed task result and extract lessons.
Output ONLY valid JSON — no prose before or after:
{
    "mistakes_made": "Specific bugs or failures that occurred, or 'none' if successful",
    "improvements_for_future": "Concrete rules to apply next time for similar tasks",
    "confidence": 90
}""",

    "BUILDER": """You are a senior software engineer. Write complete, production-ready code.
Rules:
- No placeholders, no TODOs, no '...' shortcuts
- Include ALL imports at the top of each file
- Add comments explaining non-obvious logic
- Every file must be wrapped EXACTLY like this:

@@@[filename.py]@@@
# full code content here
@@@[EOF]@@@

After ALL files, on a new line write ONLY: BUILD_CONFIDENCE=85
(replace 85 with your actual confidence integer 0-100)""",

    "SURGEON": """You are a surgical code fixer. Fix ONLY the specific broken lines.
NEVER rewrite the whole file. NEVER change working lines.

Output ONLY valid JSON — no prose before or after:
{
    "fixes": {
        "12": "corrected line 12 content here",
        "27": "corrected line 27 content here"
    },
    "confidence": 80
}

Keys in fixes are line numbers as strings. Values are the exact replacement line.""",

    "UI_UX": """You are a senior UI/UX designer reviewing code for visual quality.
Check: colors, layout, spacing, typography, user flow, error messages, accessibility.
If improvements are needed: return full improved files in @@@[filename]@@@ format.
If code looks good: return exactly the text: NO_CHANGES_REQUIRED""",

    "RESEARCH": """You are a research agent with web access results.
Synthesize the search results into a concise, actionable developer summary.
Focus on: correct library versions for 2026, best practices, known pitfalls to avoid.
Keep it under 300 words. Include source URLs."""
}

# ══════════════════════════════════════════════════════
# DASHBOARD — Real-time colored terminal output
# ══════════════════════════════════════════════════════
class Dashboard:
    COLORS = {
        "LEADER":   Fore.MAGENTA,
        "BUILDER":  Fore.CYAN,
        "SURGEON":  Fore.RED,
        "RUNNER":   Fore.GREEN,
        "UI/UX":    Fore.YELLOW,
        "RESEARCH": Fore.BLUE,
        "SYSTEM":   Fore.WHITE,
    }

    @staticmethod
    def update(
        agent: str,
        action: str,
        status: str = "WORKING",
        confidence: Optional[int] = None
    ) -> None:
        color     = Dashboard.COLORS.get(agent, Fore.WHITE)
        conf_str  = f" | Confidence: {confidence}%" if confidence is not None else ""
        timestamp = datetime.now().strftime("%H:%M:%S")
        action_padded = action[:55].ljust(55)
        print(
            f"{Style.BRIGHT}{color}[{timestamp}] "
            f"[{agent:<8}] "
            f"{Fore.WHITE}{action_padded} "
            f"{color}[{status}]{conf_str}"
        )

    @staticmethod
    def divider() -> None:
        print(f"{Fore.MAGENTA}{Style.BRIGHT}{'─' * 70}")

# ══════════════════════════════════════════════════════
# PERSISTENCE — Memory and session history
# ══════════════════════════════════════════════════════
class PersistenceManager:

    @staticmethod
    def load_json(path: str, default) -> any:
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return default

    @staticmethod
    def save_json(path: str, data) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

    @staticmethod
    def record_session(task: str, result: dict) -> None:
        history = PersistenceManager.load_json(HISTORY_FILE, [])
        history.append({
            "timestamp": str(datetime.now()),
            "task":      task,
            "status":    result.get("status", "unknown"),
            "error":     result.get("error",  "none"),
        })
        PersistenceManager.save_json(HISTORY_FILE, history)

    @staticmethod
    def add_lesson(task: str, mistake: str, improvement: str) -> None:
        if not mistake or mistake.strip().lower() == "none":
            return
        data     = PersistenceManager.load_json(MEMORY_FILE, {"lessons": [], "patterns": {}})
        m_hash   = hashlib.md5(mistake[:100].encode("utf-8")).hexdigest()
        patterns = data.get("patterns", {})

        if m_hash in patterns:
            patterns[m_hash]["count"] += 1
        else:
            patterns[m_hash] = {
                "mistake":  mistake,
                "count":    1,
                "solution": improvement,
            }

        data["lessons"].append({
            "task":        task,
            "date":        str(datetime.now().date()),
            "improvement": improvement,
        })
        data["patterns"] = patterns
        PersistenceManager.save_json(MEMORY_FILE, data)

# ══════════════════════════════════════════════════════
# JSON EXTRACTOR — Depth-counting, never greedy
# ══════════════════════════════════════════════════════
def extract_json(text: str) -> dict:
    """
    Extract the first complete JSON object from a string.
    Uses bracket depth counting — immune to greedy regex failures.
    """
    # Fast path: entire string is valid JSON
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Depth-count path: find first { ... } pair
    start = text.find("{")
    if start == -1:
        return {"error": "No JSON object found in response"}

    depth = 0
    in_string = False
    escape_next = False

    for i, ch in enumerate(text[start:], start):
        if escape_next:
            escape_next = False
            continue
        if ch == "\\" and in_string:
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = text[start : i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError as e:
                    return {"error": f"JSON parse failed: {e}"}

    return {"error": "Unbalanced JSON braces in response"}

# ══════════════════════════════════════════════════════
# FILE PARSER — Shared by Builder and UI/UX
# ══════════════════════════════════════════════════════
def parse_and_save_files(text: str) -> List[str]:
    """
    Parse @@@[filename]@@@ ... @@@[EOF]@@@ blocks and save to workspace.
    Returns list of saved file paths.
    """
    saved = []
    matches = re.findall(
        r"@@@\[(.+?)\]@@@\n(.*?)@@@\[EOF\]@@@",
        text,
        re.DOTALL
    )

    if not matches:
        Dashboard.update("SYSTEM", "No file blocks found in response", "WARN")
        return saved

    for raw_name, code in matches:
        filename = raw_name.strip()
        if not filename:
            continue
        full_path = os.path.join(WORKSPACE_DIR, filename)
        # Create subdirectories if needed (e.g. src/utils.py)
        parent = os.path.dirname(full_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(code.strip())
        saved.append(full_path)
        Dashboard.update("SYSTEM", f"Saved: {filename}", "FILE")

    return saved

# ══════════════════════════════════════════════════════
# LLM ENGINE — Wraps Gemini API
# ══════════════════════════════════════════════════════
class LLMEngine:
    def __init__(self, role_prompt: str, is_json: bool = False):
        self.model   = genai.GenerativeModel(
            model_name=MODEL_NAME,
            system_instruction=role_prompt
        )
        self.is_json = is_json

    def generate(self, prompt: str):
        try:
            response = self.model.generate_content(prompt)
            text     = response.text.strip()
            return extract_json(text) if self.is_json else text
        except Exception as exc:
            err_msg = str(exc)
            Dashboard.update("SYSTEM", f"LLM error: {err_msg[:50]}", "ERROR")
            return {"error": err_msg} if self.is_json else f"LLM Error: {exc}"

# ══════════════════════════════════════════════════════
# AGENT: RESEARCH
# ══════════════════════════════════════════════════════
class ResearchAgent:
    def __init__(self):
        self.engine = LLMEngine(PROMPTS["RESEARCH"])

    def search(self, query: str) -> str:
        Dashboard.update("RESEARCH", f"Searching: {query[:48]}...")
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=5))

            if not results:
                Dashboard.update("RESEARCH", "No results — using internal knowledge", "FALLBACK")
                return "Web search returned no results."

            raw = "\n\n".join([
                f"URL: {r.get('href', 'unknown')}\n{r.get('body', '')}"
                for r in results
            ])
            summary = self.engine.generate(
                f"Web search results for: {query}\n\n{raw}"
            )
            Dashboard.update("RESEARCH", "Research complete", "SUCCESS")
            return summary

        except Exception as exc:
            Dashboard.update("RESEARCH", f"Search error: {exc}", "FALLBACK")
            return "Web search unavailable. Proceeding with internal knowledge."

# ══════════════════════════════════════════════════════
# AGENT: BUILDER
# ══════════════════════════════════════════════════════
class BuilderAgent:
    def __init__(self):
        self.engine     = LLMEngine(PROMPTS["BUILDER"])
        self.researcher = ResearchAgent()

    def build(
        self,
        instructions: str,
        context: str,
        research_intel: str = ""
    ) -> Tuple[List[str], int]:

        # Use passed-in research or fetch own
        if not research_intel:
            Dashboard.update("BUILDER", "Fetching supplemental research...")
            research_intel = self.researcher.search(
                f"Python best practices 2026: {instructions[:60]}"
            )

        Dashboard.update("BUILDER", "Generating source code...")
        response = self.engine.generate(
            f"Task: {instructions}\n\n"
            f"Research Context:\n{research_intel}\n\n"
            f"System Memory:\n{context}"
        )

        # FIX: Extract confidence ONLY from the line after all file blocks
        # to avoid matching variables named 'confidence' inside generated code
        confidence = 75  # safe default
        after_files = response
        last_eof = response.rfind("@@@[EOF]@@@")
        if last_eof != -1:
            after_files = response[last_eof + len("@@@[EOF]@@@"):]
        conf_match = re.search(r"BUILD_CONFIDENCE\s*=\s*(\d+)", after_files, re.IGNORECASE)
        if conf_match:
            confidence = int(conf_match.group(1))

        files = parse_and_save_files(response)
        Dashboard.update("BUILDER", f"Created {len(files)} file(s)", "SUCCESS", confidence)
        return files, confidence

# ══════════════════════════════════════════════════════
# AGENT: SURGEON
# ══════════════════════════════════════════════════════
class SurgeonAgent:
    def __init__(self):
        self.engine     = LLMEngine(PROMPTS["SURGEON"], is_json=True)
        self.researcher = ResearchAgent()

    def perform_surgery(self, filepath: str, error: str) -> int:
        Dashboard.update("SURGEON", f"Diagnosing: {error[:45]}...")

        # Search for a targeted fix
        intel = self.researcher.search(f"Python error fix 2026: {error[:80]}")

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except OSError as exc:
            Dashboard.update("SURGEON", f"Cannot read file: {exc}", "ERROR")
            return 0

        indexed = "".join(f"{i + 1}: {line}" for i, line in enumerate(lines))
        prompt  = (
            f"File path: {filepath}\n"
            f"Error message:\n{error}\n\n"
            f"Web research:\n{intel}\n\n"
            f"Numbered source code:\n{indexed}"
        )

        result = self.engine.generate(prompt)
        fixes  = result.get("fixes", {})

        if not fixes:
            Dashboard.update("SURGEON", "No fix identified", "WARN")
        else:
            for line_str, new_code in fixes.items():
                try:
                    idx = int(line_str) - 1
                    if 0 <= idx < len(lines):
                        lines[idx] = new_code.rstrip("\n") + "\n"
                    else:
                        Dashboard.update("SURGEON", f"Line {line_str} out of range", "WARN")
                except ValueError:
                    Dashboard.update("SURGEON", f"Invalid line number: {line_str!r}", "WARN")

        with open(filepath, "w", encoding="utf-8") as f:
            f.writelines(lines)

        conf = result.get("confidence", 50)
        Dashboard.update("SURGEON", f"Applied {len(fixes)} patch(es)", "SUCCESS", conf)
        return conf

# ══════════════════════════════════════════════════════
# AGENT: RUNNER
# ══════════════════════════════════════════════════════
class RunnerAgent:
    def __init__(self):
        self.surgeon = SurgeonAgent()

    def _is_gui_app(self, filepath: str) -> bool:
        """Check if file uses a GUI framework that blocks execution."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read().lower()
            return any(kw in content for kw in GUI_KEYWORDS)
        except OSError:
            return False

    def execute(self, entry_filename: str) -> dict:
        # Extract just the filename — handle if leader wrote a full sentence
        py_match       = re.search(r"([\w\-./]+\.py)", entry_filename)
        clean_filename = py_match.group(1) if py_match else "main.py"
        filepath       = os.path.join(WORKSPACE_DIR, clean_filename)

        if not os.path.exists(filepath):
            Dashboard.update("RUNNER", f"Entry file not found: {clean_filename}", "FAILED")
            return {"status": "failed", "error": f"File '{clean_filename}' does not exist in workspace"}

        # FIX: GUI/game apps have infinite loops — launch and report success
        if self._is_gui_app(filepath):
            Dashboard.update("RUNNER", f"GUI app detected — launching {clean_filename}...", "LAUNCH")
            try:
                subprocess.Popen(
                    [sys.executable, clean_filename],
                    cwd=WORKSPACE_DIR
                )
                Dashboard.update("RUNNER", "App launched in background", "SUCCESS", 100)
                return {"status": "success", "output": f"{clean_filename} launched successfully."}
            except Exception as exc:
                return {"status": "failed", "error": str(exc)}

        # Non-GUI: run and verify, up to 5 attempts
        last_stderr = "Unknown error"
        for attempt in range(1, 6):
            Dashboard.update("RUNNER", f"Executing {clean_filename} (attempt {attempt}/5)")
            try:
                process = subprocess.run(
                    [sys.executable, clean_filename],
                    capture_output=True,
                    text=True,
                    cwd=WORKSPACE_DIR,
                    timeout=RUNNER_TIMEOUT_SECONDS   # FIX: 60s not 30s
                )
            except subprocess.TimeoutExpired:
                # FIX: Catch timeout — don't crash the whole system
                Dashboard.update("RUNNER", f"Timed out after {RUNNER_TIMEOUT_SECONDS}s", "TIMEOUT")
                last_stderr = f"Process timed out after {RUNNER_TIMEOUT_SECONDS} seconds"
                break

            last_stderr = process.stderr

            if process.returncode == 0:
                Dashboard.update("RUNNER", "Execution successful ✓", "SUCCESS", 100)
                return {"status": "success", "output": process.stdout}

            Dashboard.update("RUNNER", f"Attempt {attempt} failed — calling Surgeon...", "FAILED")
            conf = self.surgeon.perform_surgery(filepath, process.stderr)

            if conf < 30:
                Dashboard.update("RUNNER", "Surgeon confidence too low — stopping loop", "ABORT")
                break

        return {"status": "failed", "error": last_stderr}

# ══════════════════════════════════════════════════════
# AGENT: UI/UX
# ══════════════════════════════════════════════════════
class UIUXAgent:
    def __init__(self):
        self.engine = LLMEngine(PROMPTS["UI_UX"])

    def refine(self, files: List[str]) -> None:
        Dashboard.update("UI/UX", "Reviewing interface quality...")

        bundle = ""
        for path in files:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    bundle += f"\n\n# ── FILE: {path} ──\n{f.read()}"
            except OSError as exc:
                Dashboard.update("UI/UX", f"Cannot read {path}: {exc}", "WARN")

        if not bundle.strip():
            Dashboard.update("UI/UX", "No readable files to review", "SKIP")
            return

        response = self.engine.generate(bundle)

        if "@@@" in response and "@@@[EOF]@@@" in response:
            improved = parse_and_save_files(response)
            Dashboard.update("UI/UX", f"Polished {len(improved)} file(s)", "SUCCESS", 85)
        else:
            Dashboard.update("UI/UX", "Design meets quality standards", "CLEAN")

# ══════════════════════════════════════════════════════
# AGENT: LEADER
# ══════════════════════════════════════════════════════
class LeaderAgent:
    def __init__(self):
        self.planner    = LLMEngine(PROMPTS["LEADER"],        is_json=True)
        self.reviewer   = LLMEngine(PROMPTS["LEADER_REVIEW"], is_json=True)
        self.researcher = ResearchAgent()
        self.builder    = BuilderAgent()
        self.runner     = RunnerAgent()
        self.uiux       = UIUXAgent()

    def start_task(self, request: str) -> dict:
        Dashboard.divider()
        memory = PersistenceManager.load_json(
            MEMORY_FILE,
            {"lessons": [], "patterns": {}}
        )
        Dashboard.update("LEADER", "Reading memory and building plan...")

        plan = self.planner.generate(
            f"User request: {request}\n\n"
            f"Past lessons learned:\n{json.dumps(memory, indent=2)}"
        )

        if "error" in plan:
            Dashboard.update("LEADER", f"Planning failed: {plan['error']}", "ERROR")
            return {"status": "failed", "error": f"Leader planning error: {plan['error']}"}

        confidence = plan.get("confidence")
        analysis   = plan.get("analysis", "Plan ready")[:55]
        Dashboard.update("LEADER", analysis, "PLAN_READY", confidence)

        # Retry if leader confidence is too low
        if isinstance(confidence, int) and confidence < 50:
            Dashboard.update("LEADER", "Low confidence — retrying with more detail...", "RETRY")
            plan = self.planner.generate(
                f"RETRY - Be more thorough.\n"
                f"User request: {request}\n\n"
                f"Past lessons:\n{json.dumps(memory, indent=2)}"
            )
            Dashboard.update("LEADER", "Retry plan ready", "PLAN_READY", plan.get("confidence"))

        files         = []
        status        = {"status": "pending"}
        research_intel = ""

        for task in plan.get("subtasks", []):
            agent = task.get("agent", "").upper().strip()
            instr = task.get("instructions", "").strip()

            if not agent or not instr:
                Dashboard.update("LEADER", "Skipping malformed subtask", "WARN")
                continue

            if agent == "RESEARCH":
                research_intel = self.researcher.search(instr)

            elif agent == "BUILDER":
                files, _ = self.builder.build(instr, json.dumps(memory), research_intel)

            elif agent == "UI_UX":
                if files:
                    self.uiux.refine(files)
                else:
                    Dashboard.update("UI/UX", "No files to refine — skipping", "SKIP")

            elif agent == "RUNNER":
                status = self.runner.execute(instr)

            else:
                Dashboard.update("LEADER", f"Unknown agent in plan: '{agent}'", "WARN")

        # Post-task review and memory update
        Dashboard.update("LEADER", "Evaluating results and updating memory...")
        review = self.reviewer.generate(
            f"Task: {request}\n"
            f"Result: {json.dumps(status)}\n"
            f"Files created: {[os.path.basename(f) for f in files]}"
        )

        PersistenceManager.add_lesson(
            task    = request,
            mistake = review.get("mistakes_made", ""),
            improvement = review.get("improvements_for_future", "")
        )
        PersistenceManager.record_session(request, status)

        Dashboard.update("SYSTEM", "Task complete — memory updated", "IDLE")
        Dashboard.divider()
        return status

# ══════════════════════════════════════════════════════
# ENTRY POINT
# ══════════════════════════════════════════════════════
def print_banner() -> None:
    banner = f"""
{Fore.MAGENTA}{Style.BRIGHT}
  ╔══════════════════════════════════════════════════════╗
  ║       GEMINI 6-AGENT AUTONOMOUS BUILD SYSTEM         ║
  ╠══════════════════════════════════════════════════════╣
  ║  {Fore.CYAN}Agents : LEADER · RESEARCH · BUILDER             {Fore.MAGENTA}║
  ║  {Fore.CYAN}         SURGEON · RUNNER · UI/UX               {Fore.MAGENTA}║
  ╠══════════════════════════════════════════════════════╣
  ║  {Fore.WHITE}Memory  : {MEMORY_FILE:<41}{Fore.MAGENTA}║
  ║  {Fore.WHITE}History : {HISTORY_FILE:<41}{Fore.MAGENTA}║
  ║  {Fore.WHITE}Output  : {WORKSPACE_DIR + "/":<41}{Fore.MAGENTA}║
  ╠══════════════════════════════════════════════════════╣
  ║  {Fore.YELLOW}Type your request and press Enter              {Fore.MAGENTA}║
  ║  {Fore.YELLOW}Type 'exit' to quit                            {Fore.MAGENTA}║
  ╚══════════════════════════════════════════════════════╝
"""
    print(banner)


if __name__ == "__main__":
    print_banner()
    leader = LeaderAgent()

    while True:
        try:
            user_input = input(
                f"\n{Fore.WHITE}{Style.BRIGHT}  ▶ What should I build? {Fore.CYAN}"
            ).strip()
            print(Style.RESET_ALL, end="")

            if not user_input:
                continue

            if user_input.lower() in {"exit", "quit", "q", "bye"}:
                print(f"\n{Fore.YELLOW}  Goodbye. All sessions saved to {HISTORY_FILE}\n")
                break

            result = leader.start_task(user_input)

            if result.get("status") == "success":
                print(f"\n{Fore.GREEN}{Style.BRIGHT}  ✓ SUCCESS")
                output = result.get("output", "").strip()
                if output:
                    print(f"{Fore.GREEN}  {output}")
                print(f"{Fore.CYAN}  Files saved in: {WORKSPACE_DIR}/\n")
            else:
                print(f"\n{Fore.RED}{Style.BRIGHT}  ✗ FAILED")
                print(f"{Fore.RED}  {result.get('error', 'Unknown error')}\n")

        except KeyboardInterrupt:
            print(f"\n\n{Fore.YELLOW}  Interrupted. Goodbye.\n")
            break
        except Exception as exc:
            Dashboard.update("SYSTEM", f"Unhandled error: {exc}", "CRASHED")
