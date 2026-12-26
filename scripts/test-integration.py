#!/usr/bin/env python3
"""Always provision one fresh local Testcontainers PostgreSQL; never accept a DB URL.

Supported arguments: relative Go packages, -run REGEXP, -skip REGEXP, -timeout DURATION,
-v, -race. Go flags controlling execution/configuration cannot bypass the harness.
A successful run must pass an integration-tagged test discovered from the selected
packages. Package-only skip events mean no test files; real test skips fail.
An unfiltered ./... run uses four fresh stacks, at most three at a time, with the
same per-stack resource caps.
--ci-shard NAME selects one fixed CI shard and forbids other targets or flags.
"""
import asyncio
import functools
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CI_SHARDS = ('memory', 'jobs', 'retention-recovery', 'retention', 'api', 'other', 'store')


class IntegrationInterrupted(Exception):
    """Cancellation must not inherit OSError: subprocess retries InterruptedError."""


def arguments(argv):
    packages, flags = [], []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if re.fullmatch(r"\./(?:[A-Za-z0-9_-]+/)*(?:[A-Za-z0-9_-]+|\.\.\.)?", arg):
            packages.append(arg)
        elif arg in ("-v", "-race"):
            flags.append(arg)
        elif arg in ("-run", "-skip", "-timeout"):
            i += 1
            if i == len(argv):
                raise ValueError("test flag needs a value")
            flags.extend((arg, argv[i]))
        elif arg.startswith(("-run=", "-skip=", "-timeout=")):
            key, value = arg.split("=", 1)
            flags.extend((key, value))
        else:
            raise ValueError("unsupported argument; use relative packages, -run, -skip, -timeout, -v or -race")
        i += 1
    for i, flag in enumerate(flags):
        if flag == "-timeout":
            value = flags[i + 1]
            if not re.fullmatch(r"[1-9][0-9]*(s|m)", value):
                raise ValueError("timeout must be positive seconds or minutes (at most 10m)")
            if int(value[:-1]) * (60 if value[-1] == "m" else 1) > 600:
                raise ValueError("timeout exceeds 10m")
    return (packages or ["./internal/store"]), flags


def test_results(output):
    passed, failed, skipped, no_tests = set(), [], [], set()
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        identity = (event.get("Package"), event.get("Test"))
        if event.get("Action") == "pass":
            passed.add(identity)
        if event.get("Action") == "fail":
            failed.append(identity)
        if event.get("Action") == "skip" and event.get("Test"):
            skipped.append(identity)
        if event.get("Action") == "output" and "testing: warning: no tests to run" in event.get("Output", ""):
            no_tests.add(event.get("Package"))
        if event.get("Action") == "output" and ("--- FAIL:" in event.get("Output", "") or ".go:" in event.get("Output", "")):
            print(event["Output"], end="")
    return passed, failed, skipped, no_tests


def results_succeeded(code, passed, failed, skipped, no_tests, integrations):
    matched = integrations & passed
    # A selected parent may PASS even when its requested subtest never ran.
    # Warnings from unrelated unmatched packages are normal with ./... -run.
    empty_integration = no_tests & {package for package, _ in matched}
    return not (code or failed or not matched or skipped or empty_integration)


def go_list_failure_reason(output):
    if re.search(r'^pattern \./\.\.\.: open web/node_modules(?:/.*)?: no such file or directory$', output, re.M):
        return 'web_dependency_missing'
    if 'requires go >=' in output or 'go: toolchain' in output:
        return 'toolchain'
    if 'module lookup disabled' in output or 'missing go.sum entry' in output:
        return 'module'
    if 'error obtaining VCS status' in output:
        return 'vcs'
    if any(marker in output for marker in ('resource temporarily unavailable', 'cannot allocate memory',
                                            'no space left on device', 'too many open files')):
        return 'resource'
    return 'unknown'


def run_command(command, *, childenv, cwd=ROOT, data=None, timeout=90, check=True):
    active = subprocess.Popen(command, cwd=cwd, env=childenv, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        output, _ = active.communicate(data, timeout=timeout)
        code = active.returncode
    finally:
        if active.poll() is None:
            try:
                os.killpg(active.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                active.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(active.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                active.wait()
    if check and code:
        # Commands and output may include private database error details.
        if command[:2] == ['go', 'list']:
            raise RuntimeError(f'integration subprocess failed: go list {code} {go_list_failure_reason(output)}')
        raise RuntimeError("integration subprocess failed")
    return code, output


def interrupted(signum, _frame):
    # Keep a second signal from interrupting child termination and owned cleanup.
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, signal.SIG_IGN)
    raise IntegrationInterrupted("integration interrupted")


def validate_environment(environment):
    # Reject operational targets rather than silently appearing to use them.
    if any(value and ("DATABASE_URL" in key or key.startswith(("CHEESETRAP_TEST_", "CHEESETRAP_E2E_", "PLAYWRIGHT_"))) for key, value in environment.items()):
        raise ValueError("database/test credentials must be unset; this runner always creates its own")
    if environment.get("DOCKER_HOST") or environment.get("DOCKER_CONTEXT"):
        raise ValueError("Docker target overrides must be unset; select a local context first")


def timing(phase, started):
    print("INTEGRATION_TIMING " + json.dumps({"phase": phase, "elapsed_ms": int((time.monotonic() - started) * 1000)}), flush=True)


def web_preparation_path(value):
    relative = Path(value)
    path = ROOT / relative
    if (relative.is_absolute() or '..' in relative.parts or
            not path.is_relative_to(ROOT / '.local/acceptance') or
            path.name != 'web-preparation.status' or path.resolve() != path or
            not path.parent.is_dir()):
        raise ValueError('web preparation status must be a private acceptance artifact')
    return path


def wait_for_web_preparation(path, timeout=1200):
    try:
        path = web_preparation_path(str(Path(path).relative_to(ROOT)))
    except ValueError:
        raise ValueError('web preparation status must be a private acceptance artifact') from None
    deadline = time.monotonic() + timeout
    while True:
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            if time.monotonic() >= deadline:
                raise RuntimeError('web preparation status did not arrive') from None
            time.sleep(0.05)  # Bounded readiness polling, never a fixed test delay.
            continue
        except OSError:
            raise RuntimeError('invalid web preparation status') from None
        try:
            metadata = os.fstat(descriptor)
            if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid() or
                    metadata.st_mode & 0o077 or os.read(descriptor, 6) != b'PASS\n'):
                raise RuntimeError('web preparation did not pass')
            return
        finally:
            os.close(descriptor)


def prepare_e2e_web(env, prepared_web):
    prepare = ROOT / '.local/e2e'
    prepare.mkdir(parents=True, exist_ok=True)
    preparations = [('ui-build', ['npm', 'run', 'build'], 180)]
    if not prepared_web:
        preparations.insert(0, ('npm-ci', ['npm', 'ci'], 180))
        preparations.append(('browser-install', ['node', 'node_modules/@playwright/test/cli.js',
                                               'install', '--only-shell', 'chromium'], 300))
    for name, command, timeout in preparations:
        print('Preparing E2E ' + name, flush=True)
        code, output = run_command(command, childenv=env, cwd=ROOT / 'web', timeout=timeout, check=False)
        log = prepare / (name + '.log')
        log.write_text(output)
        os.chmod(log, 0o600)
        if code:
            raise RuntimeError('E2E preparation failed; see ' + str(log.relative_to(ROOT)))


def full_suite_batches(packages, flags):
    """Balance measured package work without omitting new packages or tests."""
    required = {'./internal/store', './internal/reporting', './internal/jobs', './internal/retention'}
    if not required.issubset(packages):
        raise ValueError('full integration package inventory is incomplete')
    heavy = {'./internal/jobs', './internal/retention'}
    return [
        # The memory regression owns a four-minute context, including its child
        # builds and bounded workers. Let it report that deadline and clean up
        # before Go's package alarm; caller-supplied timeouts still take priority.
        (["./internal/reporting"], ["-timeout", "5m"] + flags + ["-run", "^TestSecurityAggregateMemory$"]),
        # Start the three longer lanes first. The short persistent store
        # fixtures still get their own stack when the first lane finishes.
        ([p for p in packages if p in heavy], flags),
        ([p for p in packages if p not in heavy and p != "./internal/store"],
         flags + ["-skip", "^TestSecurityAggregateMemory$"]),
        (["./internal/store"], flags),
    ]


def ci_shards(packages, flags):
    """Distribute the same tests across runners, including future packages."""
    batches = full_suite_batches(packages, flags)
    if './internal/api' not in packages:
        raise ValueError('CI integration package inventory is incomplete')
    recovery = '^TestRetentionRiverDeferralRecovery$'
    return {'memory': batches[0],
            'jobs': (["./internal/jobs"], flags + ['-skip', recovery]),
            'retention-recovery': (["./internal/jobs"], flags + ['-run', recovery]),
            'retention': (["./internal/retention"], flags),
            'api': (["./internal/api"], flags),
            'other': ([p for p in batches[2][0] if p != './internal/api'], batches[2][1]),
            'store': batches[3]}


def ci_shard_argument(argv):
    if not argv or argv[0] != '--ci-shard':
        return None
    if len(argv) != 2 or argv[1] not in CI_SHARDS:
        raise ValueError('CI shard must be one fixed name with no target or flag overrides')
    return argv[1]


def run_batches(batches, env):
    """Overlap at most three fresh stacks; join every result and owned cleanup."""
    if not batches:
        raise ValueError('no integration batches selected')

    async def execute():
        slots = asyncio.Semaphore(3)

        async def batch(index, selection):
            async with slots:
                packages, flags = selection
                print(f"Full integration batch {index}/{len(batches)} (fresh bounded PostgreSQL)", flush=True)
                # A private file avoids pipe backpressure and output interleaving.
                with tempfile.TemporaryFile(mode='w+') as output:
                    child = subprocess.Popen(
                        [sys.executable, '-B', str(ROOT / 'scripts/test-integration.py'), '--batch', *packages, *flags],
                        cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=output,
                        stderr=subprocess.STDOUT, start_new_session=True)
                    try:
                        code = await asyncio.to_thread(child.wait)
                    finally:
                        if child.poll() is None:
                            # The child's TERM handler stops its Go command and
                            # releases its own DB lease. Match acceptance's
                            # existing 90-second owned-cleanup budget.
                            try: os.killpg(child.pid, signal.SIGTERM)
                            except ProcessLookupError: pass
                            try: await asyncio.to_thread(child.wait, timeout=90)
                            except subprocess.TimeoutExpired:
                                try: os.killpg(child.pid, signal.SIGKILL)
                                except ProcessLookupError: pass
                                await asyncio.to_thread(child.wait)
                    output.seek(0)
                    return code, output.read()

        # Nonzero exits are data, not exceptions: every selected batch still runs.
        return await asyncio.gather(*(batch(i, selection) for i, selection in enumerate(batches, 1)))

    results = asyncio.run(execute())
    # Preserve the original batch order for evidence and phase timings.
    for _, output in results: print(output, end='', flush=True)
    return int(any(code != 0 for code, _ in results))


class OwnedPostgres:
    """A Go Testcontainers process holds the DB until its stdin lease closes."""
    def __init__(self, env, endpoint, project, password):
        self.env, self.endpoint = env, endpoint
        self.project, self.password = project, password
        self.directory = None
        self.process = None

    def start(self):
        self.directory = tempfile.TemporaryDirectory(prefix="cheesetrap-testcontainers-")
        root = Path(self.directory.name)
        binary, ready = root / "postgres", root / "ready.json"
        run_command(["go", "build", "-o", str(binary), "./scripts/testpostgres"], childenv=self.env, timeout=180)
        # Ignore user Testcontainers properties and environment target overrides.
        home = root / "home"
        home.mkdir(mode=0o700)
        # Testcontainers otherwise derives the session from our Python PID.
        # Each batch owns a fresh Ryuk, even while the previous one is retiring.
        childenv = dict(self.env, HOME=str(home), DOCKER_HOST=self.endpoint,
                        TESTCONTAINERS_SESSION_ID=self.project,
                        CHEESETRAP_TEST_BOOTSTRAP_PASSWORD=self.password)
        self.process = subprocess.Popen([str(binary), self.project, str(ready), str(ROOT / "deploy/images.lock.json")],
                                        env=childenv, cwd=ROOT, stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        start_new_session=True)
        deadline = time.monotonic() + 180
        while not ready.exists():
            if self.process.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Testcontainers PostgreSQL startup failed")
            time.sleep(0.05)
        metadata = json.loads(ready.read_text())
        container, port = metadata["container"], metadata["port"]
        if not re.fullmatch(r"[a-f0-9]{64}", container) or not re.fullmatch(r"[0-9]{1,5}", port) or not 0 < int(port) < 65536:
            raise RuntimeError("invalid owned PostgreSQL readiness record")
        return container, port

    def close(self):
        try:
            if self.process is not None:
                self.process.stdin.close()
                try:
                    code = self.process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait()
                    raise RuntimeError("owned integration project cleanup failed")
                if code:
                    raise RuntimeError("owned integration project cleanup failed")
        finally:
            if self.directory is not None:
                self.directory.cleanup()


def verify_external_bootstrap(run,docker,container,bootstrap_env,test_env,env):
    import install_lib
    with tempfile.TemporaryDirectory(prefix="cheesetrap-external-bootstrap-") as directory:
        config=install_lib.load(ROOT/"deploy/config.example.yaml")
        config['database']={'host':'db.example.invalid','port':5432,'quota_gib':100,'allowed_cidr':'10.20.0.0/16','ca_file':'/tmp/database-ca.pem'}
        root=Path(directory)/"install"
        install_lib.prepare(config,root)
        command=docker+["exec","-i","--env","PGPASSWORD",container,"psql","-X","-q","-v","ON_ERROR_STOP=1","-h","127.0.0.1","-U","postgres"]
        run(command+["-d","cheesetrap_test"],childenv=bootstrap_env,data="CREATE ROLE external_admin NOLOGIN NOSUPERUSER NOCREATEDB CREATEROLE; CREATE DATABASE cheesetrap OWNER external_admin;")
        run(command+["-d","cheesetrap"],childenv=bootstrap_env,data="SET SESSION AUTHORIZATION external_admin;\n"+(root/"bootstrap/10-roles.sql").read_text())
        from urllib.parse import urlsplit
        rendered=urlsplit((root/"secrets/migration-url").read_text().strip())
        local=urlsplit(test_env['CHEESETRAP_TEST_MIGRATION_URL'])
        migration_url=f"postgresql://{rendered.username}:{rendered.password}@{local.hostname}:{local.port}/cheesetrap?sslmode=disable&connect_timeout=5"
        run(["go","run","./cmd/cheesetrap","migrate"],childenv=dict(env,CHEESETRAP_DATABASE_URL=migration_url),timeout=180)
        run(command+["-d","cheesetrap_test"],childenv=bootstrap_env,data="DROP DATABASE cheesetrap; DROP ROLE cheesetrap_migration,cheesetrap_api,cheesetrap_collector,cheesetrap_worker,external_admin;")
    print("PASS external bootstrap as non-superuser CREATEROLE database owner and CLI migration",flush=True)


def main(e2e=False, selection=None):
    os.umask(0o077)
    prepared_web = e2e and sys.argv[1:] == ['--prepared-web']
    web_status = None
    if e2e and sys.argv[1:] and not prepared_web:
        if len(sys.argv[1:]) == 2 and sys.argv[1] == '--prepared-web-status':
            web_status = web_preparation_path(sys.argv[2])
        else:
            raise ValueError('E2E runner accepts no targets; only --prepared-web or --prepared-web-status PATH')
    shard = ci_shard_argument(sys.argv[1:]) if not e2e else None
    packages, flags = (["./..."], []) if shard else selection or arguments(["./tests/acceptance", "./internal/api", "-run", "^(TestReviewFlow|TestHTTPSProxyAuth)$", "-timeout", "5m"] if e2e else sys.argv[1:])
    validate_environment(os.environ)
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "USER", "LANG") if key in os.environ}
    env.update({"GOENV": "off", "GOWORK": "off", "GOFLAGS": "", "GOTOOLCHAIN": "local"})
    # Cancellation unwinds each active command and, once created, the owned DB.
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, interrupted)
    if not e2e and packages == ["./..."] and not any(f in flags for f in ("-run", "-skip")):
        _, listed = run_command(["go", "list", "-f", "{{.Dir}}", "./..."], childenv=env)
        all_packages = ["./" + str(Path(p).relative_to(ROOT)) for p in listed.splitlines()]
        batches = [ci_shards(all_packages, flags)[shard]] if shard else full_suite_batches(all_packages, flags)
        if run_batches(batches, env):
            return 1
        print("PASS: integration shard " + shard if shard else "PASS: full integration suite across 4 isolated batches", flush=True)
        return 0
    if e2e and web_status is None:
        # Standalone/prepared callers retain the original preparation order.
        prepare_e2e_web(env, prepared_web)
    secret_values = []
    run = functools.partial(run_command, childenv=env)

    discovery_flags = ["-race"] if "-race" in flags else []
    _, discovered = run(["go", "run", "./scripts/list-integration-tests.go"] + discovery_flags + packages)
    integrations = {(test["Package"], test["Test"]) for test in json.loads(discovered)}
    if selection is not None:
        # Full batches have only anchored top-level filters. Focused runs and
        # E2E retain Go's own selector semantics, including subtest paths.
        for option in ('-run', '-skip'):
            if option in flags:
                pattern = re.compile(flags[flags.index(option) + 1])
                integrations = {(pkg, name) for pkg, name in integrations
                                if bool(pattern.search(name)) == (option == '-run')}
        if '-run' not in flags:
            names = sorted({name for _, name in integrations})
            flags = [*flags, '-run', '^(' + '|'.join(names) + ')$']
    if not integrations:
        raise RuntimeError("selected packages contain no integration-tagged tests")
    _, context = run(["docker", "context", "show"])
    context = context.strip()
    _, description = run(["docker", "context", "inspect", context])
    endpoint = json.loads(description)[0]["Endpoints"]["docker"]["Host"]
    if not endpoint.startswith("unix://"):
        raise ValueError("integration tests require a local Unix-socket Docker context")
    project = "cheesetrap-test-" + secrets.token_hex(8)
    docker = ["docker", "--context", context]
    bootstrap = secrets.token_hex(32)
    secret_values.append(bootstrap)
    owner = OwnedPostgres(env, endpoint, project, bootstrap)
    result = 1
    primary_failure = False
    print("Starting isolated PostgreSQL integration project " + project + " (Testcontainers)", flush=True)
    try:
        started = time.monotonic()
        container, port = owner.start()
        timing("postgres", started)
        started = time.monotonic()
        bootstrap_env = dict(env, PGPASSWORD=bootstrap)
        test_env = dict(env, CHEESETRAP_TEST_CONTAINER=container)
        options = ["--env", "PGPASSWORD"]
        for role in ("migration", "api", "collector", "worker"):
            password = secrets.token_hex(32)
            secret_values.append(password)
            variable = "CHEESETRAP_TEST_" + role.upper() + "_PASSWORD"
            bootstrap_env[variable] = password
            options.extend(("--env", variable))
            test_env["CHEESETRAP_TEST_" + role.upper() + "_URL"] = (
                f"postgresql://cheesetrap_{role}:{password}@127.0.0.1:{port}/cheesetrap_test?sslmode=disable&connect_timeout=5")
            test_env["CHEESETRAP_TEST_EMPTY_" + role.upper() + "_URL"] = test_env["CHEESETRAP_TEST_" + role.upper() + "_URL"].replace("/cheesetrap_test?", "/cheesetrap_migration_test?")
            test_env["CHEESETRAP_TEST_INSTALL_" + role.upper() + "_URL"] = test_env["CHEESETRAP_TEST_" + role.upper() + "_URL"].replace("/cheesetrap_test?", "/cheesetrap_install_test?")
            test_env["CHEESETRAP_TEST_ENRICHMENT_" + role.upper() + "_URL"] = test_env["CHEESETRAP_TEST_" + role.upper() + "_URL"].replace("/cheesetrap_test?", "/cheesetrap_enrichment_test?")
            test_env["CHEESETRAP_TEST_DETECTION_" + role.upper() + "_URL"] = test_env["CHEESETRAP_TEST_" + role.upper() + "_URL"].replace("/cheesetrap_test?", "/cheesetrap_detection_test?")
        for domain in ("PROOF", "MEMORY", "POLICY", "POLICY_API", "EVENTRESULT", "RESTORE", "CAPACITY", "RETENTION", "REPORTING", "JOBS", "REVISION", "DRAFT_RUNTIME", "REVIEW", "RULECONFIG", "REVIEW_UPGRADE", "REVIEW_FLOW", "AUTOMATIC_API", "SMTP_UPGRADE", "RETRY_UPGRADE", "APPROVAL", "DELIVERY_UPGRADE", "CHUNKS"):
            for role in ("MIGRATION", "API", "COLLECTOR", "WORKER"):
                test_env[f"CHEESETRAP_TEST_{domain}_{role}_URL"] = test_env[f"CHEESETRAP_TEST_{role}_URL"].replace("/cheesetrap_test?", f"/cheesetrap_{domain.lower()}_test?")
        if any(package == "cheesetrap/internal/observability" for package, _ in integrations):
            verify_external_bootstrap(run,docker,container,bootstrap_env,test_env,env)
        run(docker + ["exec", "-i"] + options + [container, "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1", "-U", "postgres", "-d", "cheesetrap_test"],
            childenv=bootstrap_env, data=(ROOT / "deploy/test-bootstrap.sql").read_text())
        _, version = run(docker + ["exec", "--env", "PGPASSWORD", container, "psql", "-X", "-At", "-h", "127.0.0.1", "-U", "postgres", "-d", "cheesetrap_test", "-c", "SHOW server_version"], childenv=bootstrap_env)
        print("PostgreSQL " + version.strip(), flush=True)
        timing("bootstrap", started)
        started = time.monotonic()
        # Keep the executable private to this stack and credentials out of the build.
        with tempfile.TemporaryDirectory(prefix="cheesetrap-migrate-") as directory:
            binary = str(Path(directory) / "cheesetrap")
            run(["go", "build", "-o", binary, "./cmd/cheesetrap"], timeout=180)
            for prefix in ("", "INSTALL_", "DETECTION_", "ENRICHMENT_", "PROOF_", "MEMORY_",
                           "POLICY_", "POLICY_API_", "EVENTRESULT_", "RESTORE_", "CAPACITY_",
                           "RETENTION_", "REPORTING_", "JOBS_", "REVISION_", "DRAFT_RUNTIME_",
                           "REVIEW_", "RULECONFIG_", "REVIEW_FLOW_", "AUTOMATIC_API_", "APPROVAL_"):
                url = test_env[f"CHEESETRAP_TEST_{prefix}MIGRATION_URL"]
                run([binary, "migrate"], childenv=dict(env, CHEESETRAP_DATABASE_URL=url), timeout=180)
        timing("migrations", started)
        print("Prepared migrated test/acceptance/detection/enrichment/reporting/jobs/revision/draft-runtime databases and separate empty migration-test database", flush=True)
        if e2e:
            if web_status is not None:
                wait_for_web_preparation(web_status)
                prepare_e2e_web(env, True)
            test_env["CHEESETRAP_E2E_RUN"] = "1"
        # One bounded PostgreSQL serves every domain. Do not multiply its
        # working sets by the host's CPU count through parallel Go packages.
        started = time.monotonic()
        code, output = run(["go", "test", "-p=1", "-tags=" + ("integration,release" if e2e else "integration"), "-count=1", "-json", "-timeout=3m"] + flags + packages,
                           childenv=test_env, check=False, timeout=660)
        timing("tests", started)
        for secret in secret_values:
            output = output.replace(secret, "[REDACTED]")
        logs = ROOT / (".local/restore" if "TestRestoreDrafts" in " ".join(flags) else ".local/e2e" if e2e or "TestReviewFlow" in " ".join(flags) else ".local/integration")
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / (project + ".jsonl")
        log.write_text(output)
        os.chmod(log, 0o600)
        passed, failed, skipped, no_tests = test_results(output)
        if not results_succeeded(code, passed, failed, skipped, no_tests, integrations):
            raise RuntimeError("integration failed, skipped, or no discovered integration test executed; see " + str(log.relative_to(ROOT)))
        if selection is not None and not integrations.issubset(passed):
            raise RuntimeError("incomplete integration batch; see " + str(log.relative_to(ROOT)))
        print(f"PASS: {sum(test is not None for _, test in passed)} tests; evidence {log.relative_to(ROOT)}", flush=True)
        result = 0
    except BaseException:
        primary_failure = True
        raise
    finally:
        # Release only the owned Testcontainers lease, including on cancellation.
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, signal.SIG_IGN)
        started = time.monotonic()
        try:
            owner.close()
        except Exception:
            if not primary_failure:
                raise RuntimeError("owned integration project cleanup failed") from None
            # Keep the original exception and its evidence path. Only a fixed
            # cleanup category is public; never echo a secondary runtime error.
            print("owned integration project cleanup failed", file=sys.stderr, flush=True)
        else:
            print("Cleaned isolated project " + project, flush=True)
        finally:
            timing("cleanup", started)
    return result


if __name__ == "__main__":
    try:
        batch = arguments(sys.argv[2:]) if sys.argv[1:2] == ['--batch'] else None
        sys.exit(main(selection=batch))
    except (ValueError, RuntimeError, IntegrationInterrupted, subprocess.TimeoutExpired, OSError, KeyError) as exc:
        # Exception text is fixed by this runner, never include subprocess output.
        message = str(exc) if isinstance(exc, (ValueError, RuntimeError, IntegrationInterrupted)) else "integration runner infrastructure failure"
        print(message, file=sys.stderr)
        sys.exit(1)
