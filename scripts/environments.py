"""Fixed local database targets and isolated Compose invocations."""

import json
import os
import secrets
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "ci-small": ("aurelia-ci-small", "aurelia_ci_small", 55432, "small"),
    "release-full": ("aurelia-release-full", "aurelia_release_full", 55433, "full"),
}
ROLES = ("admin", "pipeline", "bi")


@dataclass(frozen=True)
class Target:
    environment: str
    project: str
    database: str
    port: int
    scale: str


def target_for(name: str) -> Target:
    if name not in TARGETS:
        raise ValueError("Unsupported environment")
    if os.getenv("GITHUB_ACTIONS") == "true" and name != "ci-small":
        raise ValueError("CI may only use ci-small")
    target = Target(name, *TARGETS[name])
    config = json.loads((ROOT / "config" / "environments" / f"{name}.json").read_text())
    if config != vars(target):
        raise ValueError("Environment configuration does not match the fixed local target")
    return target


def validate_target(target: Target) -> None:
    if target != target_for(target.environment):
        raise ValueError("Unsafe database target")


def credentials(target: Target, create: bool = False) -> dict[str, str]:
    validate_target(target)
    folder = ROOT / ".secrets"
    path = folder / f"{target.environment}.json"
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
        if not path.exists():
            try:
                with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                               "w") as stream:
                    json.dump({role: secrets.token_urlsafe(32) for role in ROLES}, stream)
            except FileExistsError:
                pass
    values = json.loads(path.read_text())
    if (not isinstance(values, dict) or set(values) != set(ROLES)
            or any(not isinstance(v, str) or len(v) < 32 for v in values.values())
            or len(set(values.values())) != len(ROLES)):
        raise ValueError("Invalid local credentials; restore the original secret file")
    return values


def docker_environment() -> dict[str, str]:
    return {k: v for k, v in os.environ.items()
            if not k.startswith(("COMPOSE_", "AURELIA_", "DOCKER_"))}


def docker_output(*args: str) -> str:
    return subprocess.run(
        ["docker", "--context", "default", *args], env=docker_environment(),
        cwd=ROOT, check=True, text=True, capture_output=True,
    ).stdout


def inspect_resources(target: Target) -> bool:
    """Reject conflicting Compose resources before allowing setup or deletion."""
    validate_target(target)
    label = f"label=com.docker.compose.project={target.project}"
    inventory = (
        ("container", ("ps", "-a"), "{{.Names}}", f"{target.project}-postgres-1"),
        ("volume", ("volume", "ls"), "{{.Name}}", f"{target.project}_postgres-data"),
        ("network", ("network", "ls"), "{{.Name}}", f"{target.project}_default"),
    )
    found = False
    for kind, command, fmt, expected in inventory:
        names = docker_output(*command, "--format", fmt).splitlines()
        project_names = docker_output(*command, "--filter", label, "--format", fmt).splitlines()
        if set(project_names) - {expected}:
            raise ValueError("Unexpected Compose project resources")
        if expected not in names:
            continue
        found = True
        resource = json.loads(docker_output(kind, "inspect", expected))[0]
        labels = resource.get("Config", {}).get("Labels") if kind == "container" else resource.get(
            "Labels"
        )
        labels = labels or {}
        if labels.get("com.docker.compose.project") != target.project:
            raise ValueError("Resource is not owned by the selected Compose project")
        if kind in ("container", "volume"):
            if labels.get("org.aurelia.environment") != target.environment:
                raise ValueError("Resource lacks the expected project ownership label")
        if kind == "container":
            if labels.get("com.docker.compose.service") != "postgres":
                raise ValueError("Unexpected Compose service")
            working_dir = labels.get("com.docker.compose.project.working_dir", "")
            if not working_dir or Path(working_dir).resolve() != ROOT.resolve():
                raise ValueError("Compose project belongs to a different checkout")
    return found


def compose(target: Target, passwords: dict[str, str], *args: str) -> None:
    validate_target(target)
    # Avoid inherited Compose settings and .env interpolation. Use a fixed project/file.
    env = docker_environment()
    env.update(AURELIA_DATABASE=target.database, AURELIA_PORT=str(target.port),
               AURELIA_ADMIN_PASSWORD=passwords["admin"], COMPOSE_DISABLE_ENV_FILE="1",
               AURELIA_ENVIRONMENT=target.environment)
    subprocess.run(
        ["docker", "--context", "default", "compose", "--project-name", target.project,
         "--project-directory", str(ROOT), "-f", str(ROOT / "docker-compose.yml"), *args],
        cwd=ROOT, env=env, check=True,
    )
