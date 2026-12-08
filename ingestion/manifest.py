"""Verify a complete source batch before any raw-layer replacement."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory

from jsonschema import Draft202012Validator, FormatChecker

FORMAT_CHECKER = FormatChecker()

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "ingestion" / "schemas"
INTEGER = re.compile(r"-?[0-9]+")
VERSION = "1.0"


class DatasetError(ValueError):
    """A structural batch rejection with sanitized, machine-readable evidence."""

    def __init__(self, reason, *, entity=None, path=None, row=None, field=None, **details):
        super().__init__(reason)
        self.evidence = {
            "reason": reason, "entity": entity, "path": path, "row": row,
            "field": field, **details,
        }


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DatasetError("duplicate JSON object key", field=key)
        result[key] = value
    return result


def read_json(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=lambda _: reject_constant())
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DatasetError("invalid UTF-8 JSON") from exc


def reject_constant():
    raise DatasetError("nonfinite JSON constant")


@lru_cache(maxsize=None)
def schema_for(entity):
    return json.loads((SCHEMAS / f"{entity}.json").read_text(encoding="utf-8"))


def entity_names():
    return tuple(schema_for("manifest")["properties"]["files"]["items"]["properties"]
                 ["entity"]["enum"])


def nullable_fields(schema):
    return [key for key, spec in schema["properties"].items()
            if isinstance(spec["type"], list) and "null" in spec["type"]]


def safe_source(root, name):
    """Allow relative POSIX paths only; reject traversal, aliases and symlinks."""
    if not isinstance(name, str) or not name or "\\" in name or ":" in name:
        raise DatasetError("unsafe source path", path=name)
    path = PurePosixPath(name)
    if (path.is_absolute() or PureWindowsPath(name).is_absolute()
            or any(part in ("", ".", "..") or part.endswith((".", " "))
                   or PureWindowsPath(part).is_reserved() for part in name.split("/"))):
        raise DatasetError("unsafe source path", path=name)
    candidate = root
    for part in path.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise DatasetError("source symlink is not allowed", path=name)
    try:
        if not candidate.is_file() or not candidate.resolve().is_relative_to(root.resolve()):
            raise DatasetError("source file missing or outside dataset", path=name)
    except OSError as exc:
        raise DatasetError("cannot resolve source file", path=name) from exc
    return candidate


def validate_manifest(raw):
    manifest = read_json(raw)
    validator = Draft202012Validator(schema_for("manifest"), format_checker=FORMAT_CHECKER)
    error = next(validator.iter_errors(manifest), None)
    if error is not None:
        raise DatasetError("manifest schema or version incompatible", path="manifest.json",
                           field=error.json_path)
    files = manifest["files"]
    names = [entry["entity"] for entry in files]
    paths = [entry["path"].casefold() for entry in files]
    if len(set(names)) != len(names) or set(names) != set(entity_names()):
        raise DatasetError("manifest entity inventory is not exactly the 22 required entities")
    if len(set(paths)) != len(paths):
        raise DatasetError("manifest contains duplicate source paths")
    if any(entry["format"] != "csv" for entry in files):
        raise DatasetError("only the CSV source representation is supported")
    return manifest


@lru_cache(maxsize=16384)
def valid_date(value, timestamp):
    try:
        if timestamp:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return ("T" in value and parsed.tzinfo is not None
                    and FORMAT_CHECKER.conforms(value, "date-time"))
        return date.fromisoformat(value).isoformat() == value
    except (ValueError, OverflowError):
        return False


def compile_fields(schema):
    return [
        (name, spec["type"], re.compile(spec["pattern"]) if "pattern" in spec else None,
         spec.get("format"), spec.get("const"))
        for name, spec in schema["properties"].items()
    ]


def validate_cell(value, kind, pattern, fmt, constant):
    if value == "":
        return isinstance(kind, list) and "null" in kind
    if "\x00" in value or (constant is not None and value != constant):
        return False
    if kind == "integer":
        return bool(INTEGER.fullmatch(value)) and len(value.lstrip("-")) <= 10 and (
            -2147483648 <= int(value) <= 2147483647
        )
    if kind == "boolean":
        return value in ("true", "false")
    if fmt in ("date", "date-time") and not valid_date(value, fmt == "date-time"):
        return False
    if pattern:
        if len(value) > 64 or not pattern.fullmatch(value):
            return False
        # Staging uses numeric(18,2) for USD, numeric(38,18) for other decimals.
        # Cents batches may hold up to 18 integer digits before normalization.
        integer, _, fraction = value.lstrip("-").partition(".")
        if len(integer.lstrip("0")) > 18 or len(fraction) > 18:
            return False
    return True


def snapshot_file(source, destination):
    digest = hashlib.sha256()
    with source.open("rb") as input_file, destination.open("wb") as output_file:
        for block in iter(lambda: input_file.read(1024 * 1024), b""):
            digest.update(block)
            output_file.write(block)
    return digest.hexdigest()


def validate_csv(path, entry, *, copy_path=None):
    entity = entry["entity"]
    schema = schema_for(entity)
    columns = schema["required"]
    specs = {item[0]: item[1:] for item in compile_fields(schema)}
    checks = [specs[key] for key in columns]
    batch_index = columns.index("batch_id")
    ordinal_index = columns.index("source_row_number")
    money_unit_index = columns.index("money_unit") if entity == "transactions" else None
    money_indexes = [
        i for i, key in enumerate(columns)
        if "{1,2}" in schema["properties"][key].get("pattern", "")
    ]
    last = defaultdict(int)
    count = 0
    try:
        output = (copy_path.open("w", encoding="utf-8", newline="") if copy_path is not None
                  else nullcontext(None))
        with path.open(encoding="utf-8", newline="") as handle, output as destination:
            reader = csv.reader(handle, strict=True)
            writer = csv.writer(destination, lineterminator="\r\n") if destination else None
            if next(reader, None) != columns:
                raise DatasetError("source header differs from the exact schema",
                                   entity=entity, path=entry["path"], row=1)
            if writer:
                writer.writerow(columns)
            for count, values in enumerate(reader, 1):
                if len(values) != len(columns):
                    raise DatasetError("source row has incorrect field count", entity=entity,
                                       path=entry["path"], row=count)
                for key, value, spec in zip(columns, values, checks):
                    if not validate_cell(value, *spec):
                        raise DatasetError("source field has incompatible type or format",
                                           entity=entity, path=entry["path"], row=count, field=key)
                # Ensure values can be represented without overflowing staging USD precision.
                # Business-invalid unit markers are handled by Q6, not silently coerced.
                cents = money_unit_index is not None and values[money_unit_index] == "cents"
                for index in money_indexes:
                    value = values[index]
                    if value and not cents and len(value.lstrip("-").split(".")[0].lstrip("0")) > 16:
                        raise DatasetError("USD value exceeds staging precision", entity=entity,
                                           path=entry["path"], row=count, field=columns[index])
                batch = values[batch_index]
                ordinal = int(values[ordinal_index])
                if ordinal <= last[batch]:
                    raise DatasetError("raw batch/ordinal is duplicate or unordered",
                                       entity=entity, path=entry["path"], row=count,
                                       field="source_row_number")
                last[batch] = ordinal
                if writer:
                    writer.writerow(values)
    except (UnicodeError, csv.Error) as exc:
        raise DatasetError("invalid UTF-8 or CSV encoding", entity=entity,
                           path=entry["path"], row=count) from exc
    if count != entry["row_count"]:
        raise DatasetError("source row count mismatch", entity=entity, path=entry["path"],
                           expected=entry["row_count"], observed=count)
    return count


@dataclass(frozen=True)
class VerifiedDataset:
    directory: Path
    manifest: dict
    manifest_sha256: str
    snapshots: dict


@contextmanager
def verified_dataset(directory, *, target_scale=None):
    """Hash original bytes; yield equivalent, canonical COPY-ready CSV snapshots."""
    directory = Path(directory).resolve()
    manifest_bytes = safe_source(directory, "manifest.json").read_bytes()
    digest = hashlib.sha256(manifest_bytes).hexdigest()
    try:
        manifest = validate_manifest(manifest_bytes)
        if target_scale is not None and (
            (manifest["scale"] == "full") != (target_scale == "full")
        ):
            raise DatasetError("dataset scale does not match selected environment")
        config_file = directory / "normalized_config.json"
        if config_file.exists() or config_file.is_symlink():
            config = read_json(safe_source(directory, "normalized_config.json").read_bytes())
            canonical = json.dumps(config, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=False, allow_nan=False).encode("utf-8")
            if hashlib.sha256(canonical).hexdigest() != manifest["config_sha256"]:
                raise DatasetError("normalized configuration hash mismatch",
                                   path="normalized_config.json")
            if not isinstance(config, dict) or any(
                config.get(key) != manifest[key]
                for key in ("seed", "scale", "scenario", "variant", "cutoff")
            ):
                raise DatasetError("configuration and manifest identities differ",
                                   path="normalized_config.json")
        with TemporaryDirectory(prefix="aurelia-load-") as temp:
            snapshots = {}
            for entry in manifest["files"]:
                source = safe_source(directory, entry["path"])
                snapshot = Path(temp) / (entry["entity"] + ".csv")
                observed = snapshot_file(source, snapshot)
                if observed != entry["sha256"]:
                    raise DatasetError("source file hash mismatch", entity=entry["entity"],
                                       path=entry["path"], expected=entry["sha256"],
                                       observed=observed)
                copy_path = Path(temp) / (entry["entity"] + ".copy.csv")
                try:
                    validate_csv(snapshot, entry, copy_path=copy_path)
                except DatasetError as exc:
                    exc.evidence.setdefault("observed_sha256", observed)
                    raise
                snapshot.unlink()
                snapshots[entry["entity"]] = copy_path
            yield VerifiedDataset(directory, manifest, digest, snapshots)
    except DatasetError as exc:
        exc.evidence.setdefault("manifest_sha256", digest)
        exc.evidence.setdefault("manifest_text", manifest_bytes.decode("utf-8", errors="replace"))
        raise
