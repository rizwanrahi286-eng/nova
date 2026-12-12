"""Nova v2 — brain.

The brain is the decision layer: intent → plan → act → verify → remember.

  * greet() — the first-run greeting, spoken and shown.
  * decide(text) — small rule-based intent routing for the things Nova can
    do locally (remember, task, greeting). Anything else is "chat" and goes
    to the model.
  * act(text) — routes the intent; local intents run here, model intents go
    through the provider seam.

The provider seam: `model` is a callable(prompt) -> str | None, injected by
the caller. In production it is the Gemini text path (tiered, with a
fallback ladder to free routes and local Ollama). With no model configured
the brain says so plainly and still does everything local — it never
pretends to have answered.

No model calls live here, no network, stdlib only.
"""

from __future__ import annotations

GREETING = "Hello sir, main Nova hoon, main kya kar sakta hoon?"

CAPABILITIES = (
    "Research — internet se dhoondhna, parhna aur report dena",
    "Build — files, code aur drafts banana",
    "Organize — files, downloads aur system saaf karna",
    "Remind — yaad dilaana, routines aur daily tasks",
    "Daily briefing — roz subah research, khabrein aur courses",
)

_INTENTS = ("greet", "remember", "task", "research", "chat")


class Brain:
    """Routes user text to local handlers or to the model provider."""

    def __init__(self, memory=None, tasks=None, team=None, daily=None,
                 model=None):
        self.memory = memory
        self.tasks = tasks
        self.team = team
        self.daily = daily
        self.model = model  # callable(prompt) -> str | None, or None

    # -- greeting ------------------------------------------------------------
    def greet(self) -> str:
        lines = [GREETING, "", "Main ye kar sakta hoon:"]
        lines += [f"  • {cap}" for cap in CAPABILITIES]
        lines.append("")
        lines.append("Bataiye — aaj kya karna hai?")
        return "\n".join(lines)

    # -- intent ---------------------------------------------------------------
    def decide(self, text: str) -> str:
        low = (text or "").lower().strip()
        if not low:
            return "chat"
        if any(w in low for w in ("hello", "hi", "salam", "assalam", "aoa",
                                  "good morning", "good evening")):
            return "greet"
        if any(w in low for w in ("yaad rakho", "remember", "yaad rakhna")):
            return "remember"
        if any(w in low for w in ("task", "kaam karo", "kaam hai", "to-do",
                                  "todo", "mere tasks", "open tasks")):
            return "task"
        if any(w in low for w in ("research", "dhoondho", "search karo",
                                  "khabar", "news", "pata karo")):
            return "research"
        return "chat"

    # -- action ---------------------------------------------------------------
    def act(self, text: str) -> str:
        intent = self.decide(text)
        if intent == "greet":
            return self.greet()
        if intent == "remember":
            return self._remember(text)
        if intent == "task":
            return self._task(text)
        if intent in ("research", "chat"):
            return self._ask_model(text, intent)
        return self._ask_model(text, "chat")

    def _remember(self, text: str) -> str:
        if self.memory is None:
            return "Memory abhi connected nahi hai — is liye yaad nahi rakh sakta."
        # "yaad rakho: key = value" — everything after the marker is the fact.
        low = text.lower()
        for marker in ("yaad rakho", "remember", "yaad rakhna"):
            idx = low.find(marker)
            if idx >= 0:
                fact = text[idx + len(marker):].strip(" :—-")
                break
        else:
            fact = text.strip()
        if not fact:
            return "Kya yaad rakhoon? Jaise: 'yaad rakho: meri bike ka number XYZ hai'."
        try:
            return self.memory.remember("note", fact, category="notes")
        except ValueError as exc:
            return f"Yaad nahi rakh saka: {exc}"

    def _task(self, text: str) -> str:
        if self.tasks is None:
            return "Task memory abhi connected nahi hai."
        low = text.lower()
        if "open tasks" in low or "mere tasks" in low:
            open_tasks = self.tasks.open_tasks()
            if not open_tasks:
                return "Koi open task nahi hai — sab done hai."
            lines = ["Open tasks:"]
            lines += [f"  • [{t['id']}] {t['title']} ({t['status']})"
                      for t in open_tasks]
            return "\n".join(lines)
        if "add" in low or "kaam" in low or "task" in low:
            title = text.strip()
            for marker in ("add task", "task add karo", "kaam hai"):
                idx = low.find(marker)
                if idx >= 0:
                    title = text[idx + len(marker):].strip(" :—-")
                    break
            if not title:
                return "Task ka naam bataiye — jaise: 'add task: report likhni hai'."
            task = self.tasks.add(title)
            return f"Task add ho gaya [{task['id']}]: {task['title']} (status: given)."
        return ("Task ke liye bataiye: 'add task: ...' ya 'mere tasks' — "
                "open tasks dekhne ke liye.")

    def _ask_model(self, text: str, intent: str) -> str:
        if self.model is None:
            return ("Brain (model) abhi connected nahi hai — is liye is sawal "
                    "ka jawab nahi de sakta. Jo main local kar sakta hoon: "
                    "yaad rakhna, tasks, aur greeting. Model connect karne ke "
                    "liye Gemini key Settings mein daalein.")
        try:
            answer = self.model(text)
        except Exception as exc:
            return f"Brain se rabta nahi ho saka: {exc}"
        if not answer:
            return ("Brain ne jawab nahi diya (khaali response). Dobara koshish "
                    "karein, ya sawaal chhota karke batayein.")
        return str(answer)
