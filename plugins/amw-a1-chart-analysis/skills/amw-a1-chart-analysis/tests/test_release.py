"""Release metadata: every manifest declares one version, or installed copies never see an update."""
import json
from pathlib import Path
import re
import unittest

SKILL = Path(__file__).resolve().parents[1]
PLUGIN = SKILL.parents[1]
REPO = PLUGIN.parents[1]


class ReleaseVersion(unittest.TestCase):
    def test_all_manifests_and_engine_strings_agree(self):
        versions = {
            "claude": json.loads((PLUGIN/".claude-plugin"/"plugin.json").read_text())["version"],
            "codex": json.loads((PLUGIN/".codex-plugin"/"plugin.json").read_text())["version"],
            "agent-plugins": json.loads((PLUGIN/"plugin.json").read_text())["version"],
        }
        for name in ("signals.py","ohlc_pipeline.py"):
            found = re.findall(r'"strategy_version":"([^"]+)"',(SKILL/"scripts"/name).read_text())
            self.assertTrue(found,name)
            versions.update({f"{name}#{i}":v for i,v in enumerate(found)})
        marketplace = REPO/".claude-plugin"/"marketplace.json"
        if marketplace.exists():
            entry = next(p for p in json.loads(marketplace.read_text())["plugins"]
                         if p["name"]=="amw-a1-chart-analysis")
            # Claude Code reads the version from plugin.json; it must not be set twice.
            self.assertNotIn("version",entry)
            self.assertEqual(entry["source"],"./plugins/amw-a1-chart-analysis")
        self.assertEqual(len(set(versions.values())),1,versions)

    def test_app_zip_is_built_from_the_repo_skill(self):
        import sys
        import tempfile
        import zipfile
        sys.path.insert(0,str(PLUGIN))
        from build_app_zip import build
        with tempfile.TemporaryDirectory() as tmp:
            path,count,_ = build(Path(tmp)/"a.zip")
            first = Path(path).read_bytes()
            build(Path(tmp)/"b.zip")
            self.assertEqual(first,(Path(tmp)/"b.zip").read_bytes())
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
            self.assertIn("amw-a1-chart-analysis/scripts/analyze.py",names)
            self.assertFalse(any("/tests/" in n or "openai.yaml" in n for n in names))


if __name__=="__main__":
    unittest.main()
