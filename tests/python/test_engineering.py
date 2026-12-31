"""Product entry points, migration guarantees, and real snapshot profiles (synthetic only)."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from investpilot.backup.snapshots import ALL, copy_profile, transfer
from investpilot.paths import data_directory
from investpilot.server.application import Service
from investpilot.server.http import serve
from investpilot.server.routes import LEGACY_API, STATIC, canonical_api
from investpilot.data.store import Store


class EngineeringCompatibility(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_default_directory_and_conflict_do_not_write(self):
        base = self.root / ".investpilot"
        with patch.dict(os.environ, {}, clear=True), patch.object(Path, "home", return_value=self.root):
            self.assertEqual(data_directory(), base / "data")
            self.assertFalse(base.exists())
            (base / "r1").mkdir(parents=True)
            self.assertEqual(data_directory(), base / "r1")
            (base / "data").mkdir()
            with self.assertRaisesRegex(ValueError, "INVESTPILOT_DATA_DIR"):
                data_directory()
            with patch.dict(os.environ, {"INVESTPILOT_DATA_DIR": str(base / "data")}):
                self.assertEqual(data_directory(), base / "data")
            self.assertFalse(list(base.rglob("*.sqlite3")))

    def test_unbuilt_checkout_provides_actionable_command_before_opening_stores(self):
        with patch("investpilot.server.http.ROOT", self.root), patch("investpilot.server.http.Service") as factory:
            with self.assertRaisesRegex(SystemExit, "investpilot build"):
                serve(None)
            factory.assert_not_called()

    def test_business_and_legacy_api_get_same_data_require_same_write_auth(self):
        svc = Service(Store(self.root / "evidence.sqlite3"))
        for old, name in LEGACY_API.items():
            entry = "catalog" if name in ("data", "research", "funds") else "state"
            query = [svc.dispatch("GET", f"/api/{prefix}/{entry}", {}, {"host":"localhost"}, b"", {"localhost"}) for prefix in (old, name)]
            self.assertEqual(query[0][0], 200, (name, query[0]))
            self.assertEqual(query[1][0], 200, (name, query[1]))
            self.assertEqual(query[0][1]["token"], query[1][1]["token"])
            for prefix in (old, name):
                url = f"/api/{prefix}/import"
                self.assertEqual(svc.dispatch("POST",url,{},{"host":"localhost"},b"{}",{"localhost"})[0],403)
                self.assertEqual(svc.dispatch("GET",url,{},{"host":"other"},b"",{"localhost"})[0],403)
                self.assertEqual(svc.dispatch("GET",url,{},{"host":"localhost","origin":"https://other"},b"",{"localhost"})[0],403)
        self.assertEqual(canonical_api("/api/r10/catalog"),"/api/r10/catalog")

    def test_static_public_names_and_templates(self):
        for old, name in LEGACY_API.items():
            for ext in ("css", "js"):
                self.assertEqual(STATIC[f"/static/{name}.{ext}"], STATIC[f"/{old}.{ext}"])
        self.assertEqual(STATIC["/templates/evidence.json"], STATIC["/r1-format.json"])
        self.assertEqual(STATIC["/templates/holdings.csv"], STATIC["/r2-template.csv"])

    def test_manifests_are_full_by_default_and_legacy_is_explicit(self):
        source, old, restored = (self.root / n for n in ("source","old","restored"))
        Service(Store(source / "evidence.sqlite3"))
        copy_profile("backup", source, old, ALL[:2])
        with self.assertRaises(ValueError):
            transfer("restore", old, restored)
        self.assertFalse(restored.exists())
        transfer("restore", old, restored, legacy=True)
        self.assertEqual({p.name for p in restored.glob("*.sqlite3")},set(ALL[:2]))
        with self.assertRaises(ValueError):
            transfer("restore", old, restored, legacy=True)
        manifest = json.loads((old / "backup.json").read_text())
        manifest["files"].pop(ALL[0])
        (old/"backup.json").write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            transfer("restore", old, self.root/"damaged", legacy=True)
        self.assertFalse((self.root/"damaged").exists())

    def test_semantic_consent_alias_preserves_existing_profile_and_rejects_disagreement(self):
        from investpilot.research.evidence import ResearchStore
        from investpilot.data.domain import Invalid
        market = Store(self.root / "evidence.sqlite3")
        research = ResearchStore(market)
        item = dict(instrument="SSE:600000:stock", name="QA", industry="QA",
                    date="2025-01-01", available_at="2025-01-02T00:00:00+08:00",
                    source="Synthetic QA", source_ref="file:fixture")
        def ingest(**flags):
            return research.import_(dict(authorized=True, records=[dict(item, **flags)]))
        self.assertEqual(ingest(use_r1_manual=True)["inserted"], 1)
        self.assertEqual(ingest(use_manual_evidence=True)["duplicates"], 1)
        with self.assertRaises(Invalid):
            ingest(use_manual_evidence=True, use_r1_manual=False)
        with self.assertRaises(Invalid):
            ingest(use_manual_evidence=1)
