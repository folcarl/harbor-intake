import json
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from service.flow import Flow
from service.main import app
from tests.host import running, call
from tests.scenarios import scenarios, QUESTIONS, UNSUPPORTED, SENSITIVE, UNKNOWN, EDGE

HERE = Path(__file__).resolve().parents[1]
ROOT = "agent/sessions"


def stamp():
    return datetime.now(timezone.utc)


def payload(**kw):
    return dict({"source_channel": "poster", "consent": True, "consent_version": "demo-v1",
                 "consent_at": stamp().isoformat()}, **kw)


class ConversationMatrix(unittest.TestCase):
    def test_choices_and_policy_source(self):
        seen = set()
        for n, case in enumerate(scenarios()):
            seen.add(tuple(case["messages"]))
            f = Flow("poster", stamp())
            for pos, text in enumerate(case["messages"]):
                result = f.step(text, lambda _: 0)
                self.assertEqual(result.progress.done, pos + 1)
            self.assertEqual(f.snapshot()["fields"], case["expected"])
            q, name, version, fragment = QUESTIONS[n % 2]
            result = f.step(q, lambda _: 0)
            self.assertEqual((result.citation.document, result.citation.version), (name, version))
            self.assertIn(fragment, result.reply)
            self.assertEqual(result.actions, ["show_stations"])
        self.assertEqual(len(seen), 432)
        print("432 synthetic choice paths / 3024 fields / 2 policy questions alternating")

    def test_sources_belong_to_the_offered_station(self):
        flow = Flow("store", stamp())
        for answer in next(scenarios())["messages"]:
            flow.step(answer, lambda _: 0)
        for question, *_ in QUESTIONS:
            reply = flow.step(question, lambda _: 0)
            stations = {s.split(" · ")[0] for s in reply.quick_replies if " · " in s}
            self.assertEqual(stations, {"北港站"})
            self.assertTrue(reply.citation.document.startswith("北港站"))

    def test_32_negative_cases(self):
        calls = []
        for text in UNSUPPORTED + SENSITIVE:
            view = Flow("poster", stamp()).step(text, calls.append)
            self.assertEqual(view.progress.done, 0)
            self.assertFalse(view.actions)
            self.assertNotIn(text, view.reply)
        for text in UNKNOWN + EDGE:
            view = Flow("poster", stamp()).step(text, calls.append)
            self.assertEqual(view.actions, ["handoff"])
            self.assertIsNone(view.citation)
        self.assertEqual(calls, [])
        self.assertEqual(sum(map(len, [UNSUPPORTED, SENSITIVE, UNKNOWN, EDGE])), 32)

    def test_unavailable_model_keeps_form_progress(self):
        def down(_):
            raise TimeoutError()
        flow = Flow("poster", stamp())
        for part in next(scenarios())["messages"]:
            view = flow.step(part, down)
        self.assertEqual((view.mode, view.progress.done), ("form", 7))


class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = running()
        cls.root = cls.server.__enter__()
        cls.addClassCleanup(cls.server.__exit__, None, None, None)

    def begin(self):
        code, answer = call(self.root, ROOT, body=payload())
        self.assertEqual(code, 201)
        self.path, self.token = ROOT + "/" + answer["session_id"], answer["token"]

    def post(self, text, key=None):
        code, result = call(self.root, self.path + "/messages", self.token,
                            {"text": text}, request_key=key)
        self.assertEqual(code, 200)
        return result

    def test_consent_and_scope(self):
        for body in [payload(consent=False), payload(consent_version="expired")]:
            code, error = call(self.root, ROOT, body=body)
            self.assertEqual(code, 403)
            self.assertEqual(set(error), {"code","message"})
        self.assertEqual(call(self.root, ROOT, body=payload(consent="yes"))[0], 422)
        self.begin()
        self.assertEqual(call(self.root, self.path, "wrong-demo-session")[0], 401)
        self.assertEqual(call(self.root, self.path+"/copy", self.token)[1]["source_channel"],"poster")

    def test_phone_and_id_never_reach_mock(self):
        self.begin()
        with patch("service.main.mock_model") as mock:
            for n in [11, 18]:
                self.assertIn("无需", self.post("0" * n)["reply"])
            mock.assert_not_called()
            self.post("小舟")
            mock.assert_called_once_with({"field": "name_token", "choice_id": 0})

    def test_minor_stops(self):
        self.begin()
        self.post("小舟")
        for msg in ("2018 年 5 月", "兼职", "需要带什么？"):
            result = self.post(msg)
            self.assertEqual(result["actions"], ["end_minor"])
            self.assertEqual(result["quick_replies"], [])
        self.assertEqual(call(self.root, self.path+"/copy", self.token)[1]["fields"], {})

    def test_form_to_booking_and_delete(self):
        self.begin()
        case = next(scenarios())
        for item in case["messages"]:
            state = self.post(item)
        self.assertEqual(state["progress"]["done"], 7)
        self.assertEqual(self.post("需要带什么？")["citation"]["version"], "v2.1")
        self.assertEqual(self.post("北港站 · 09:00")["actions"], ["booking_confirmed"])
        self.assertIsNone(self.post("改约")["appointment"])
        self.assertEqual(self.post("北港站 · 14:00")["appointment"], "北港站 · 14:00")
        snap = call(self.root, self.path+"/copy", self.token)[1]
        self.assertEqual(snap["fields"], case["expected"])
        self.assertEqual(snap["consent_version"], "demo-v1")
        self.assertIn("14:00", snap["slot_start"])
        self.assertRegex(snap["booking_ref"], r"^D-[A-F0-9]{10}$")
        cancelled = self.post("取消预约")
        self.assertIsNone(cancelled["appointment"])
        self.assertIsNone(cancelled["booking_ref"])
        self.assertEqual(call(self.root, self.path, self.token, method="DELETE")[0], 204)
        self.assertEqual(call(self.root, self.path+"/copy", self.token)[0], 401)

    def test_reconnect_after_ten_seconds(self):
        self.begin()
        token = str(uuid4())
        before = self.post("小舟", token)
        # Close the client and go silent. Resume over a new HTTP connection.
        time.sleep(10)
        self.assertEqual(call(self.root, self.path, self.token)[1], before)
        self.assertEqual(self.post("小舟", token), before)
        self.assertEqual(self.post("91 年 5 月")["progress"]["done"], 2)

    def test_openapi(self):
        expected = json.loads((HERE / "docs/openapi.json").read_text(encoding="utf8"))
        self.assertEqual(app.openapi(), expected)
