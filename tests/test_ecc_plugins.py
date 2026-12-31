"""Tests for the 5 ECC-port plugins (P1 skills): planner,
security_reviewer, video_editing, marketing_agent, seo_specialist.
Stdlib unittest. No network, no API key, no model — every plugin is
tested on its deterministic fallback path, plus the honest-limit
wording that must appear in its output.
"""

import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class _PluginCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from nova.paths import NovaPaths
        from nova.plugins import PluginRunner
        self.paths = NovaPaths(Path(self.tmp.name))
        self.paths.ensure()
        self.sm = {"paths": self.paths}
        self.runner = PluginRunner()

    def tearDown(self):
        self.tmp.cleanup()

    def run_plugin(self, name, params):
        return self.runner.run(name, params, session_memory=self.sm)


# ── runner / registration ──────────────────────────────────────────────────

class TestEccPluginsRegistered(_PluginCase):
    def test_runner_discovers_twentyeight(self):
        self.assertEqual(self.runner.names(),
                         ["agent_inbox", "agent_team", "awareness", "chain_templates", "computer_control", "context_engine", "daily_engine", "event_triggers", "first_run_greeting",
                          "front_activation", "keyword_watch", "marketing_agent", "memory_profile", "planner", "proactive_pulse", "routine_suggestions", "routines", "run_report",
                          "safety_guard",
                          "security_reviewer",
                          "seo_specialist", "smart_memory", "task_chains", "task_memory", "template_automations",
                          "video_editing", "wake_word", "wave_flow"])

    def test_each_plugin_has_attribution(self):
        import nova.plugins as pkg
        from pathlib import Path as _Path
        for name in ("planner", "security_reviewer", "video_editing",
                     "marketing_agent", "seo_specialist"):
            src = (_Path(pkg.__file__).parent / f"{name}.py").read_text()
            self.assertIn("affaan-m/ECC", src, name)
            self.assertIn("MIT", src, name)
            self.assertIn("no code copied", src.lower(), name)

    def test_unknown_action_never_raises(self):
        for name in ("planner", "security_reviewer", "video_editing",
                     "marketing_agent", "seo_specialist"):
            out = self.run_plugin(name, {"action": "nope"})
            self.assertIsInstance(out, str)
            self.assertTrue(out.strip())


# ── planner ────────────────────────────────────────────────────────────────

class TestPlanner(_PluginCase):
    def test_plan_has_phases_and_success_criteria(self):
        out = self.run_plugin("planner", {"action": "plan",
                                          "goal": "Add a contact form"})
        self.assertIn("Implementation Plan: Add a contact form", out)
        self.assertIn("Phase 1", out)
        self.assertIn("Phase 4", out)
        self.assertIn("Testing Strategy", out)
        self.assertIn("Success Criteria", out)
        self.assertIn("template plan", out)  # no model configured

    def test_plan_needs_goal(self):
        out = self.run_plugin("planner", {"action": "plan", "goal": ""})
        self.assertIn("Goal bataiye", out)

    def test_run_creates_one_task_per_step(self):
        out = self.run_plugin("planner", {"action": "run",
                                          "goal": "Add a contact form"})
        self.assertIn("task(s) tracked", out)
        listed = self.run_plugin("task_memory", {"action": "list"})
        self.assertIn("Add a contact form", listed)


# ── security_reviewer ──────────────────────────────────────────────────────

class TestSecurityReviewer(_PluginCase):
    def test_flags_hardcoded_secret(self):
        out = self.run_plugin("security_reviewer", {
            "action": "review",
            "code": 'api_key = "sk-live-abcdef123456"\nprint("hi")\n'})
        self.assertIn("[CRITICAL] Hardcoded secret", out)
        self.assertNotIn("sk-live-abcdef123456", out)  # never echo secrets
        self.assertIn("NOT a full audit", out)

    def test_flags_sql_concat_and_innerhtml(self):
        out = self.run_plugin("security_reviewer", {
            "action": "review",
            "code": ('query = "SELECT * FROM users WHERE id=" + user_id\n'
                     'el.innerHTML = userInput\n')})
        self.assertIn("String-concatenated SQL", out)
        self.assertIn("innerHTML", out)

    def test_clean_code_says_so_but_not_secure(self):
        out = self.run_plugin("security_reviewer", {
            "action": "review",
            "code": "def add(a, b):\n    return a + b\n"})
        self.assertIn("No known-dangerous pattern matched", out)
        self.assertIn("does not mean the code is secure", out)

    def test_example_file_secret_is_false_positive_note(self):
        out = self.run_plugin("security_reviewer", {
            "action": "review",
            "code": 'api_key = "changeme-123456"\n',
            "filename": ".env.example"})
        self.assertNotIn("[CRITICAL] Hardcoded secret", out)
        self.assertIn("example file", out)

    def test_checklist_is_owasp(self):
        out = self.run_plugin("security_reviewer", {"action": "checklist"})
        self.assertIn("OWASP Top 10", out)
        self.assertIn("Injection", out)


# ── video_editing ──────────────────────────────────────────────────────────

class TestVideoEditing(_PluginCase):
    def test_plan_has_hook_cta_and_pipeline(self):
        out = self.run_plugin("video_editing", {
            "action": "plan", "topic": "Nova voice assistant",
            "duration_seconds": "60"})
        self.assertIn("Hook", out)
        self.assertIn("CTA", out)
        self.assertIn("1080x1920", out)
        self.assertIn("Remotion", out)
        self.assertIn("Piper", out)
        self.assertNotIn("Veo", out)
        self.assertIn("drafts the plan/script only", out)

    def test_script_word_count_matches_duration(self):
        out = self.run_plugin("video_editing", {
            "action": "script", "topic": "Nova voice assistant",
            "duration_seconds": "60", "language": "english"})
        self.assertIn("~150 words", out)
        self.assertIn("let's understand it clearly", out)

    def test_reframe_tiktok(self):
        out = self.run_plugin("video_editing", {
            "action": "reframe", "platform": "tiktok"})
        self.assertIn("9:16", out)
        self.assertIn("1080:1920", out)
        self.assertIn("ffmpeg", out)

    def test_plan_needs_topic(self):
        out = self.run_plugin("video_editing", {"action": "plan", "topic": ""})
        self.assertIn("Topic bataiye", out)


# ── marketing_agent ────────────────────────────────────────────────────────

class TestMarketingAgent(_PluginCase):
    def test_post_for_approved_service(self):
        out = self.run_plugin("marketing_agent", {
            "action": "post", "service": "business website",
            "platform": "facebook"})
        self.assertIn("[POST] Facebook", out)
        self.assertIn("WhatsApp", out)
        self.assertNotIn("Rs ", out)
        self.assertNotIn("game-changing", out.lower())
        self.assertIn("Draft only", out)

    def test_rejects_unapproved_service(self):
        out = self.run_plugin("marketing_agent", {
            "action": "post", "service": "social media reels",
            "platform": "instagram"})
        self.assertIn("approved Weblitex service nahi hai", out)

    def test_rejects_whatsapp_business_setup(self):
        # Removed by Muhammad's order — must never be offered.
        out = self.run_plugin("marketing_agent", {
            "action": "post", "service": "whatsapp business setup"})
        self.assertIn("approved Weblitex service nahi hai", out)

    def test_voice_assistant_post_notes_pilot(self):
        out = self.run_plugin("marketing_agent", {
            "action": "post", "service": "ai voice assistant"})
        self.assertIn("PILOT only", out)

    def test_campaign_has_positioning_and_calendar(self):
        out = self.run_plugin("marketing_agent", {
            "action": "campaign", "service": "landing page"})
        self.assertIn("Positioning", out)
        self.assertIn("helps", out)
        self.assertIn("Content calendar", out)

    def test_review_flags_banned_phrase_and_price(self):
        out = self.run_plugin("marketing_agent", {
            "action": "review",
            "copy": "Our game-changing website, only Rs 2999! Learn more now!"})
        self.assertIn("Banned phrase", out)
        self.assertIn("Price mentioned", out)


# ── seo_specialist ─────────────────────────────────────────────────────────

class TestSeoSpecialist(_PluginCase):
    BAD_HTML = ("<html><head></head><body><h1>One</h1><h1>Two</h1>"
                '<img src="a.png"><p>short</p></body></html>')
    GOOD_HTML = ("<html lang=\"en\"><head><title>Weblitex — Web development "
                 "agency Umerkot, Sindh, Pakistan</title>"
                 '<meta name="description" content="Weblitex builds fast '
                 "business websites, online stores and AI chatbots for "
                 'businesses in Umerkot and across Pakistan.">'
                 '<link rel="canonical" href="https://weblitex.com/">'
                 '<script type="application/ld+json">{"@type": "Organization"}</script>'
                 "</head><body><h1>Weblitex</h1><h2>Services</h2>"
                 '<img src="a.png" alt="Weblitex office">'
                 '<a href="/services">Services</a>'
                 "<p>" + "Good content about web development. " * 60 +
                 "</p></body></html>")

    def test_audit_flags_missing_title_and_h1_and_alt(self):
        out = self.run_plugin("seo_specialist", {
            "action": "audit", "content": self.BAD_HTML,
            "url": "https://example.com/page"})
        self.assertIn("[HIGH] Missing title tag", out)
        self.assertIn("[HIGH] Multiple H1 headings", out)
        self.assertIn("alt text", out)
        self.assertIn("not live ranking", out)

    def test_audit_good_page_finds_nothing(self):
        out = self.run_plugin("seo_specialist", {
            "action": "audit", "content": self.GOOD_HTML,
            "url": "https://weblitex.com/"})
        self.assertIn("No on-page issue found", out)

    def test_audit_needs_content(self):
        out = self.run_plugin("seo_specialist", {
            "action": "audit", "content": "",
            "url": "https://example.com/"})
        self.assertIn("live page fetch", out)

    def test_checklist_has_priorities(self):
        out = self.run_plugin("seo_specialist", {"action": "checklist"})
        self.assertIn("Critical", out)
        self.assertIn("canonical", out)

    def test_keywords_are_suggestions_not_data(self):
        out = self.run_plugin("seo_specialist", {
            "action": "keywords", "topic": "web development agency Umerkot"})
        self.assertIn("Primary: web development agency Umerkot", out)
        self.assertIn("NOT measured live", out)


if __name__ == "__main__":
    unittest.main()
