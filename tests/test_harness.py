"""Exercise process boundaries and gate behavior via the public CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "example"
ANCHOR = "阶段数据（JSON）：\n"
SHIM = '''
import json, os, pathlib, sys, time
assert pathlib.Path.cwd().name.startswith("shortdrama-stage-")
assert "SHORTDRAMA_TEST_PRIVATE" not in os.environ
assert os.environ.get("SHORTDRAMA_TEST_OPT_IN") == "present"
prompt = sys.stdin.buffer.read().decode("utf-8")
payload = json.loads(prompt.split("阶段数据（JSON）：\\n", 1)[1])
fixtures, trace, modefile = map(pathlib.Path, sys.argv[1:4])
with trace.open("a", encoding="utf-8") as f:
    f.write(json.dumps(payload, ensure_ascii=False)+"\\n")
mode = modefile.read_text()
if mode == "timeout":
    time.sleep(12)
if mode == "malformed":
    print("not json")
    sys.exit()
if mode == "exit":
    sys.exit(3)
if mode == "schema":
    print("{}")
    sys.exit()
stage = payload["stage"]
if stage == "brief":
    o = json.loads((fixtures/"brief.json").read_text(encoding="utf-8"))
elif stage == "beats":
    o = {"beats": json.loads((fixtures/"beats.json").read_text(encoding="utf-8"))}
elif stage == "script":
    o = {"script":(fixtures/"script.md").read_text(encoding="utf-8")}
if mode == "revise":
    assert payload["editor_feedback"] == "别增加陌生说话人"
sys.stdout.buffer.write(json.dumps(o, ensure_ascii=False).encode("utf-8"))
'''


class HarnessTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="harness 测试 ")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.run_path = self.work / "运行"
        self.export = self.work / "交稿"
        self.request = self.work / "委托.txt"
        self.request.write_text("仅第一阶段可见的原创委托", encoding="utf-8")
        self.mode = self.work / "mode.txt"
        self.mode.write_text("good", encoding="ascii")
        self.trace = self.work / "trace.jsonl"
        shim = self.work / "mock.py"
        shim.write_text(SHIM, encoding="utf-8")
        self.cfg_path = self.work / "adapter.json"
        self.cfg = {"argv": [sys.executable, "-I", "-B", "-X", "utf8", str(shim), str(FIX), str(self.trace), str(self.mode)],
                    "env": ["SHORTDRAMA_TEST_OPT_IN"], "timeout_seconds": 2}
        self.cfg_path.write_text(json.dumps(self.cfg), encoding="utf-8")

    def cli(self, sub, *args, code=0):
        proc = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(ROOT/"harness.py"),sub,str(self.run_path),*args],
                              text=True, capture_output=True, encoding="utf-8", timeout=20, cwd=self.work,
                              env={**os.environ,"SHORTDRAMA_TEST_PRIVATE":"hidden","SHORTDRAMA_TEST_OPT_IN":"present"})
        report = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, code, report)
        self.assertNotIn("Traceback", report)
        return report

    def state(self):
        return json.loads((self.run_path/"state.json").read_text(encoding="utf-8"))

    def step(self, command=False, code=0):
        return self.cli("step", *(["--command-file",str(self.cfg_path)] if command else []), code=code)

    def start_command(self):
        self.cli("start","--adapter","command","--request",str(self.request),"--command-file",str(self.cfg_path))

    def approve(self, report):
        self.cli("approve","--sha256",re.search(r"SHA256：([0-9a-f]{64})", report)[1])

    def test_fixture_stops_resumes_exports(self):
        self.cli("start","--adapter","fixture")
        self.cli("export","--out",str(self.export),code=1)
        for n in range(3):
            step = self.step()
            self.assertIn("预写样例，不使用模型", step)
            self.assertEqual(self.state()["attempt"], n+1)
            self.step(code=1)
            self.assertEqual(self.state()["attempt"], n+1)
            self.cli("approve","--sha256","0"*64,code=1)
            self.assertEqual(len(self.state()["approved"]), n)
            self.approve(self.cli("status"))
        self.cli("export","--out",str(self.export))
        self.cli("export","--out",str(self.export),code=1)
        self.assertIn("结构错误 0", (self.export/"review.md").read_text(encoding="utf-8"))

    def test_external_stage_context_and_revision(self):
        self.start_command()
        self.approve(self.step(command=True))
        self.approve(self.step(command=True))
        self.step(command=True)
        self.cli("revise","--feedback","别增加陌生说话人")
        self.assertTrue((self.run_path/"attempts/000003-script.md").exists())
        self.mode.write_text("revise", encoding="ascii")
        self.approve(self.step(command=True))
        self.cli("export","--out",str(self.export))
        rows=[json.loads(line) for line in self.trace.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["stage"] for r in rows], ["brief","beats","script","script"])
        self.assertEqual(set(rows[0]["input"]), {"request"})
        self.assertEqual(set(rows[1]["input"]), {"approved_brief"})
        self.assertEqual(set(rows[2]["input"]), {"approved_brief","approved_beats"})
        self.assertEqual(len(rows[3]["input"]["approved_beats"]), 4)
        self.assertEqual(rows[3]["editor_feedback"], "别增加陌生说话人")

    def test_invalid_returns_do_not_advance(self):
        self.start_command()
        before = self.state()
        for mode in ("malformed", "exit", "schema", "timeout"):
            self.mode.write_text(mode, encoding="ascii")
            self.step(command=True, code=1)
            self.assertEqual(before, self.state())
            self.assertEqual(list((self.run_path/"attempts").iterdir()), [])
        self.mode.write_text("good", encoding="ascii")
        self.approve(self.step(command=True))

    def test_tampering_detected(self):
        self.cli("start","--adapter","fixture")
        self.step()
        (self.run_path/"attempts/000001-brief.json").write_text("changed", encoding="utf-8")
        self.assertIn("已改动", self.cli("status",code=1))

    def test_mutex_and_command_drift(self):
        self.start_command()
        lock = self.run_path/"step.lock"
        lock.write_text("another process", encoding="ascii")
        self.assertIn("已有任务", self.step(command=True,code=1))
        lock.unlink()
        self.cfg["timeout_seconds"] += 1
        self.cfg_path.write_text(json.dumps(self.cfg), encoding="utf-8")
        self.assertIn("命令配置已改动", self.step(command=True,code=1))
        self.assertFalse(self.trace.exists())


if __name__ == "__main__":
    unittest.main()
