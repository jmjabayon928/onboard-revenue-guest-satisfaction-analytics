"""Shared entry point for the local analytics lifecycle."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .database import setup, teardown
from .environments import ROOT, TARGETS, target_for

COMMANDS = ("setup", "generate", "load", "build", "test", "analyze", "verify", "all")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    for name in COMMANDS:
        cmd = commands.add_parser(name)
        cmd.add_argument("--environment", required=True, choices=TARGETS)
        if name == "setup":
            lifecycle = cmd.add_mutually_exclusive_group()
            lifecycle.add_argument("--teardown", action="store_true",
                                   help="Delete only the explicitly selected, verified local target")
            lifecycle.add_argument("--fresh", action="store_true",
                                   help="Refuse to reuse any pre-existing Compose resources")
        if name == "load":
            cmd.add_argument("--dataset", required=True, type=Path)
        if name == "generate":
            cmd.add_argument("--scenario", type=str)
            cmd.add_argument("--output", type=str, help="Relative dataset name under data/generated")
            cmd.add_argument("--foundation-only", action="store_true",
                             help="Generate the eleven foundation entities for diagnostic testing")
    return root


def validate_scenario_file(path: str):
    import yaml
    from generator.validation.scenario import validate_scenario

    with open(path, encoding="utf-8") as stream:
        return validate_scenario(yaml.safe_load(stream))


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        target = target_for(args.environment)
        if args.command == "setup":
            if args.teardown:
                teardown(target)
            else:
                setup(target, require_fresh=args.fresh)
        elif args.command == "load":
            from ingestion.load import load_dataset
            run_id = load_dataset(target, args.dataset)
            print(f"Loaded dataset: {run_id}")
        elif args.command == "build":
            from scripts.pipeline import build_warehouse
            build_id = build_warehouse(target)
            print(f"Accepted warehouse build: {build_id}")
        elif args.command == "verify":
            from scripts.pipeline import verify_warehouse
            build_id = verify_warehouse(target)
            print(f"Verified accepted warehouse build: {build_id}")
        elif args.command == "test":
            tests = ["tests", "-m", "not database"]
            subprocess.run([sys.executable, "-m", "pytest", *tests], cwd=ROOT, check=True,
                           env={**os.environ, "AURELIA_TEST_ENVIRONMENT": target.environment})
        elif args.command == "generate" and args.scenario:
            from generator.context import config_hash
            from generator.generate import generate_dataset
            config = validate_scenario_file(args.scenario)
            if (config["scale"] == "full") != (target.environment == "release-full"):
                raise ValueError("Full scale requires release-full; fixture/small require ci-small")
            base = (ROOT / "data" / "generated" / target.environment).resolve()
            name = args.output or (config["scale"] + "-" + config_hash(config)[:16])
            if args.foundation_only and args.output is None:
                name += "-foundation"
            relative = Path(name)
            if relative.is_absolute() or len(relative.parts) != 1 or relative.name in ("", ".", ".."):
                raise ValueError("Output must be a single relative dataset directory name")
            output = (base / relative).resolve()
            if output.parent != base:
                raise ValueError("Output must remain under the selected generated-data directory")
            manifest = generate_dataset(config, output, foundation_only=args.foundation_only)
            print(f"Generated {len(manifest['files'])} source files in {output}")
        else:
            print(f"{args.command}: not implemented or scenario not specified", file=sys.stderr)
            return 3
        return 0
    except subprocess.CalledProcessError as exc:
        return exc.returncode if exc.returncode > 0 else 1
    except Exception as exc:
        # Avoid printing exception strings that may contain database credentials.
        print(f"Command failed: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
