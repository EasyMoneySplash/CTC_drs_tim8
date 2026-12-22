"""Exercise the PostgreSQL security upgrade on disposable Compose projects."""

import json
import os
import secrets
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY_INIT = ROOT / "infra/postgres/tests/legacy-init.sh"
NAMES = (
    "postgres_admin_password",
    "postgres_app_password",
    "redis_password",
    "flask_secret_key",
)
ENV = {
    key: value
    for key, value in os.environ.items()
    if not key.upper().startswith(("CTC_", "COMPOSE_"))
}


def report(message: str) -> None:
    sys.stdout.write(message + "\n")
    sys.stdout.flush()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run(
    *args: str,
    data: bytes | None = None,
    capture: bool = False,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        list(args),
        cwd=ROOT,
        env=ENV,
        input=data,
        capture_output=capture,
        check=check,
        timeout=300,
    )


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value), encoding="utf-8", newline="\n")


class Project:
    """Every destructive command is scoped to a validated random test project."""

    def __init__(self, folder: Path) -> None:
        self.name = "ctc-upgrade-probe-" + uuid.uuid4().hex[:12]
        self.folder = folder
        self.common = folder / "secrets.json"
        self.legacy = folder / "legacy.json"
        self.invalid = folder / "invalid.json"
        self.base = [
            "docker",
            "compose",
            "-p",
            self.name,
            "--env-file",
            ".env.example",
            "-f",
            "compose.yaml",
            "-f",
            str(self.common),
        ]

    def compose(
        self,
        *args: str,
        overlay: Path | None = None,
        data: bytes | None = None,
        capture: bool = False,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        command = self.base.copy()
        if overlay is not None:
            command.extend(["-f", str(overlay)])
        return run(*command, *args, data=data, capture=capture, check=check)

    def validate(self, overlay: Path | None = None) -> None:
        config = json.loads(
            self.compose("config", "--format", "json", overlay=overlay, capture=True).stdout
        )
        require(config["name"] == self.name, "Unsafe project identity.")
        require(
            set(config["volumes"]) == {"postgres_data", "redis_data"},
            "Unexpected volume set.",
        )
        for name, volume in config["volumes"].items():
            require(
                volume["name"] == f"{self.name}_{name}" and not volume.get("external", False),
                "Unsafe volume configuration.",
            )
        for name in NAMES:
            require(
                Path(config["secrets"][name]["file"]).resolve() == (self.folder / name).resolve(),
                "Unsafe secret source.",
            )
        for name, network in config["networks"].items():
            require(
                network["name"] == f"{self.name}_{name}" and not network.get("external", False),
                "Unsafe network configuration.",
            )
        for service in config["services"].values():
            require("container_name" not in service, "Unexpected fixed container name.")
        require(
            not config["services"]["engine"].get("ports"),
            "Engine must not publish a host port.",
        )

    def container(self, service: str) -> str:
        return self.compose("ps", "-a", "-q", service, capture=True).stdout.decode().strip()

    def state(self, service: str) -> str:
        container = self.container(service)
        require(bool(container), f"Missing {service} container.")
        return (
            run(
                "docker",
                "inspect",
                "--format",
                "{{.State.Status}}|{{.State.ExitCode}}",
                container,
                capture=True,
            )
            .stdout.decode()
            .strip()
        )

    def verify_volume(self) -> None:
        container = self.container("postgres")
        require(bool(container), "Missing PostgreSQL container.")
        mounts = json.loads(
            run("docker", "inspect", "--format", "{{json .Mounts}}", container, capture=True).stdout
        )
        data = [mount for mount in mounts if mount["Destination"] == "/var/lib/postgresql/data"]
        require(
            len(data) == 1
            and data[0]["Type"] == "volume"
            and data[0]["Name"] == f"{self.name}_postgres_data",
            "Unexpected PostgreSQL data volume.",
        )

    def verify(self, phase: str) -> None:
        self.compose(
            "exec",
            "-T",
            "--user",
            "postgres",
            "postgres",
            "bash",
            "-s",
            "--",
            phase,
            data=PROBE.encode("utf-8"),
        )

    def cleanup(self) -> None:
        report(f"Cleaning isolated project: {self.name}")
        self.compose("down", "--volumes", "--remove-orphans")
        for name in ("postgres_data", "redis_data"):
            result = run(
                "docker",
                "volume",
                "inspect",
                f"{self.name}_{name}",
                capture=True,
                check=False,
            )
            require(result.returncode != 0, f"Test volume remains: {name}.")


PROBE = r"""
set -euo pipefail
export LC_ALL=C PGCONNECT_TIMEOUT=5

admin() {
    PGPASSWORD="$(cat /run/secrets/postgres_admin_password)" \
    psql -X -w -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        -v ON_ERROR_STOP=1 -v db_name="$POSTGRES_DB" -Atq "$@"
}
app() {
    PGPASSWORD="$(cat /run/secrets/postgres_app_password)" \
    psql -X -w -h 127.0.0.1 -U "$CTC_POSTGRES_APP_USER" -d "$POSTGRES_DB" \
        -v ON_ERROR_STOP=1 -Atq "$@"
}

check_legacy_privileges() {
    test "$(app -c "
        SELECT has_schema_privilege(current_user, 'public', 'CREATE')
    ")" = "t"
    test "$(app -c "
        SELECT has_database_privilege(current_user, current_database(), 'TEMP')
    ")" = "t"
}

if [ "$1" = "legacy" ]; then
    test "$(app -c "
        SELECT has_schema_privilege(current_user, 'public', 'CREATE')
    ")" = "t"

    # Seed a transactional canary: the first REVOKE of the migration
    # must be rolled back if the following statement fails.
    admin <<'SQL'
GRANT TEMPORARY ON DATABASE :"db_name" TO PUBLIC;
SQL
    check_legacy_privileges
    app -c "CREATE TABLE public.ctc_upgrade_probe (payload text NOT NULL)"
    app -c "INSERT INTO public.ctc_upgrade_probe VALUES ('existing-data-preserved')"
    test "$(admin -c "
        SELECT count(*) FROM pg_hba_file_rules WHERE auth_method = 'trust'
    ")" -gt 0
    echo "Legacy CREATE, data, transaction canary and trust confirmed: PASS"
    exit 0
fi

if [ "$1" = "rollback" ]; then
    check_legacy_privileges
    test "$(app -c "SELECT payload FROM public.ctc_upgrade_probe")" = \
        "existing-data-preserved"
    echo "Failed migration rolled back; original data and privileges preserved: PASS"
    exit 0
fi

test "$(app -c 'SELECT 1')" = "1"
echo "Original application credentials: PASS"
if [ "$1" = "upgraded" ]; then
    test "$(app -c "SELECT payload FROM public.ctc_upgrade_probe")" = \
        "existing-data-preserved"
    echo "Original data preserved: PASS"
fi

test "$(app -c "
    SELECT has_schema_privilege(current_user, 'public', 'USAGE'),
           has_schema_privilege(current_user, 'public', 'CREATE'),
           has_database_privilege(current_user, current_database(), 'CONNECT'),
           has_database_privilege(current_user, current_database(), 'CREATE'),
           has_database_privilege(current_user, current_database(), 'TEMP')
")" = "t|f|t|f|f"
echo "Schema and database restrictions: PASS"

if output="$(app -c "CREATE TABLE public.ctc_forbidden_probe (id integer)" 2>&1)"; then
    echo "Unexpected CREATE permission." >&2
    exit 1
fi
[[ "$output" == *"permission denied for schema public"* ]]
echo "Unauthorized CREATE rejected: PASS"

test "$(app -c "
    SELECT has_database_privilege(current_user, 'postgres', 'CONNECT'),
           has_database_privilege(current_user, 'template1', 'CONNECT')
")" = "f|f"
echo "Maintenance database isolation: PASS"

test "$(app -c 'SHOW statement_timeout')" = "10s"
test "$(app -c 'SHOW lock_timeout')" = "3s"
test "$(app -c 'SHOW idle_in_transaction_session_timeout')" = "30s"
echo "Session limits: PASS"

test "$(admin -c 'SHOW hba_file')" = "/etc/postgresql/ctc-pg_hba.conf"
test "$(admin -c "SELECT count(*) FROM pg_hba_file_rules")" = "2"
test "$(admin -c "
    SELECT count(*) FROM pg_hba_file_rules
    WHERE error IS NOT NULL OR auth_method IS DISTINCT FROM 'scram-sha-256'
")" = "0"
echo "SCRAM-only authentication policy: PASS"

PGPASSWORD="$(cat /run/secrets/postgres_admin_password)" \
psql -X -w -h /var/run/postgresql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -v ON_ERROR_STOP=1 -Atq -c 'SELECT 1' > /dev/null

if output="$(
    env -u PGPASSWORD PGPASSFILE=/dev/null \
    psql -X -w -h /var/run/postgresql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
        -Atqc 'SELECT 1' 2>&1
)"; then
    echo "Unexpected passwordless access." >&2
    exit 1
fi
[[ "$output" == *"no password supplied"* ]]
echo "Local password authentication mandatory: PASS"
"""


def prepare(folder: Path) -> None:
    for name in NAMES:
        path = folder / name
        path.write_text(secrets.token_hex(32), encoding="ascii")
        if os.name != "nt":
            path.chmod(0o444)

    write_json(
        folder / "secrets.json",
        {"secrets": {name: {"file": (folder / name).as_posix()} for name in NAMES}},
    )
    write_json(
        folder / "legacy.json",
        {
            "services": {
                "postgres": {
                    "command": ["postgres"],
                    "environment": {"POSTGRES_INITDB_ARGS": "--auth-host=scram-sha-256"},
                    "volumes": [
                        {
                            "type": "bind",
                            "source": LEGACY_INIT.as_posix(),
                            "target": "/docker-entrypoint-initdb.d/01-create-app-role.sh",
                            "read_only": True,
                        }
                    ],
                }
            }
        },
    )
    write_json(
        folder / "invalid.json",
        {
            "services": {
                "postgres-upgrade": {"environment": {"CTC_POSTGRES_APP_USER": "ctc_missing_probe"}}
            }
        },
    )


def legacy_upgrade(folder: Path) -> None:
    project = Project(folder)
    project.validate()
    project.validate(project.legacy)
    project.validate(project.invalid)
    report(f"Legacy upgrade / failure isolation: {project.name}")
    try:
        project.compose(
            "up",
            "-d",
            "--no-deps",
            "--wait",
            "--wait-timeout",
            "120",
            "postgres",
            overlay=project.legacy,
        )
        old_container = project.container("postgres")
        project.verify_volume()
        project.verify("legacy")

        report("Expected migration failure")
        failed = project.compose(
            "up",
            "-d",
            "--no-build",
            "--wait",
            "--wait-timeout",
            "120",
            "engine",
            overlay=project.invalid,
            check=False,
        )
        require(failed.returncode != 0, "Invalid migration unexpectedly succeeded.")
        migration_state = project.state("postgres-upgrade")
        require(
            migration_state.startswith("exited|") and migration_state != "exited|0",
            "Migration did not exit with an error.",
        )
        engine = project.container("engine")
        if engine:
            require(
                not project.state("engine").startswith("running|"),
                "Engine started despite migration failure.",
            )
        report("Engine startup blocked: PASS")
        project.verify_volume()
        project.verify("rollback")

        report("Automatic valid upgrade")
        project.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "120", "engine")
        require(project.container("postgres") != old_container, "PostgreSQL was not recreated.")
        require(project.state("postgres-upgrade") == "exited|0", "Upgrade did not complete.")
        require(project.state("engine").startswith("running|"), "Engine did not start.")
        project.verify_volume()
        project.verify("upgraded")

        report("Idempotent upgrade")
        project.compose("run", "--rm", "--no-deps", "postgres-upgrade")
        project.verify("upgraded")
        verify_user_model(project)
        report("Legacy-volume regression: PASS")
    finally:
        project.cleanup()


ORM_PROBE = """
import uuid
from datetime import date

from ctc_engine.config import load_settings
from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

database = Database(load_settings())
try:
    with database.session_factory() as session:
        email = f"probe-{uuid.uuid4().hex}@example.invalid"
        account = User(
            first_name="Probe",
            last_name="Account",
            email=email,
            password_hash="synthetic-test-only",
            date_of_birth=date(2000, 1, 1),
            gender="unspecified",
            country="RS",
            street="Probe",
            street_number="1",
        )
        session.add(account)
        session.flush()
        assert account.id is not None
        assert account.role == UserRole.ANGLER.value
        found = session.scalar(select(User).where(User.email == email))
        assert found is account
        account.first_name = "Updated"
        session.flush()
        session.refresh(account)
        assert account.first_name == "Updated"
        try:
            with session.begin_nested():
                session.add(User(
                    first_name="Duplicate",
                    last_name="Probe",
                    email=email,
                    password_hash="synthetic-test-only",
                    date_of_birth=date(2000, 1, 1),
                    gender="unspecified",
                    country="RS",
                    street="Probe",
                    street_number="1",
                ))
                session.flush()
        except IntegrityError:
            pass
        else:
            raise SystemExit("Duplicate email accepted.")
        session.delete(account)
        session.flush()
        assert session.scalar(select(User).where(User.email == email)) is None
        session.rollback()
finally:
    database.dispose()
print("SQLAlchemy User CRUD, default role and duplicate rejection: PASS")
"""


def verify_user_model(project: Project) -> None:
    project.compose("exec", "-T", "engine", "python", "-", data=ORM_PROBE.encode("utf-8"))


def fresh_install(folder: Path) -> None:
    project = Project(folder)
    project.validate()
    report(f"Fresh installation isolation: {project.name}")
    try:
        project.compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "120", "engine")
        require(
            project.state("postgres-upgrade") == "exited|0", "Fresh migration did not complete."
        )
        require(project.state("engine").startswith("running|"), "Fresh Engine did not start.")
        project.verify_volume()
        project.verify("fresh")
        verify_user_model(project)
        report("Fresh installation: PASS")
    finally:
        project.cleanup()


def main() -> None:
    secret_root = ROOT / ".secrets"
    require(
        secret_root.is_dir() and not secret_root.is_symlink() and not secret_root.is_junction(),
        "Missing or unsafe local secrets directory.",
    )
    require(
        "GRANT USAGE, CREATE ON SCHEMA public" in LEGACY_INIT.read_text(encoding="utf-8"),
        "Legacy initializer fixture is invalid.",
    )
    with tempfile.TemporaryDirectory(prefix="upgrade-regression-", dir=secret_root) as directory:
        folder = Path(directory)
        prepare(folder)
        legacy_upgrade(folder)
        fresh_install(folder)
    report("ALL POSTGRESQL UPGRADE REGRESSIONS PASSED")


if __name__ == "__main__":
    main()
