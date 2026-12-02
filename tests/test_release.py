"""Release contracts exercised with real archives, files and HTTP."""

import base64
import copy
import hashlib
import math
import http.server
import io
import json
import plistlib
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

from catalogue.archive import PASSAGES, TABLE_KEYS, QualityError, inspect_archive
from catalogue.cli import publication_lock, schedule
from catalogue.config import load
from catalogue.discovery import dataset_readme, prepare_archive
from catalogue.document_inputs import Inputs
from catalogue.documents import digest, provider_contracts
from catalogue.provider_catalogue import prepare as prepare_provider
from catalogue.publish import file_url, revision_from_result, verify_download
from catalogue.structure_errors import permanent_structure_errors

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT_CONTRACT = json.loads((ROOT / "tests/fixtures/document-contract.json").read_text())
# The embedder an archive's passages come from: the sha256 of each artifact it pins and the dimensions of its space.
EMBEDDER = {"artifacts": {"weights": "e" * 64, "dense2": "f" * 64}, "dimensions": 4}


def passage(document, position=0, vector=(0.5, -0.25, 0.125, 1.0)):
    """A search passage of `document`, as the harvester carries it: its vector as little-endian float32, base64."""
    return {"provider": document["provider"], "dataset_id": document["dataset_id"], "language": document["language"],
            "position": position, "node_id": f"{document['provider']}:{document['dataset_id']}:"
                                             f"{document['language']}:{position}",
            "text": f"{document['text']} {position}", "text_hash": document["text_hash"],
            "projection": document["projection"],
            "embedding": base64.b64encode(struct.pack(f"<{len(vector)}f", *vector)).decode()}
TEMPLATE = ("An error occured while trying to retrieve mapping set for dataflow: {agency}+{id}+{version}: \n"
            " Dataflow 'urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow={agency}:{id}({version})' doesn't contain a mapping set")
BODY = ("An error occured while trying to retrieve mapping set for dataflow: IT1+115_362+1.0: \n"
        " Dataflow 'urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=IT1:115_362(1.0)' doesn't contain a mapping set")


def rows(contract=DOCUMENT_CONTRACT):
    result = {table: [] for table in TABLE_KEYS}
    result["opendata_catalog"] = [
        {
            "provider": "sample",
            "dataset_id": "a",
            "title": "Population",
            "names": {"en": "Population"},
            "active": True,
            "served": True,
            "structure_available": True,
            "searchable": True,
            "retired": False,
            "licence": "source terms",
        }
    ]
    result["opendata_structures"] = [
        {
            "provider": "sample",
            "dataset_id": "a",
            "harvested_at": "2026-01-01T00:00:00Z",
            "error": None,
        }
    ]
    result["opendata_documents"] = [
        {
            "provider": "sample",
            "dataset_id": "a",
            "language": "en",
            "text": "Title\nPopulation\n\nSummary\nPopulation by territory.",
        }
    ]
    result["opendata_terms"] = [
        {
            "provider": "sample",
            "language": "en",
            "scope": "codelist:AREA",
            "code": "A",
            "name": "Area A",
        }
    ]
    result["opendata_structure_dims"] = [
        {
            "provider": "sample",
            "structure_id": "S",
            "dimension_id": "D",
            "concept_scope": "codelist:AREA",
            "concept_id": "AREA",
            "codelist_scope": "codelist:AREA",
        }
    ]
    return prove(result, contract)


def prove(result, contract=DOCUMENT_CONTRACT):
    """The tables with their one document's proof written from them, as the harvester writes it."""
    document = result["opendata_documents"][0]
    document["text_hash"] = hashlib.sha256(document["text"].encode()).hexdigest()
    row = result["opendata_catalog"][0]
    inputs = Inputs(result, contract, digest)
    document["projection"] = {
        "contract_sha256": digest(provider_contracts(contract)[row["provider"]]), "authority": "native_metadata",
        "source_language": "en",
        "source_sha256": digest(inputs.envelope(inputs.prepare(row), "en", {"title": row["title"], "metadata": {
            field: row.get(field) for field in (
                "names", "descriptions", "category_paths", "keywords", "caveat",
                "filters", "sources", "period_start", "period_end", "freshness",
            )
        }})),
        "text_sha256": document["text_hash"],
    }
    return result


def write_archive(path, tables, declared=None, *, contract=DOCUMENT_CONTRACT, snapshot_schema=7, embedder=EMBEDDER):
    """An archive of `tables`, its search passages the rows under `PASSAGES` (none when absent), counted apart from
    the tables as the harvester counts them; `declared` overrides the counts, the passages' too."""
    passages = tables.get(PASSAGES, [])
    tables = {name: body for name, body in tables.items() if name != PASSAGES}
    counts = {name: len(body) for name, body in tables.items()} if declared is None else dict(declared)
    payloads = {
        f"{name}.jsonl": "".join(json.dumps(row) + "\n" for row in body).encode()
        for name, body in {**tables, PASSAGES: passages}.items()
    }
    manifest = {
        "schema_version": snapshot_schema,
        "taken_at": "2026-01-01T00:00:00Z",
        "tables": {name: count for name, count in counts.items() if name != PASSAGES},
        "passages": {"rows": counts.get(PASSAGES, len(passages)), "embedder": embedder},
        "document_contract": contract,
        "document_contract_sha256": digest(contract),
        "document_membership": {"documents": len(tables["opendata_documents"]), "missing": 0, "undeclared": 0, "contract_sha256": digest(contract)},
        "members": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for name, data in payloads.items()
        },
    }
    with tarfile.open(path, "w:gz") as archive:
        payloads["manifest.json"] = json.dumps(manifest).encode()
        for name, data in payloads.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


class Releases(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.archive = self.directory / "snapshot.tar.gz"
        self.config = load(ROOT / "publisher.example.toml")
        self.policy = copy.deepcopy(self.config["quality"])
        self.policy["minimum_datasets"] = 1
        self.policy["providers"] = {"sample": {"languages": ["en"], "vocabulary": True, "vocabulary_scopes": "prefixed"}}
        self.contract = copy.deepcopy(DOCUMENT_CONTRACT)
        self.policy["document_contract_sha256"] = digest(self.contract)

    def inspect(self, data):
        write_archive(self.archive, data, contract=self.contract)
        return inspect_archive(self.archive, self.policy)

    def test_valid_release_has_verified_counts_and_digest(self):
        result = self.inspect(rows())
        self.assertEqual(result["issues"], [])
        self.assertEqual(
            result["sha256"], hashlib.sha256(self.archive.read_bytes()).hexdigest()
        )
        self.assertEqual(result["bytes"], self.archive.stat().st_size)
        self.assertEqual(result["tables"]["opendata_catalog"], 1)

    def test_the_relation_graph_travels_whole_and_names_only_datasets_the_catalogue_holds(self):
        data = rows()
        data["opendata_relation_nodes"] = [
            {"id": "dataset:sample:a", "kind": "dataset", "name": "Population", "level": None, "attrs": {}},
            {"id": "place:ITG2", "kind": "place", "name": "Sardegna", "level": "region", "attrs": {"code": "ITG2"}}]
        data["opendata_relation_edges"] = [
            {"source": "dataset:sample:a", "kind": "covers", "target": "place:ITG2", "origin": "opendata_held_codes"}]
        report = self.inspect(data)
        self.assertEqual(report["tables"]["opendata_relation_nodes"], 2)
        self.assertEqual(report["tables"]["opendata_relation_edges"], 1)
        data["opendata_relation_nodes"].append(
            {"id": "dataset:sample:absent", "kind": "dataset", "name": "Absent", "level": None, "attrs": {}})
        with self.assertRaisesRegex(ValueError, "names a dataset the catalogue does not hold"):
            self.inspect(data)
        data["opendata_relation_nodes"].pop()
        data["opendata_relation_edges"][0]["origin"] = ""
        with self.assertRaisesRegex(ValueError, "requires the list it was read from"):
            self.inspect(data)

    def test_current_archive_retains_dated_native_held_codes(self):
        data = rows()
        data["opendata_held_codes"] = [{"provider": "sample", "dataset_id": "a", "dimension_id": "TIME_PERIOD",
                                        "codes": ["2024", "2025"], "checked_on": "2026-01-01", "origin": "source"}]
        report = self.inspect(data)
        self.assertEqual(report["tables"]["opendata_held_codes"], 1)
        self.assertEqual(report["manifest"]["schema_version"], 7)

    def test_snapshot_without_the_current_schema_is_rejected(self):
        write_archive(self.archive, rows(), snapshot_schema=5)
        with self.assertRaisesRegex(ValueError, "schema_version must be 7"):
            inspect_archive(self.archive, self.policy)

    def test_passages_of_the_documents_travel_with_the_embedder_that_made_them(self):
        data = rows(self.contract)
        data[PASSAGES] = [passage(data["opendata_documents"][0], position) for position in (0, 1)]
        report = self.inspect(data)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["manifest"]["passages"], {"rows": 2, "embedder": EMBEDDER})
        self.assertNotIn(PASSAGES, report["tables"])

    def test_a_passage_that_is_not_its_documents_or_not_a_vector_of_its_space_is_refused(self):
        def changed(**fields):
            data = rows(self.contract)
            data[PASSAGES] = [{**passage(data["opendata_documents"][0]), **fields}]
            return data

        document = rows(self.contract)["opendata_documents"][0]
        for case, data, message in (
            ("older text", changed(text_hash="0" * 64), "not of its document's text and projection"),
            ("other projection", changed(projection={**document["projection"], "text_sha256": "0" * 64}),
             "not of its document's text and projection"),
            ("no document", changed(dataset_id="b", node_id="sample:b:en:0"), "not of its document's text"),
            ("not at its place", changed(node_id="sample:a:en:7"), "not at its place in its document"),
            ("another space", changed(embedding=base64.b64encode(struct.pack("<3f", 0, 0, 1)).decode()),
             "not a vector of 4 finite float32"),
            ("not finite", changed(embedding=base64.b64encode(struct.pack("<4f", 0, 0, 1, math.nan)).decode()),
             "not a vector of 4 finite float32"),
            ("not base64", changed(embedding="!"), "not a vector of 4 finite float32"),
            ("more fields", changed(extra=1), "does not hold exactly the passage fields"),
        ):
            with self.subTest(case):
                with self.assertRaisesRegex(ValueError, message):
                    self.inspect(data)

    def test_passages_must_match_their_manifest_count_and_name_their_embedder(self):
        data = rows(self.contract)
        data[PASSAGES] = [passage(data["opendata_documents"][0])]
        declared = {name: len(body) for name, body in data.items() if name != PASSAGES} | {PASSAGES: 2}
        write_archive(self.archive, data, declared, contract=self.contract)
        with self.assertRaisesRegex(ValueError, "opendata_passages: manifest count 2 does not match 1"):
            inspect_archive(self.archive, self.policy)
        for embedder in ({"artifacts": {}, "dimensions": 4}, {"artifacts": {"weights": "e" * 64}, "dimensions": 0},
                         {"artifacts": {"weights": "short"}, "dimensions": 4}):
            with self.subTest(embedder=embedder):
                write_archive(self.archive, data, contract=self.contract, embedder=embedder)
                with self.assertRaisesRegex(ValueError, "embedder must name"):
                    inspect_archive(self.archive, self.policy)

    def test_held_codes_require_their_source_codes_date_and_origin(self):
        row = {"provider": "sample", "dataset_id": "a", "dimension_id": "TIME_PERIOD",
               "codes": ["2025"], "checked_on": "2026-01-01", "origin": "source"}
        for field, value in (("codes", []), ("codes", [None]), ("checked_on", None),
                             ("checked_on", "unknown"), ("origin", "")):
            with self.subTest(field=field, value=value):
                data = rows()
                data["opendata_held_codes"] = [{**row, field: value}]
                with self.assertRaises(ValueError):
                    self.inspect(data)

    def test_held_codes_cannot_reference_an_absent_catalogue_dataset(self):
        data = rows()
        data["opendata_held_codes"] = [{"provider": "sample", "dataset_id": "absent", "dimension_id": "TIME_PERIOD",
                                        "codes": ["2025"], "checked_on": "2026-01-01", "origin": "source"}]
        with self.assertRaises(QualityError):
            self.inspect(data)

    def test_document_inputs_resolve_structures_from_bounded_storage(self):
        data = rows(self.contract)
        structure = data["opendata_structures"].pop()
        requested = []

        def lookup(identity):
            requested.append(identity)
            return structure

        prepared = Inputs(data, self.contract, digest, structure_lookup=lookup).prepare(
            data["opendata_catalog"][0]
        )

        self.assertEqual(requested, [("sample", "a")])
        self.assertEqual(prepared.structure["error"], None)

    def test_native_bindings_resolve_exact_content_and_receipts(self):
        data = rows()
        body = b"native source"
        checksum = hashlib.sha256(body).hexdigest()
        data["opendata_native_objects"] = [{
            "sha256": checksum,
            "body": base64.b64encode(body).decode(),
        }]
        data["opendata_native_bindings"] = [{
            "provider": "sample",
            "dataset_id": "a",
            "projection_sha256": "0" * 64,
            "graph_sha256": checksum,
            "flow_sha256": checksum,
            "receipts": [{"sha256": checksum, "bytes": len(body)}],
        }]
        self.assertEqual(self.inspect(data)["tables"]["opendata_native_objects"], 1)

        data["opendata_native_objects"] = []
        with self.assertRaisesRegex(QualityError, "native binding objects are missing"):
            self.inspect(data)

    def test_native_receipt_requires_an_immutable_object_identity(self):
        data = rows()
        data["opendata_native_bindings"] = [{
            "provider": "sample",
            "dataset_id": "a",
            "projection_sha256": "0" * 64,
            "graph_sha256": "1" * 64,
            "flow_sha256": "2" * 64,
            "receipts": [{"sha256": "not-a-digest", "bytes": 1}],
        }]
        with self.assertRaisesRegex(ValueError, "invalid source receipt"):
            self.inspect(data)

    def test_provider_release_has_an_explicit_scope_and_viewer(self):
        write_archive(self.archive, rows(), contract=self.contract)
        directory = self.directory / "provider-release"
        directory.mkdir()

        report, files, archive = prepare_provider(
            self.archive,
            directory,
            "sample",
            "providers/sample",
            1,
            {**self.config, "quality": self.policy},
            ROOT / "README.provider.md",
            ROOT / "viewer.json",
            config_name="planning_layers",
        )

        self.assertEqual(report["scope"], {
            "providers": ["sample"],
            "minimum_datasets": 1,
        })
        self.assertEqual(archive, "providers/sample/open-data-catalogue.tar.gz")
        self.assertEqual(len((directory / "providers/sample/catalogue.jsonl").read_text().splitlines()), 1)
        self.assertEqual(json.loads((directory / "providers/sample/viewer.json").read_text())["source_sha256"], report["sha256"])
        self.assertEqual(json.loads((directory / "providers/sample/viewer.json").read_text())["config_name"], "planning_layers")
        self.assertEqual(set(files), {
            "providers/sample/open-data-catalogue.tar.gz",
            "providers/sample/manifest.json",
            "providers/sample/quality.json",
            "providers/sample/SHA256SUMS",
            "providers/sample/README.md",
            "providers/sample/catalogue.jsonl",
            "providers/sample/viewer.json",
        })

    def test_provider_release_refuses_an_unscoped_provider_or_weak_count(self):
        write_archive(self.archive, rows(), contract=self.contract)
        for provider, minimum, message in (
            ("unknown", 1, "nonempty subset"),
            ("sample", 2, "below 2"),
        ):
            with self.subTest(provider=provider, minimum=minimum):
                directory = self.directory / f"provider-{provider}-{minimum}"
                directory.mkdir()
                with self.assertRaisesRegex(ValueError, message):
                    prepare_provider(
                        self.archive,
                        directory,
                        provider,
                        "providers/sample",
                        minimum,
                        {**self.config, "quality": self.policy},
                        ROOT / "README.provider.md",
                        ROOT / "viewer.json",
                        config_name="sample_catalogue",
                    )

    def test_provider_viewer_rejects_invalid_names_before_staging(self):
        for name in ("", "milano-pgt_catalogue", "Planning", "../planning", None):
            with self.subTest(name=name):
                directory = self.directory / "invalid-viewer"
                with self.assertRaisesRegex(ValueError, "canonical identifier"):
                    prepare_provider(
                        self.archive, directory, "sample", "providers/sample", 1,
                        {**self.config, "quality": self.policy},
                        ROOT / "README.provider.md", ROOT / "viewer.json",
                        config_name=name,
                    )
                self.assertFalse(directory.exists())

    def test_native_english_documents_cover_declared_italian_queries_without_translation(self):
        report = self.inspect(rows())
        self.assertEqual(report["manifest"]["document_contract"]["searches"]["it"], {"sample": "en"})
        self.assertEqual(report["metrics"]["missing_documents"], 0)
        self.assertEqual(report["metrics"]["undeclared_documents"], 0)

    def test_undeclared_italian_copy_is_refused_even_when_it_has_a_valid_text_hash(self):
        data = rows()
        data["opendata_documents"].append({**data["opendata_documents"][0], "language": "it"})
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["undeclared_documents"], 1)

    def test_projection_requires_actual_native_title_and_current_source_metadata(self):
        for change in ({"names": {}}, {"period_start": "2025"}):
            with self.subTest(change=change):
                data = rows()
                data["opendata_catalog"][0].update(change)
                with self.assertRaises(QualityError) as caught:
                    self.inspect(data)
                self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_old_projection_is_not_invented_from_matching_text_hash(self):
        data = rows()
        del data["opendata_documents"][0]["projection"]
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_projection_covers_licence_structure_values_and_native_periods(self):
        for table, change in (
            ("opendata_catalog", {"licence": "Changed source terms"}),
            ("opendata_catalog", {"attribution": "Changed attribution"}),
            ("opendata_structures", {"time": {"start": "2000", "end": "2005"}}),
            ("opendata_structures", {"dimensions": [{"id": "AREA", "values": [{"code": "B", "name": "Area B"}]}]}),
        ):
            with self.subTest(table=table, change=change):
                data = rows()
                data[table][0].update(change)
                with self.assertRaises(QualityError) as caught:
                    self.inspect(data)
                self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_a_document_proof_covers_the_codes_its_build_listed(self):
        data = rows()
        data["opendata_document_codes"] = [{"provider": "sample", "dataset_id": "a", "dimension_id": "D",
                                            "codes": ["A"]}]
        prove(data, self.contract)
        self.assertEqual(self.inspect(data)["issues"], [])
        data["opendata_document_codes"][0]["codes"] = ["A", "B"]
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_a_document_proof_under_the_whole_contract_is_not_its_providers(self):
        data = rows()
        data["opendata_documents"][0]["projection"]["contract_sha256"] = digest(self.contract)
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_an_archive_without_the_document_codes_is_rejected(self):
        data = rows()
        del data["opendata_document_codes"]
        with self.assertRaisesRegex(ValueError, "exactly the declared JSONL tables"):
            self.inspect(data)

    def test_changed_renderer_implementation_rejects_held_document_proofs(self):
        self.contract["rendering"]["implementations"]["sample"]["files"]["tests/test_release.py"] = "0" * 64
        self.policy["document_contract_sha256"] = digest(self.contract)
        with self.assertRaises(QualityError) as caught:
            self.inspect(rows())
        self.assertEqual(caught.exception.report["metrics"]["invalid_document_projections"], 1)

    def test_inactive_catalogue_records_are_preserved_without_current_documents(self):
        data = rows()
        data["opendata_catalog"][0]["active"] = False
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["undeclared_documents"], 1)
        data["opendata_documents"] = []
        self.assertEqual(self.inspect(data)["tables"]["opendata_catalog"], 1)

    def test_a_retired_catalogue_row_is_refused(self):
        data = rows()
        data["opendata_catalog"][0]["retired"] = True
        with self.assertRaisesRegex(ValueError, "is retired"):
            self.inspect(data)
        del data["opendata_catalog"][0]["retired"]
        with self.assertRaisesRegex(ValueError, "'retired' must be boolean"):
            self.inspect(data)

    def test_contract_pin_and_zero_missing_requirement_cannot_be_skipped(self):
        self.policy["document_contract_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "contract digest"):
            self.inspect(rows())
        self.policy["document_contract_sha256"] = digest(self.contract)
        self.policy["maximum_missing_documents"] = 1
        with self.assertRaisesRegex(ValueError, "maximum_missing_documents=0"):
            self.inspect(rows())

    def test_partial_harvest_and_missing_licence_are_rejected(self):
        data = rows()
        data["opendata_structures"][0]["error"] = ""
        data["opendata_catalog"][0]["licence"] = None
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["structure_errors"], 1)
        self.assertEqual(caught.exception.report["metrics"]["missing_licences"], 1)

    def test_a_declared_permanent_structure_error_is_reported_apart(self):
        self.contract["rendering"]["providers"]["sample"] = {
            "id": "sample", "driver": "sdmx",
            "extra": {"dataflow_permanent_errors": [{"status": 500, "body_template": TEMPLATE}]},
        }
        self.policy["document_contract_sha256"] = digest(self.contract)
        data = rows(self.contract)
        data["opendata_structures"][0]["error"] = "sample answered 500: " + BODY
        row = data["opendata_catalog"][0]
        source = {"title": row["title"], "metadata": {field: row.get(field) for field in (
            "names", "descriptions", "category_paths", "keywords", "caveat", "filters", "sources", "period_start", "period_end", "freshness",
        )}}
        inputs = Inputs(data, self.contract, digest)
        data["opendata_documents"][0]["projection"]["source_sha256"] = digest(inputs.envelope(inputs.prepare(row), "en", source))
        self.assertEqual(self.inspect(rows(self.contract))["metrics"]["permanent_structure_errors"], 0)
        report = self.inspect(data)
        self.assertEqual(report["metrics"]["permanent_structure_errors"], 1)
        self.assertEqual(report["metrics"]["structure_errors"], 0)
        self.assertEqual(permanent_structure_errors(self.archive), [
            {"provider": "sample", "dataset_id": "a", "error": "sample answered 500: " + BODY},
        ])
        data["opendata_structures"][0]["error"] = (
            "sample/rest: request failed after 8 attempts: sample answered 500: " + BODY
        )
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["structure_errors"], 1)

    def test_licences_are_required_for_served_datasets_only(self):
        data = rows()
        data["opendata_catalog"][0]["licence"] = None
        data["opendata_catalog"][0]["served"] = False
        data["opendata_catalog"][0]["searchable"] = False
        data["opendata_documents"] = []
        report = self.inspect(data)
        self.assertEqual(report["metrics"]["missing_licences"], 0)

    def test_missing_structure_and_language_are_rejected(self):
        data = rows()
        data["opendata_structures"] = []
        self.policy["providers"]["sample"]["languages"].append("it")
        self.contract["providers"]["sample"]["it"] = "native_metadata"
        self.contract["searches"] = {"it": {"sample": "it"}, "en": {"sample": "en"}}
        self.contract["rendering"]["words"]["it"] = {
            "sections": {"title": "Titolo", "summary": "Sintesi"}
        }
        self.policy["document_contract_sha256"] = digest(self.contract)
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["missing_structures"], 1)
        self.assertEqual(caught.exception.report["metrics"]["missing_documents"], 1)

    def test_legacy_scopes_and_missing_dimension_mappings_are_rejected(self):
        data = rows()
        data["opendata_terms"][0]["scope"] = "AREA"
        data["opendata_structure_dims"] = []
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertEqual(caught.exception.report["metrics"]["unscoped_terms"], 1)
        self.assertTrue(
            any("lacks" in issue for issue in caught.exception.report["issues"])
        )

    def test_orphan_document_and_unknown_vocabulary_reference_are_rejected(self):
        data = rows()
        data["opendata_documents"][0]["dataset_id"] = "unknown"
        data["opendata_structure_dims"][0]["concept_scope"] = "conceptscheme:MISSING"
        with self.assertRaises(QualityError) as caught:
            self.inspect(data)
        self.assertTrue(
            any(
                "no catalogue row" in issue
                for issue in caught.exception.report["issues"]
            )
        )
        self.assertTrue(
            any("no terms" in issue for issue in caught.exception.report["issues"])
        )

    def test_duplicate_rows_and_unknown_providers_are_rejected(self):
        data = rows()
        data["opendata_terms"].append(dict(data["opendata_terms"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            self.inspect(data)
        data = rows()
        data["opendata_catalog"][0]["provider"] = "unknown"
        with self.assertRaisesRegex(ValueError, "no release policy"):
            self.inspect(data)

    def test_an_unarchived_provider_must_have_no_datasets_and_any_other_at_least_one(self):
        # A provider whose rows are discovery entries without a structure, which the harvester's export leaves out.
        self.policy.update(minimum_datasets=0, unarchived_providers=["sample"])
        self.policy["providers"]["sample"]["vocabulary"] = False
        empty = {table: [] for table in rows()}
        self.assertEqual(self.inspect(empty)["issues"], [])
        with self.assertRaises(QualityError) as caught:
            self.inspect(rows())
        self.assertIn("unarchived provider 'sample' has 1 datasets in the archive", caught.exception.report["issues"])
        self.policy["unarchived_providers"] = []
        with self.assertRaises(QualityError) as caught:
            self.inspect(empty)
        self.assertIn("required provider 'sample' has no datasets", caught.exception.report["issues"])

    def test_table_set_and_manifest_counts_are_not_advisory(self):
        data = rows()
        del data["opendata_labels"]
        with self.assertRaisesRegex(ValueError, "exactly"):
            self.inspect(data)
        data = rows()
        declared = {name: len(body) for name, body in data.items()}
        declared["opendata_terms"] += 1
        write_archive(self.archive, data, declared)
        with self.assertRaisesRegex(ValueError, "does not match"):
            inspect_archive(self.archive, self.policy)

    def test_policy_exceptions_are_explicit_and_retained_in_the_report(self):
        data = rows()
        data["opendata_catalog"][0]["licence"] = None
        self.policy["maximum_missing_licences"] = 1
        row = data["opendata_catalog"][0]
        source = {"title": row["title"], "metadata": {field: row.get(field) for field in (
            "names", "descriptions", "category_paths", "keywords", "caveat", "filters", "sources", "period_start", "period_end", "freshness",
        )}}
        inputs = Inputs(data, self.contract, digest)
        data["opendata_documents"][0]["projection"]["source_sha256"] = digest(inputs.envelope(inputs.prepare(row), "en", source))
        result = self.inspect(data)
        self.assertEqual(result["metrics"]["missing_licences"], 1)
        self.assertEqual(result["policy"]["maximum_missing_licences"], 1)

    def test_readme_comes_from_the_validated_snapshot(self):
        report = self.inspect(rows())
        rendered = dataset_readme(
            ROOT / "README.dataset.md", self.config, report, [], "configs: []"
        )
        self.assertIn(report["sha256"], rendered)
        self.assertIn("| opendata_catalog | 1 |", rendered)
        invalid = self.directory / "README.md"
        invalid.write_text("Missing fields", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "placeholder"):
            dataset_readme(invalid, self.config, report, [], "configs: []")

    def test_an_existing_archive_is_staged_as_a_complete_release(self):
        write_archive(self.archive, rows(), contract=self.contract)
        directory = self.directory / "release"
        directory.mkdir()
        config = {**self.config, "quality": self.policy}

        report = prepare_archive(directory, config, self.archive)

        target = directory / config["hub"]["archive"]
        self.assertEqual(target.read_bytes(), self.archive.read_bytes())
        self.assertEqual(json.loads((directory / "quality.json").read_text()), report)
        self.assertEqual(json.loads((directory / "manifest.json").read_text()), report["manifest"])
        self.assertEqual(
            (directory / "SHA256SUMS").read_text(),
            f"{report['sha256']}  {target.name}\n",
        )
        self.assertIn(report["sha256"], (directory / "README.md").read_text())
        viewer_manifest = json.loads((directory / "viewer-manifest.json").read_text())
        self.assertEqual(viewer_manifest["files"][0]["path"], "viewer/catalogue.jsonl")
        self.assertEqual(viewer_manifest["files"][0]["rows"], 1)
        metadata = json.loads(
            next(
                line.removeprefix("configs: ")
                for line in (directory / "README.md").read_text().splitlines()
                if line.startswith("configs: ")
            )
        )
        self.assertEqual(metadata[0]["data_files"][0]["path"], "viewer/catalogue.jsonl")

    def test_the_dataset_card_lists_declared_permanent_errors_escaped(self):
        report = {"manifest": {"taken_at": "2026-01-01T00:00:00Z"}, "tables": {}, "providers": {},
                  "metrics": {"permanent_structure_errors": 1}, "sha256": "0" * 64, "bytes": 1}
        errors = [{"provider": "sample", "dataset_id": "a", "error": "sample answered 500: a|b\nc"}]
        rendered = dataset_readme(
            ROOT / "README.dataset.md", self.config, report, errors, "configs: []"
        )
        self.assertIn("| sample | `a` | sample answered 500: a&#124;b c |", rendered)
        self.assertIn(
            "| none | | |",
            dataset_readme(
                ROOT / "README.dataset.md", self.config, report, [], "configs: []"
            ),
        )

    def test_configuration_requires_all_fields_and_rejects_invalid_types(self):
        original = (ROOT / "publisher.example.toml").read_text(encoding="utf-8")
        target = self.directory / "publisher.toml"
        for source in (
            original.replace("maximum_missing_licences = 0\n", ""),
            original.replace(
                "maximum_structure_errors = 0", "maximum_structure_errors = true"
            ),
            original.replace("schema = 6", "schema = true"),
            original.replace(
                'archive = "open-data-catalogue.tar.gz"',
                'archive = "../archive.tar.gz"',
            ),
            original.replace("interval_seconds = 86400", "interval_seconds = 0"),
            original.replace("unarchived_providers = []\n", ""),
            original.replace("unarchived_providers = []", 'unarchived_providers = ["absent"]'),
            original.replace("unarchived_providers = []", 'unarchived_providers = ["istat"]'),
            original.replace("unarchived_providers = []", 'unarchived_providers = ["dvns", "dvns"]'),
        ):
            with self.subTest(source=source[:30]):
                self.assertNotEqual(source, original)
                target.write_text(source, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load(target)

    def test_concurrent_publisher_is_refused_without_removing_the_owner_lock(self):
        with publication_lock(self.directory):
            with (
                self.assertRaisesRegex(RuntimeError, "publisher lock is held"),
                publication_lock(self.directory),
            ):
                self.fail("another publisher entered")
            self.assertTrue((self.directory / ".publisher.lock").is_file())
        with publication_lock(self.directory):
            self.assertTrue((self.directory / ".publisher.lock").is_file())

    def test_schedule_has_explicit_paths_and_does_not_install_a_job(self):
        configured = copy.deepcopy(self.config)
        configured["schedule"]["log"] = self.directory / "logs" / "publisher.log"
        output = self.directory / "catalogue.plist"
        schedule(ROOT / "publisher.example.toml", configured, output)
        with output.open("rb") as stream:
            definition = plistlib.load(stream)
        self.assertEqual(definition["ProgramArguments"][-1], "release")
        self.assertEqual(definition["StartInterval"], 86400)
        self.assertIs(definition["RunAtLoad"], False)
        self.assertNotIn("StartCalendarInterval", definition)
        self.assertNotIn("-lc", definition["ProgramArguments"])
        with self.assertRaises(FileExistsError):
            schedule(ROOT / "publisher.example.toml", configured, output)

    def test_calendar_schedule_uses_only_its_declared_fields(self):
        configured = copy.deepcopy(self.config)
        settings = configured["schedule"]
        del settings["interval_seconds"]
        del settings["run_at_load"]
        settings.update(action="prepare", weekday=1, hour=3, minute=0)
        output = self.directory / "calendar.plist"
        schedule(ROOT / "publisher.example.toml", configured, output)
        with output.open("rb") as stream:
            definition = plistlib.load(stream)
        self.assertEqual(
            definition["StartCalendarInterval"],
            {"Weekday": 1, "Hour": 3, "Minute": 0},
        )
        self.assertNotIn("StartInterval", definition)
        self.assertNotIn("RunAtLoad", definition)

    def test_cli_requires_configuration_and_never_assumes_publication(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "update")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("required", completed.stderr)


class Publication(unittest.TestCase):
    def test_only_the_returned_dataset_commit_can_be_pinned(self):
        hub = load(ROOT / "publisher.example.toml")["hub"]
        revision = "a" * 40
        prefix = f"{hub['endpoint']}/datasets/{hub['repository']}"
        self.assertEqual(
            revision_from_result(
                json.dumps({"url": f"{prefix}/commit/{revision}"}), hub
            ),
            revision,
        )
        self.assertIn(f"/resolve/{revision}/", file_url(hub, revision, hub["archive"]))
        for url in (
            f"{prefix}/commit/main",
            f"{prefix}/tree/main",
            f"{prefix}-other/commit/{revision}",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                revision_from_result(json.dumps({"url": url}), hub)
        with self.assertRaises(ValueError):
            file_url(hub, "main", hub["archive"])

    def test_remote_verification_reads_real_bytes_not_an_etag(self):
        payload = b"verified catalogue payload"

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *arguments):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/archive"
            digest = hashlib.sha256(payload).hexdigest()
            verify_download(url, digest, len(payload), 5)
            with self.assertRaisesRegex(RuntimeError, f"actual_sha256={digest}"):
                verify_download(url, "0" * 64, len(payload), 5)
            with self.assertRaisesRegex(RuntimeError, f"expected_bytes={len(payload) - 1}"):
                verify_download(url, digest, len(payload) - 1, 5)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
