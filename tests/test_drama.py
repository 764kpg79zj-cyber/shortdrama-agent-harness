"""Black-box tests exercise only the CLI shipped to writers."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class KitTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="短剧 test ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.src = self.work / "材料"
        shutil.copytree(ROOT / "example", self.src)
        self.out = self.work / "送审"
        self.script = self.src / "script.md"

    def cli(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(ROOT/"drama.py"), *args],
                              text=True, encoding="utf-8", cwd=self.work, capture_output=True, timeout=30)
        combined = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, status, combined)
        self.assertNotIn("Traceback", combined)
        return combined

    def replace(self, path, old, new):
        t = path.read_text(encoding="utf-8")
        self.assertIn(old, t)
        path.write_text(t.replace(old, new, 1), encoding="utf-8")

    def test_demo(self):
        report = self.cli("demo", "--strict", "--out", self.out)
        self.assertIn("集纲 10 · 正文 3 · 4 场 · 38 句对白", report)
        self.assertEqual({p.name for p in self.out.iterdir()}, {"script.md","outline.md","review.md"})
        self.assertEqual((self.out/"script.md").read_text(encoding="utf-8"),
                         self.script.read_text(encoding="utf-8"))
        self.assertIn("第二套", (self.out/"outline.md").read_text(encoding="utf-8"))
        self.assertIn("结构错误 0 · 编辑提醒 0", (self.out/"review.md").read_text(encoding="utf-8"))

    def test_custom_project(self):
        self.cli("init", self.out)
        self.cli("check", self.out, status=2)
        rules = self.work / "custom.json"
        rules.write_text(json.dumps(dict(outline_episodes=1, script_episodes=1,
                                         max_line_characters=15, review_phrases=[])), encoding="utf-8")
        custom = self.work / "new"
        self.cli("init", custom, "--rules", rules)
        self.assertEqual(len(json.loads((custom/"beats.json").read_text(encoding="utf-8"))), 1)
        (custom/"brief.json").write_text(json.dumps(dict(title="风筝",format="竖屏",logline="放走心事",
            roles={"杏":"要跑"},locations=["海边"],throughline="放手",constraints=["日景"])), encoding="utf-8")
        (custom/"beats.json").write_text(json.dumps([dict(ep=1,title="起跑",want="起飞",
            turn="起风",kind="交接",hook="线轴落地",next="谁捡起")]), encoding="utf-8")
        (custom/"script.md").write_text("# 风筝\n## 01 起跑\n### 01-1 海边｜日 外\n△ 杏伸手。\n杏（扭头）：接着！\n", encoding="utf-8-sig")
        self.assertIn("1 场 · 1 句对白", self.cli("check", custom, "--rules", rules, "--strict"))

    def test_overwrite(self):
        self.cli("check", self.src, "--out", self.out)
        self.cli("demo", "--out", self.out, status=2)
        self.cli("init", self.src, status=2)
        self.assertTrue(self.script.exists())

    def test_speaker(self):
        self.replace(self.script, "林喜（收紧", "未知人（收紧")
        report = self.cli("check", self.src, "--out", self.out, status=1)
        self.assertIn("第3集第2场 L", report)
        self.assertIn("未登记说话人", report)
        self.assertFalse(self.out.exists())

    def test_dialogue(self):
        self.replace(self.script, "我就喝了口水。", "其实事情是这样的，" + "我" * 41)
        self.assertIn("第1集第1场", self.cli("check", self.src))
        report = self.cli("check", self.src, "--strict", "--out", self.out, status=1)
        self.assertIn("编辑提醒 2", report)
        self.assertFalse(self.out.exists())

    def test_reaction(self):
        self.replace(self.script, "林满（吸着肚子）：", "林满：")
        self.assertIn("角色（表演）", self.cli("check", self.src, status=1))

    def test_beats(self):
        f = self.src / "beats.json"
        beats = json.loads(f.read_text(encoding="utf-8"))
        beats[1]["kind"] = beats[0]["kind"]
        beats[2]["hook"] = beats[0]["hook"]
        f.write_text(json.dumps(beats), encoding="utf-8")
        report = self.cli("check", self.src, status=1)
        self.assertIn("第2集 与上一集卡点同类", report)
        self.assertIn("第3集 与前文尾钩完全重复", report)

    def test_scene_gap(self):
        self.replace(self.script, "### 03-2", "### 03-3")
        self.assertIn("场号不连续", self.cli("check", self.src, status=2))

    def test_invalid_json(self):
        (self.src/"brief.json").write_text('{"x":1,"x":2}', encoding="utf-8")
        self.assertIn("重复", self.cli("check", self.src, status=2))

    def test_outline_length(self):
        (self.src/"beats.json").write_text('[]', encoding="utf-8")
        self.assertIn("数量不符", self.cli("check", self.src, status=2))


if __name__ == "__main__":
    unittest.main()
