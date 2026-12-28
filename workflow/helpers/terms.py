"""Live meanings and chapter-specific renderings. Intervals are inclusive."""
from __future__ import annotations
import re
from typing import Any

DIMENSIONS = ("edition_id", "sense_id", "condition")


def has_workflow_note(text):
    """Flag review bookkeeping for the writer, never erase narrative context."""
    return bool(re.search(
        r"\b(?:(?:gate|cổng)\s+(?:mẫu\s+)?W[23]|W[23]\s+(?:sample\s+)?gate|(?:verified|checked|kiểm chứng)\s+(?:by\s+)?2B)\b",
        str(text or ""), re.I))


def has_unresolved_remark(text):
    """Flag possible open research, including legacy Vietnamese notes. Never decide approval."""
    return bool(re.search(
        r"\b(?:verify|needs? research|cần (?:xác nhận|xác minh|kiểm chứng|kiểm tra|đối chiếu|tra(?: cứu)?)|chưa xác nhận|tạm dịch)\b",
        str(text or ""), re.I))


def interval(row):
    lo, hi = row.get("from_chapter", 1), row.get("through_chapter")
    if type(lo) is not int or lo < 1 or hi is not None and (type(hi) is not int or hi < lo):
        raise ValueError("Invalid chapter interval")
    return lo, hi


def set_use(term, rule):
    """Replace just the intersection on this edition, sense and condition."""
    lo, hi = interval(rule)
    if not str(rule.get("target") or "").strip():
        raise ValueError("Missing target")
    if rule.get("sense_id") and rule["sense_id"] not in {s["sense_id"] for s in term.get("senses",[])}:
        raise ValueError("Unknown sense")
    keep = []
    for old in term.get("uses", []):
        a, b = interval(old)
        if (any(old.get(k) != rule.get(k) for k in DIMENSIONS)
                or b is not None and b < lo or hi is not None and a > hi):
            keep.append(old)
            continue
        if a < lo:
            keep.append(dict(old, through_chapter=lo - 1))
        if hi is not None and (b is None or hi < b):
            keep.append(dict(old, from_chapter=hi + 1))
    term["uses"] = sorted(keep + [rule], key=lambda r: interval(r)[0])


def single_name(term):
    senses = term.get("senses") or []
    return len(senses)==1 and senses[0].get("usage_type") in ("proper","proper_noun")


def sync_name(term, previous):
    if single_name(term) and term["senses"][0]["meaning"] == previous:
        term["senses"] = [dict(term["senses"][0], meaning=term["target"])]


def mismatches(terms):
    return [t["canonical_id"] for t in terms if single_name(t)
            and t.get("scope","global")=="global" and t.get("decision_status","approved")=="approved"
            and t["senses"][0]["meaning"]!=t["target"]]


def project(terms, edition=None, chapters=None, *, include_deprecated=False, texts=None):
    """Return copies. Conditional or mixed mappings belong in notes, never a flat table."""
    numbers = tuple(chapters or ())
    result = []
    for term in terms:
        if term.get("decision_status") == "deprecated":
            if include_deprecated:
                result.append(term)
            continue
        restricted = term.get("scope") in ("chapter","arc")
        # v1 arc rows without intervals used the legacy default. v2 rejects these on load.
        if not term.get("uses"):
            result.append(term)
            continue
        rules = [r for r in term["uses"] if not edition or (r.get("edition_id") or edition)==edition]
        active, labels = [], set()
        covered = set()
        for number in numbers or (None,):
            if number and texts is not None:
                body = texts.get(number,"")

                if not any(present(word,body) for word in [term["source"], *term.get("source_variants",[])] if word):
                    continue
            matches = [r for r in rules if number is None or
                       r.get("from_chapter",1) <= number and (r.get("through_chapter") is None or number <= r["through_chapter"])]
            if number and edition:
                matches = [r for r in matches if r.get("edition_id") or not any(
                    x.get("edition_id") and all(r.get(k)==x.get(k) for k in DIMENSIONS[1:]) for x in matches)]
            if number and restricted and not matches:
                continue
            covered.add(number)
            if not restricted and (not number or not any(not (r.get("condition") or r.get("sense_id")) for r in matches)):
                labels.add(term["target"])
            for r in matches:
                labels.add(r["target"])
                if r not in active:
                    active.append(r)
        if numbers and not covered:
            continue
        t = dict(term, uses=active)
        if len(labels)==1 and not (restricted and (not numbers or set(numbers)!=covered)):
            t["target"] = next(iter(labels))
            if t["target"] != term["target"]:
                if term.get("senses"):
                    from copy import deepcopy
                    t["senses"] = deepcopy(term["senses"])
                sync_name(t, term["target"])
        else:
            t["decision_status"] = "branch_c_watchlist"
            if labels and term["target"] not in labels:
                t["target"] = " / ".join(sorted(labels))
        notes = [f"C{r.get('from_chapter',1)}–{r.get('through_chapter') or '∞'} "
                 + " ".join(str(r[k]) for k in DIMENSIONS if r.get(k)) + " → " + r["target"] + (" · "+usage if (usage:=reading_note(r.get("usage_note"), target=r["target"])) else "") for r in active]
        if notes:
            t["remark"] = " · ".join(filter(None,[reading_note(term.get("remark"), target=t["target"]), *notes]))
        result.append(t)
    return result


def next_id(terms, novel):
    used = {t["canonical_id"] for t in terms}
    ids = [m.groups() for k in used if (m := re.fullmatch(r"(.+?_TERM_)(\d+)",k))]
    prefixes = {x for x,_ in ids}
    if len(prefixes)>1:
        raise ValueError("Mixed ID prefixes. Supply canonical_id for the new term.")
    prefix = next(iter(prefixes), novel + "_TERM_")
    return prefix + str(max((int(i) for _,i in ids),default=0)+1).zfill(max([4]+[len(i) for _,i in ids]))


def scoped_notes(records, state, numbers=None):
    return [r for r in records
            if (not r.get("edition_id") or r["edition_id"]==state.get("edition_id"))
            and (not r.get("batch_id") or r["batch_id"]==state.get("batch_id"))
            and (r.get("scope")!="batch" or r.get("batch_id") or r.get("chapter_id") in state.get("active_chapters",[]))
            and (not numbers or r.get("scope") in {"global","batch"} or r.get("chapter_id") in numbers)]


def live_glossary(doc):
    """Read pre-upgrade projects without rewriting or losing their archive."""
    if isinstance(doc,dict) and doc.get("schema_version")==2:
        return doc
    retired = {"target_lock","authority_tier","version","owner","occurrences_by_batch","change_history"}
    if isinstance(doc,dict) and isinstance(doc.get("terms"),list):
        return dict(doc,terms=[{k:v for k,v in row.items() if k not in retired} if isinstance(row,dict) else row for row in doc["terms"]])
    return doc


def normalize_watch(rows, *, strict=False):
    """Read old spellings without changing the meaning of an explicit empty list."""
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("w4_watchlist must be a list of objects")
    result = []
    seen = {}
    for row in rows:
        item = dict(row)
        if strict:
            for key in ("source","term_source","term_cn","expected_target","target","ordinary_senses_note","condition","context_condition"):
                if key in item and not isinstance(item[key], str):
                    raise ValueError(f"Row {len(result)+1}: invalid {key}")
            if "target" in item and item.setdefault("expected_target",item["target"]) != item.pop("target"):
                raise ValueError("Conflicting watch targets")
            if not item.get("ordinary_senses_note"):
                item["ordinary_senses_note"] = item.get("condition") or item.get("context_condition")
            if (item.get("branch") not in ("B","C") or not (item.get("expected_target") or "").strip()
                    or not (item.get("ordinary_senses_note") or "").strip()):
                raise ValueError(f"Row {len(result)+1}: supply branch B/C, expected_target, ordinary_senses_note")
            variants = item.get("source_variants",[])
            if not isinstance(variants,list) or any(not isinstance(x,str) or not x.strip() for x in variants):
                raise ValueError("Invalid source_variants")
        names = {str(item.pop(k) or "").strip() for k in ("source","term_source","term_cn") if k in item} - {""}
        if len(names) != 1:
            raise ValueError("Conflicting or missing watch source")
        name = item["term_cn"] = names.pop()
        if strict:
            key = (name,item["ordinary_senses_note"],item.get("condition"),item.get("context_condition"))
            value = (item["branch"],item["expected_target"])
            if seen.setdefault(key,value)!=value:
                raise ValueError("Conflicting watch decisions for "+name)
        result.append(item)
    return result


def review_terms(terms, edition, number):
    """Project first. Inactive names are search clues only."""
    for raw in live_glossary({"terms": terms})["terms"]:
        for term in project([raw], edition, [number]):
            labels = [raw["target"]]
            labels.extend(u["target"] for u in raw.get("uses", []) if u.get("edition_id",edition)==edition and u.get("from_chapter",1)<=number)
            labels.extend(v.get("stale_target") if isinstance(v,dict) else v for v in raw.get("deprecated_targets",[]))
            active = {term["target"], *(u["target"] for u in term.get("uses",[]))}
            past = sorted({v for v in labels if isinstance(v,str) and v.strip()} - active)
            yield dict(term, past_clues=past) if past else term


def old_names(term, text):
    """Avoid matching a shorter historical name inside a valid longer one."""
    if not term.get("past_clues"):
        return
    active = {term["target"], *(u["target"] for u in term.get("uses",[]))}
    spans = [(m.start(),m.end()) for word in active if word
             for m in re.finditer(re.escape(word),text,re.I)]
    for old in term.get("past_clues", []):
        if not old:
            continue
        left = r"(?<!\w)" if old[0].isalpha() and ord(old[0]) < 0x3000 else ""
        right = r"(?!\w)" if old[-1].isalpha() and ord(old[-1]) < 0x3000 else ""
        for m in re.finditer(left + re.escape(old) + right, text, re.I):
            if not any(i <= m.start() and m.end() <= j for i,j in spans):
                yield old
                break

_AUDIT_META_TOKENS = (
    r"(?:PASS|OK|FAIL|verified|approved|checked|accepted|reviewed|recorded|closed|"
    r"đạt|đã\s+duyệt|đã\s+kiểm|xác\s+nhận|independent|qa|audit|review|verdict|status|"
    r"result|by|on|at|for|in|batch|range|round|run|sha|worker|reviewer|main|w[1-6]|"
    r"c\d+(?:[-_–]\d+)?|q\d+(?:[-_–]\d+)?|[0-9a-f]{7,64}|\d{4}[-/.]\d{2}[-/.]\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?)"
)
_PURE_AUDIT_RE = re.compile(
    r"^(?:"
    r"(?:Prior:\s*)?Migrated from historical milestones:\s*(?:C\d+(?:[_-]C?\d+)?(?:_APPROVED)?(?:\s+audited in batch v[\d.]+(?:\s*\(ref R\d+, unchanged across \d+ passes, zero collisions detected\))?)?|obsolete)"
    r"|\[(?:QA|audit|review|independent[- ]?qa)\](?:[\s:.,;/#@()\-–—]+" + _AUDIT_META_TOKENS + r")*[\s:.,;/#@()\-–—]*"
    r"|(?:(?:independent|W[1-6])\s+)?(?:QA|audit|review)\s+(?:PASS|OK|verified|approved|checked|verdict|log|record|report|đạt)"
    r"(?:[\s:.,;/#@()\-–—]+" + _AUDIT_META_TOKENS + r")*[\s:.,;/#@()\-–—]*"
    r"|(?:biên bản|nhật ký)\s+(?:QA|audit|kiểm(?:\s+độc lập)?)"
    r"(?:[\s:.,;/#@()\-–—]+" + _AUDIT_META_TOKENS + r")*[\s:.,;/#@()\-–—]*"
    r")$",
    re.I,
)
_AUDIT_HEADER_RE = re.compile(
    r"^(?:\[(?:QA|audit|review|independent[- ]?qa)\]|(?:independent\s+)?(?:QA|audit)\s+(?:PASS|verdict|log|record|report)\b|"
    r"(?:biên bản|nhật ký)\s+(?:QA|audit|kiểm(?:\s+độc lập)?)\b|(?:Prior:\s*)?Migrated from historical milestones:)",
    re.I,
)


def _is_pure_audit_fragment(text: str) -> bool:
    s = str(text or "").strip()
    return bool(s) and not has_unresolved_remark(s) and bool(_PURE_AUDIT_RE.fullmatch(s))


def has_audit_log_remark(text: Any) -> bool:
    """Detect audit/QA log stamps so new Master remarks cannot store audit transcripts."""
    raw = str(text or "").strip()
    if not raw:
        return False
    for line in raw.splitlines():
        for part in line.split("|"):
            for sub in part.split(";"):
                s = sub.strip()
                if not s:
                    continue
                if _is_pure_audit_fragment(s) or _AUDIT_HEADER_RE.match(s):
                    return True
    return False


def reading_note(note, *, target=None):
    """Drop complete audit stamps and exact repetitions of the effective translation only."""
    text = str(note or "")
    if not text:
        return ""
    def redundant(part):
        if _is_pure_audit_fragment(part) or re.fullmatch(
                r"(?:Prior:\s*)?Migrated from historical milestones[.…]*", part, re.I):
            return True
        if not target or "historical milestones:" not in part.casefold() or has_unresolved_remark(part):
            return False
        stamp = re.fullmatch(r"(?:Prior:\s*)?Migrated from historical milestones:\s*(.+)", part, re.I)
        if not stamp:
            return False
        return all((value := re.fullmatch(r"C\d[\w-]*:\s*(.+)", entry.strip()))
                   and value[1] == target for entry in re.split(r"\s+->\s+", stamp[1]))
    # Preserve the boundaries of mixed notes, even when projected usage follows a stamp.
    out, sep = [], ""
    for bit in re.split(r"(\s*\|\s*|\s*;\s*|\s*·\s*|\r?\n)", text):
        if bit.strip() in ("|", ";", "·") or "\n" in bit:
            sep = bit
        elif bit.strip() and not redundant(bit.strip()):
            if out:
                out.append(sep)
            out.append(bit)
    return "".join(out).strip()


def compact_term(term, *, linked=False):
    """Project current authority without copying migration/audit logs into the reading view."""
    row = term.copy()
    note = reading_note(row.get("remark"), target=row.get("target"))
    locked = term.get("locked") or term.get("target_lock")=="ceo_lock" or term.get("authority_tier")=="ceo_locked"
    if locked and "CEO_LOCK" not in note:
        note = ("CEO_LOCK " + note).strip()
    usage = reading_note(row.get("usage_note"), target=row.get("target"))
    if usage and usage != note:
        row["usage_note"] = usage
    else:
        row.pop("usage_note",None)
    row["remark"] = note
    if linked or term.get("decision_status","approved") != "approved" or term.get("scope")=="contextual" or any(
            term.get(k) for k in ("uses","condition","context_condition")):
        return row
    if not has_unresolved_remark(note) and not term.get("negative_guards") and len(term.get("senses") or []) <= 1:
        row.pop("source_context_short",None)
    return row


def sparse(term):
    """Remove only representations with the same default. Validate before trimming."""
    row = dict(term)
    if row.get("gender") == "unknown":
        row.pop("gender")
    if row.get("scope") == "global":
        row.pop("scope")
    if row.get("source_variants"):
        row["source_variants"] = [x for x in row["source_variants"] if x != row["source"]]
    return {k: v for k,v in row.items() if v not in (None, "", [])}


def term_issues(doc, editions):
    seen = set()
    for t in doc["terms"]:
        cid = t["canonical_id"]
        if cid in seen or any(not t[k].strip() for k in ("canonical_id","source","target","category")):
            yield f"{cid}: duplicate ID or empty field"
        seen.add(cid)
        if t["decision_status"].startswith("branch_") and not t.get("usage_note","").strip():
            yield f"{cid}: B/C requires usage_note"
        scope = t.get("scope","global")
        uses = t.get("uses",[])
        if scope in ("arc","chapter") and not uses:
            yield f"{cid}: missing scoped uses"
        prior = {}
        for use in sorted(uses, key=lambda r: r.get("from_chapter",1)):
            lo, hi = use.get("from_chapter",1), use.get("through_chapter")
            if (hi is not None and hi < lo or scope == "chapter" and hi != lo or
                    scope in ("arc","chapter") and ("from_chapter" not in use or
                    len(editions)>1 and "edition_id" not in use)):
                yield f"{cid}: invalid {scope} interval or missing edition"
            if "edition_id" in use and use["edition_id"] not in editions:
                yield f"{cid}: unknown edition"
            if use.get("sense_id") and use["sense_id"] not in {s["sense_id"] for s in t.get("senses",[])}:
                yield f"{cid}: unknown sense"
            key = tuple(use.get(k) for k in DIMENSIONS)
            if prior.get(key,0) >= lo:
                yield f"{cid}: overlapping intervals"
            prior[key] = hi or float("inf")


def _schema_errors(workspace, kind, doc):
    from workflow.helpers import _common as cm
    from workflow.tests import validate_schemas as vs
    return vs.validate_json_schema(doc,vs.load_schema(cm.schemas_dir(workspace),kind+".schema.json",doc))


def cast_issues(workspace, doc, master, editions):
    errors = _schema_errors(workspace, "CAST_RELATIONS", doc)
    if errors:
        return errors
    if doc["novel_id"] != master["novel_id"]:
        return ["CAST belongs to another novel"]
    ids = {t["canonical_id"] for t in master["terms"]}
    seen = set()
    for edge in doc["relations"]:
        key = edge["id"]
        if key in seen or not key.strip():
            errors.append(f"{key}: invalid relation ID")
        seen.add(key)
        if edge["through_ch"] is not None and edge["through_ch"] < edge["from_ch"]:
            errors.append(f"{key}: invalid range")
        if edge.get("edition_id") and edge["edition_id"] not in editions:
            errors.append(f"{key}: unknown edition")
        if not any(edge.get(k,"").strip() for k in ("self","call","note")):
            errors.append(f"{key}: missing address rule")
        for side in ("from","to"):
            who = edge[side]
            if not (who.get("ids") or who.get("triggers")) or set(who.get("ids",[])) - ids:
                errors.append(f"{key}: unknown {side} or missing triggers")
    return errors


def validate_master(workspace, nd, doc, *, cast=None):
    from workflow.helpers import _common as cm
    errors = _schema_errors(workspace, "MASTER_GLOSSARY", live_glossary(doc))
    if errors or doc.get("schema_version") != 2:
        return errors
    if doc["novel_id"] != nd.name:
        return ["Master belongs to another novel"]
    editions = {e["edition_id"] for e in cm.load_novel_profile(workspace,nd)["editions"]}
    errors.extend(term_issues(doc, editions))
    if cast is None:
        path = cm.assert_no_junction_escape(nd/"CAST_RELATIONS.json",nd)
        if not path.is_file():
            return ["Missing CAST_RELATIONS.json"]
        cast = cm.read_json_file(path)
    return errors + cast_issues(workspace, cast, doc, editions)


def load_cast(novel_dir):
    """Read once per operation. Reuse this exact snapshot for validation and selection."""
    from workflow.helpers import _common as cm
    path = cm.assert_no_junction_escape(novel_dir/"CAST_RELATIONS.json",novel_dir)
    if not path.is_file():
        return None
    return cm.read_json_file(path)


_NARRATOR_TRIGGERS = frozenset({"narrator", "narration", "người kể chuyện", "người kể", "dẫn chuyện", "旁白", "語り手"})


def relations_for(novel_dir, terms, edition, chapters, text="", prev_tail="", *, cast=None):
    """Select directed rules by scene, edition and inclusive cutover, independent of JSON size."""
    doc = cast if cast is not None else load_cast(novel_dir)
    if doc is None:
        from workflow.helpers import _common as cm
        if cm.read_json_file(novel_dir/"MASTER_GLOSSARY.json").get("schema_version")==2:
            raise ValueError("Missing CAST_RELATIONS.json")
        return []
    if doc.get("novel_id") != novel_dir.name or doc.get("schema_version") != 1:
        raise ValueError("Invalid CAST identity")
    if not doc["relations"]:
        return []
    refs = {t["canonical_id"]:t for t in terms}
    scene = prev_tail[-1600:] + "\n" + text
    def side_present(who):
        words = list(who.get("triggers",[]))
        for cid in who.get("ids",[]):
            t = refs.get(cid)
            if not t:
                raise ValueError("Unknown CAST reference: "+cid)
            for active in project([t], edition, chapters):
                words.extend(forms(active))
                words.append(active["target"])
                words.extend(rule["target"] for rule in active.get("uses",[]))
                nick = active.get("nicknames")
                if isinstance(nick, str) and nick.strip():
                    words.append(nick.strip())
                elif isinstance(nick, list):
                    words.extend(x.strip() for x in nick if isinstance(x, str) and x.strip())
        return any(present(word, scene) for word in words if word)
    def matches_scene(edge):
        speaker = edge["from"]
        sp_triggers = [str(x).strip().casefold() for x in speaker.get("triggers", []) if str(x).strip()]
        narrator = not speaker.get("ids") and (
            edge["id"].casefold().startswith(("narrator_", "narration_"))
            or not sp_triggers
            or all(tok in _NARRATOR_TRIGGERS for tok in sp_triggers)
        )
        return (narrator or side_present(speaker)) and side_present(edge["to"])

    return [edge for edge in doc["relations"] if
            (not edition or not edge.get("edition_id") or edge["edition_id"] == edition) and
            any(edge["from_ch"] <= n and (edge["through_ch"] is None or n <= edge["through_ch"]) for n in chapters)
            and (edge.get("pin") or matches_scene(edge))]

def watch_rows(projected):
    """Legacy reader shape, computed only from active Master decisions."""
    return [{"term_cn":t["source"],"canonical_id":t["canonical_id"],
             "source_variants":t.get("source_variants",[]),"expected_target":t["target"],
             "branch":t["decision_status"][7].upper(),
             "ordinary_senses_note":reading_note(t.get("usage_note"),target=t.get("target")) or reading_note(t.get("remark"),target=t.get("target"))}
            for t in projected if t.get("decision_status","").startswith("branch_")]


def overlap(a,b):
    def ranges(t):
        return t["uses"] if t.get("scope") in ("chapter","arc") else [{}]
    return any((not x.get("edition_id") or not y.get("edition_id") or x["edition_id"]==y["edition_id"])
               and (x.get("through_chapter") or float("inf"))>=y.get("from_chapter",1)
               and (y.get("through_chapter") or float("inf"))>=x.get("from_chapter",1)
               for x in ranges(a) for y in ranges(b))


# Match aliases in the actual source and project the cues for local translation.
def watch_matches_term(watch_item: dict, term: dict) -> bool:
    """A pinned ID must agree with the supplied names. Legacy rows match by name."""
    names = set(forms(watch_item))
    wid = str(watch_item.get("canonical_id") or "").strip()
    tid = str(term.get("canonical_id") or "").strip()
    if wid and tid:
        return wid == tid and (not names or bool(names.intersection(forms(term))))
    return bool(names.intersection(forms(term)))


def forms(term):
    primary = term.get("source") or term.get("term_cn") or term.get("term_source") or ""
    return list(dict.fromkeys(s.strip() for part in [primary, *(term.get("source_variants") or term.get("variants") or [])]
                              if isinstance(part,str) for s in part.split("|") if s.strip()))


def present(token, text):
    if not token or token not in text:
        return False
    # Latin names must not create phantom cast inside longer names. Han script runs are unsegmented.
    left = r"(?<![A-Za-zÀ-ÖØ-öø-ÿĀ-žẠ-ỹ0-9_])" if token[0].isascii() and token[0].isalnum() else ""
    right = r"(?![A-Za-zÀ-ÖØ-öø-ÿĀ-žẠ-ỹ0-9_])" if token[-1].isascii() and token[-1].isalnum() else ""
    return not (left or right) or re.search(left+re.escape(token)+right,text) is not None


def active_projected_terms(
    master_terms: list[dict[str, Any]],
    *,
    source_text: str | None = None,
    include_branch_c: bool = False,
) -> list[dict[str, Any]]:
    """Filter active non-deprecated terms (omitting Branch C short forms by default)."""
    selected: list[dict[str, Any]] = []
    for term in master_terms:
        if not isinstance(term, dict):
            continue
        status = term.get("decision_status", "approved")
        if status == "deprecated":
            continue
        if status == "branch_c_watchlist" and not include_branch_c:
            continue
        if source_text is not None:
            if not any(present(c,source_text) for c in forms(term)):
                continue
        selected.append(term)
    selected.sort(key=lambda t: (-len(str(t.get("source", ""))), str(t.get("canonical_id", "")), str(t.get("source", ""))))
    return selected


def sense_notes(term):
    """Conditions shared by the Direct brief and scene window."""
    senses = term.get("senses") or []
    for sense in senses:
        meaning = sense["meaning"].strip()
        if len(senses) == 1 and meaning == term["target"] and sense.get("usage_type") in {"proper", "proper_noun"}:
            continue
        yield f"{sense.get('sense_id', '')} {sense.get('usage_type', 'Sense')}: {meaning}".strip()
    guards = term.get("negative_guards") or []
    if guards:
        yield "Avoid: " + "; ".join(guards)


VALID_CAST_GENDERS = frozenset({"male", "female", "neutral"})


def always_inject_cast_gender_block(terms, *, source_text=None):
    rows = []
    for term in active_projected_terms(terms, source_text=source_text, include_branch_c=True):
        gender = term.get("gender")
        category = str(term.get("category") or "").strip().lower().removeprefix("entity.").split(".", 1)[0]
        if gender == "not_applicable" or (category not in {"character", "person"} if category else gender not in VALID_CAST_GENDERS):
            continue
        names = [s for s in forms(term) if source_text is None or present(s, source_text)]
        condition = " · only for this character" if term.get("decision_status") == "branch_c_watchlist" else ""
        rows.append(f"- {term['target']} ({' | '.join(names)}): {gender or 'unknown'}{condition}")
    return "# CAST - CHARACTER GENDERS\n" + "\n".join(dict.fromkeys(rows)) + "\n" if rows else ""


def _app_remark(text, source, target):
    """Remove only whole administrative fragments. Projected usage follows ' · '."""
    redundant = {target, f"{source} → {target}", f"{source} -> {target}", f"{source} = {target}"}
    admin = (r"(?:chờ Main tra|pending (?:Main )?review|[\w.-]+_TERM_\d+|"
             r"(?:auto[- ]?)?(?:imported|migrated)(?: from (?:legacy|v\d+(?:\.\d+)*|MASTER_GLOSSARY(?:\.json)?))?|"
             r"(?:nhập|di chuyển) từ (?:bản cũ|v\d+(?:\.\d+)*))[.!]?")
    notes = []
    for fragment in text.split(" · "):
        part = reading_note(fragment, target=target)
        if part and part not in redundant and not re.fullmatch(admin, part, re.I):
            notes.append(part)
    return " · ".join(notes)


def display_note(row):
    return " · ".join(dict.fromkeys(str(row[key]).strip() for key in ("remark","usage_note")
                                    if row.get(key) and str(row[key]).strip()))


def window_term(term):
    """Render only. Leave authority, conflicts and contextual uses intact."""
    row = compact_term(term)
    if row.get("gender") == "not_applicable":
        row.pop("gender")
    if (row.get("decision_status","approved") == "approved" and not row.get("needs_research")
            and row.get("scope","global") == "global" and len(row.get("senses") or []) <= 1
            and not any(row.get(k) for k in ("uses","negative_guards","condition","context_condition"))
            and not has_unresolved_remark(row.get("remark"))):
        note = _app_remark(row.get("remark",""), row["source"], row["target"])
        # A batch label may precede a real variant or OCR correction.
        row["remark"] = re.sub(r"(?i)(^| · )W2 C\d+[-_]C?\d+(?:\s*[:·]\s*|$)", r"\1", note).removesuffix(" · ")
    return row


def contextual_notes(terms):
    """Keep actual distinctions, without repeating the dictionary in the brief."""
    for term in terms:
        details = list(sense_notes(term))
        details = [" ".join(note.split()) for note in details]
        scope = term.get("scope", "global")
        if scope != "global" or term.get("decision_status") == "branch_b_watchlist":
            details.insert(0, f"Check the intended sense ({scope}) before using this translation.")
        if term.get("decision_status") == "branch_c_watchlist":
            details.insert(0, "Only in the stated context. No automatic substitution.")
        usage = reading_note(term.get("usage_note"),target=term.get("target"))
        if usage:
            details.append("Usage: " + usage)
        if not details and not term.get("uses"):
            continue
        remark = _app_remark(term.get("remark") or "", term["source"], term["target"])
        if remark and remark != usage:
            details.append("Reference (may be outdated): " + " ".join(remark.split()))
        if details:
            yield f"- {term['source']} → {term['target']} · " + " · ".join(details)
