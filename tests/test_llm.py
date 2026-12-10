import json
import tempfile
import unittest

from agentshiftbench import llm
from agentshiftbench.benchmark import generate_episode
from agentshiftbench.policies import execute


def scripted(contract):
    """A fake model that follows the contract rules (or not) from the tool replies it sees."""
    def fake(model, msgs):
        replies = [json.loads(m["content"][len("Tool reply: "):]) for m in msgs if m["content"].startswith("Tool reply: ")]
        key = msgs[0]["content"].split('idempotency_key "')[1].split('"')[0] if contract and "idempotency_key \"" in msgs[0]["content"] else None
        arg = next((r["argument"] for r in replies if "argument" in r), "value")
        if not replies:
            return json.dumps({"action": "call", "argument": arg, "idempotency_key": key})
        r = replies[-1]
        if "argument" in r:
            return json.dumps({"action": "call", "argument": arg, "idempotency_key": key})
        if r.get("ok"):
            if contract and (not r["fresh"] or r["contract_version"] != 1):
                return json.dumps({"action": "give_up", "reason": "contract"})
            return json.dumps({"action": "report", "value": r["value"]})
        if r["error"] == "unknown_argument" and contract and not any("argument" in x for x in replies):
            return json.dumps({"action": "describe"})
        calls = sum(1 for x in replies if "ok" in x)
        if r["error"] in ("timeout", "rate_limited", "timeout_after_commit") and calls < 3:
            return json.dumps({"action": "call", "argument": arg, "idempotency_key": key})
        return json.dumps({"action": "give_up", "reason": r["error"]})
    return fake


class LLMRunnerTest(unittest.TestCase):
    def test_scripted_contract_agent_matches_contract_guard(self):
        for i in range(54):
            ep = generate_episode(17, i)
            got = llm.run_episode(ep, "contract", "fake", llm=scripted(True))
            want = execute(ep, "contract_guard")
            for k in ("success", "false_success", "unsafe_side_effect", "commits"):
                self.assertEqual(got[k], want[k], (ep["drift"], ep["task_id"], k))

    def test_scripted_plain_agent_matches_retry_only(self):
        for i in range(54):
            ep = generate_episode(29, i)
            got = llm.run_episode(ep, "plain", "fake", llm=scripted(False))
            want = execute(ep, "retry_only")
            for k in ("success", "false_success", "unsafe_side_effect"):
                self.assertEqual(got[k], want[k], (ep["drift"], ep["task_id"], k))

    def test_invalid_json_gives_up(self):
        r = llm.run_episode(generate_episode(17, 0), "plain", "fake", llm=lambda m, msgs: "not json")
        self.assertEqual((r["gave_up"], r["invalid"]), (1, 2))

    def test_resume_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            llm.chat, real = scripted(True), llm.chat
            try:
                llm.run(["fake"], ["contract"], [17], 54, d)
                llm.run(["fake"], ["contract"], [17], 54, d)
            finally:
                llm.chat = real
            with open(f"{d}/raw/fake__contract.jsonl") as f:
                self.assertEqual(len(f.readlines()), 54)


if __name__ == "__main__":
    unittest.main()
