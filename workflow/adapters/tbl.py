"""Thin file-contract adapter for TranslateBooksWithLLMs (TBL) — exact 3-file W2 bundle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from workflow.adapters._base import (
    BaseAdapter,
    VALID_CAST_GENDERS,
    active_projected_terms,
    always_inject_cast_gender_block,
    contextual_notes, verify_context, verify_projected_glossary_semantics,
)
from workflow.tests import validate_schemas as vs

_SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas"


def _flat_tbl_category(category: str) -> str:
    """Map NWU dotted `<domain>.<type>` (or flat prefix) to G5b-verified TBL dropdown enum."""
    raw = category.strip().lower()
    parts = raw.split(".", 1)
    leaf = parts[1] if len(parts) == 2 else parts[0]
    domain = parts[0]
    leaf_map = {
        "character": "character",
        "person": "character",
        "npc": "character",
        "cast": "character",
        "hero": "character",
        "place": "location",
        "location": "location",
        "region": "location",
        "world": "location",
        "organization": "organization",
        "faction": "organization",
        "sect": "organization",
        "guild": "organization",
        "item": "item",
        "weapon": "item",
        "artifact": "item",
        "relic": "item",
        "equipment": "item",
        "skill": "skill",
        "ability": "skill",
        "spell": "skill",
        "technique": "skill",
        "title": "title",
        "rank": "title",
        "honorific": "title",
        "creature": "creature",
        "monster": "creature",
        "beast": "creature",
        "species": "creature",
        "race": "creature",
        "event": "event",
        "era": "event",
        "arc": "event",
        "war": "event",
        "other": "other",
    }
    if leaf in leaf_map:
        return leaf_map[leaf]
    if domain in leaf_map:
        return leaf_map[domain]
    if domain == "object":
        return "item"
    return "term"


class TBLAdapter(BaseAdapter):
    adapter_id = "tbl"
    lane = "external_tbl"

    def serialize_delivery(
        self,
        *,
        out_dir: Path,
        source_clean_path: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        style_text: str,
        batch_id: str,
        adapter_config: dict[str, Any] | None = None,
    ) -> dict[str, Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        src_bytes = source_clean_path.read_bytes()
        src_text = src_bytes.decode("utf-8", errors="strict")
        dest_source = out_dir / "SOURCE_CLEAN.txt"
        dest_source.write_bytes(src_bytes)

        terms = active_projected_terms(master_glossary.get("terms", []), source_text=src_text)
        notes = list(contextual_notes(active_projected_terms(master_glossary.get("terms", []),source_text=src_text,include_branch_c=True)))
        if notes:
            style_text = style_text.rstrip() + "\n\nUse the glossary in context, not as automatic replacements.\n" + "\n".join(notes)
        projected_terms: list[dict[str, Any]] = []
        for t in terms:
            aliases = list(dict.fromkeys(str(v) for v in [t["source"], *(t.get("source_variants") or [])] if v))
            entry: dict[str, Any] = {
                "category": _flat_tbl_category(str(t.get("category", "lore.term"))),
                "source": "|".join(aliases),
                "target": str(t["target"]),
            }
            g = str(t.get("gender", "")).strip().lower()
            if g in VALID_CAST_GENDERS:
                entry["gender"] = g
            projected_terms.append(entry)

        glossary_payload = {
            "name": f"{novel_profile.get('novel_id', 'novel')}_{batch_id}",
            "source_lang": "zh",
            "target_lang": "vi",
            "terms": projected_terms,
        }
        dest_glossary = out_dir / "BATCH_GLOSSARY.json"
        dest_glossary.write_text(
            json.dumps(glossary_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        cast_block = always_inject_cast_gender_block(master_glossary.get("terms", []), source_text=src_text)
        body_parts = [style_text.strip()]
        if cast_block:
            body_parts.append(cast_block.strip())
        combined_body = "\n\n".join(p for p in body_parts if p)
        yaml_lines = ["translation: |-"]
        for ln in combined_body.splitlines():
            yaml_lines.append(f"  {ln}" if ln.strip() else "")
        dest_style = out_dir / "STYLE.yaml"
        dest_style.write_text("\n".join(yaml_lines) + "\n", encoding="utf-8", newline="\n")

        return {
            "source_clean": dest_source,
            "batch_glossary": dest_glossary,
            "style": dest_style,
        }

    def verify_delivery(
        self,
        *,
        delivery_dir: Path,
        master_glossary: dict[str, Any],
        novel_profile: dict[str, Any],
        w2_decisions: dict[str, Any] | None = None,
        expected_source_sha: str | None = None,
    ) -> list[str]:
        errors: list[str] = []
        for req in ("SOURCE_CLEAN.txt", "BATCH_GLOSSARY.json", "STYLE.yaml"):
            if not (delivery_dir / req).is_file():
                errors.append(f"TBL delivery missing required file: {req}")
        if errors:
            return errors

        style_text = (delivery_dir / "STYLE.yaml").read_bytes().decode("utf-8", errors="strict")
        errors.extend(f"W2_STYLE_INVALID:{e}" for e in vs.validate_style_yaml(style_text))

        try:
            bg_text = (delivery_dir / "BATCH_GLOSSARY.json").read_bytes().decode("utf-8", errors="strict")
            bg = vs.strict_json_loads(bg_text)
        except Exception as exc:
            return errors + [f"BATCH_GLOSSARY.json invalid JSON: {exc}"]

        bg_schema = vs.load_schema(_SCHEMAS_DIR, "BATCH_GLOSSARY.schema.json")
        errors.extend(f"W2_BATCH_GLOSSARY_SCHEMA:{e}" for e in vs.validate_json_schema(bg, bg_schema))
        errors.extend(f"W2_BATCH_GLOSSARY_INVARIANT:{e}" for e in vs.validate_batch_glossary_invariants(bg))
        if errors:
            return errors

        src_bytes = (delivery_dir / "SOURCE_CLEAN.txt").read_bytes()
        src_text = src_bytes.decode("utf-8", errors="strict")
        projected_pairs: list[tuple[str, str]] = []
        zero_hit_groups: list[tuple[int, list[str]]] = []
        for idx, item in enumerate(bg.get("terms", [])):
            parts = [p for p in str(item["source"]).split("|") if p]
            zero_hit_groups.append((idx, parts))
            tgt = str(item["target"])
            for alias in parts:
                projected_pairs.append((alias, tgt))
        errors.extend(verify_context(delivery_dir / "STYLE.yaml", master_glossary, src_text))
        errors.extend(
            verify_projected_glossary_semantics(
                projected_pairs=projected_pairs,
                master_glossary=master_glossary,
                source_text=src_text,
                artifact_label="BATCH_GLOSSARY.json",
                w2_decisions=w2_decisions,
                expected_source_sha=expected_source_sha,
                source_bytes=src_bytes,
                check_master_drift=True,
                check_zero_hit_groups=zero_hit_groups,
                check_branch_b_required=True,
                check_all_approved_required=True,
            )
        )
        return errors

    def expected_delivery_files(self, delivery_dir: Path) -> list[str]:
        return ["BATCH_GLOSSARY.json", "SOURCE_CLEAN.txt", "STYLE.yaml"]

    def primary_glossary_filename(self, delivery_dir: Path) -> str:
        return "BATCH_GLOSSARY.json"

    def primary_style_filename(self, delivery_dir: Path) -> str:
        return "STYLE.yaml"
