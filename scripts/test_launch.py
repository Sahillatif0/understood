"""Exercise the launcher without installing, binding ports or starting processes."""

import io
import os
import signal
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, call, patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import launch

LOCAL_URL = "postgresql+psycopg://understood:understood_local@127.0.0.1:5432/understood"


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        self.enterContext(redirect_stdout(self.out))
        self.enterContext(redirect_stderr(self.out))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.which = self.enterContext(patch("launch.shutil.which", side_effect=lambda x: x))
        self.run = self.enterContext(patch("launch.subprocess.run"))
        self.run.return_value = subprocess.CompletedProcess([], 0, "v22.1.0")
        self.popen = self.enterContext(patch("launch.subprocess.Popen"))
        self.popen.return_value.poll.return_value = 0
        self.popen.return_value.returncode = 0
        self.socket = self.enterContext(patch("launch.socket.socket"))
        self.files = self.enterContext(patch.object(Path, "is_file", return_value=True))
        self.http = self.enterContext(patch("launch.HTTPConnection"))
        self.sleep = self.enterContext(patch("launch.time.sleep", side_effect=KeyboardInterrupt))
        self.killpg = self.enterContext(patch("launch.os.killpg", create=True))

    def test_fresh_release_orders_setup_before_services(self):
        self.run.side_effect = [
            self.run.return_value,
            subprocess.CompletedProcess([], 0, LOCAL_URL),
        ]
        with patch("launch.supervise") as supervise:
            launch.main([])
        npm = "npm.cmd" if launch.WINDOWS else "npm"
        self.assertEqual(
            [(c.kwargs["cwd"], c.args[0]) for c in self.popen.call_args_list],
            [
                (launch.API, ["uv", "sync", "--locked"]),
                (launch.ROOT, ["docker", "compose", "up", "-d", "--wait", "db"]),
                (launch.WEB, [npm, "ci"]),
                (launch.WEB, [npm, "run", "build"]),
                (launch.API, [launch.PYTHON, "-m", "alembic", "upgrade", "head"]),
            ],
        )
        supervise.assert_called_once_with("node", LOCAL_URL)

    def test_non_compose_shell_url_fails_before_setup(self):
        for target in (
            "other.example:5432/understood",
            "127.0.0.1:55438/understood",
            "127.0.0.1:5432/other",
            "127.0.0.1:5432/understood?host=other.example",
            "other.example@127.0.0.1:5432/understood",
        ):
            with self.subTest(target=target):
                os.environ["UNDERSTOOD_DATABASE_URL"] = (
                    f"postgresql+psycopg://understood:secret@{target}"
                )
                self.assertEqual(launch.main([]), 1)
                self.assertIn("--external-db", self.out.getvalue())
                self.assertNotIn("secret", self.out.getvalue())
                self.popen.assert_not_called()

    def test_restart_rejects_external_dotenv_url_and_settings_errors(self):
        for code in (0, 1):
            self.run.side_effect = [
                self.run.return_value,
                subprocess.CompletedProcess([], code, LOCAL_URL.replace("127.0.0.1", "remote")),
            ]
            self.assertEqual(launch.main(["--skip-build"]), 1)
            self.assertNotIn("understood_local", self.out.getvalue())
            self.popen.assert_not_called()

    def test_local_dotenv_password_is_pinned_for_migrations_api_and_worker(self):
        custom = LOCAL_URL.replace("understood_local", "test%40password")
        self.run.side_effect = [self.run.return_value, subprocess.CompletedProcess([], 0, custom)]
        os.environ["PGHOSTADDR"] = "192.0.2.1"
        os.environ["PGSERVICE"] = "other"
        with patch("launch.stop"):
            launch.main(["--skip-build"])
        api_envs = [
            c.kwargs["env"] for c in self.popen.call_args_list if c.kwargs["cwd"] == launch.API
        ]
        self.assertEqual(len(api_envs), 3)
        for env in api_envs:
            self.assertEqual(env["UNDERSTOOD_DATABASE_URL"], custom)
            self.assertNotIn("PGHOSTADDR", env)
            self.assertNotIn("PGSERVICE", env)
        self.assertNotIn(custom, self.out.getvalue())

    def test_external_repeat_start_only_needs_node_and_still_migrates(self):
        os.environ["UNDERSTOOD_DATABASE_URL"] = "test-database"
        with patch("launch.supervise"):
            launch.main(["--external-db", "--skip-build"])
        self.which.assert_called_once_with("node")
        self.assertEqual(self.popen.call_count, 1)
        self.assertEqual(self.popen.call_args.args[0][-3:], ["alembic", "upgrade", "head"])
        self.assertEqual(
            self.popen.call_args.kwargs["env"]["UNDERSTOOD_DATABASE_URL"], "test-database"
        )
        self.assertNotIn("test-database", self.out.getvalue())

    def test_external_requires_explicit_database(self):
        self.assertEqual(launch.main(["--external-db"]), 1)
        self.assertIn("UNDERSTOOD_DATABASE_URL", self.out.getvalue())
        self.popen.assert_not_called()

    def test_explicit_external_database_cannot_be_shadowed_by_case_variant(self):
        shell = {"UNDERSTOOD_DATABASE_URL": "chosen", "understood_database_url": "other"}
        with patch("launch.os.environ", shell), patch("launch.supervise"):
            self.assertEqual(launch.main(["--external-db", "--skip-build"]), 0)
        env = self.popen.call_args.kwargs["env"]
        self.assertEqual(env["UNDERSTOOD_DATABASE_URL"], "chosen")
        self.assertNotIn("understood_database_url", env)

    def test_repeat_start_requires_existing_build(self):
        self.files.side_effect = [True, True, False]
        self.assertEqual(launch.main(["--skip-build"]), 1)
        self.assertIn("without --skip-build", self.out.getvalue())
        self.popen.assert_not_called()

    def test_missing_tool_old_node_and_busy_port_fail_before_setup(self):
        self.which.side_effect = lambda name: None if name == "uv" else name
        self.assertEqual(launch.main([]), 1)
        self.assertIn("Install uv", self.out.getvalue())
        self.which.side_effect = lambda name: name
        self.run.return_value.stdout = "v20.0.0"
        self.assertEqual(launch.main([]), 1)
        self.assertIn("Node.js 22", self.out.getvalue())
        self.run.return_value.stdout = "v22.0.0"
        self.socket.return_value.__enter__.return_value.bind.side_effect = [None, OSError()]
        self.assertEqual(launch.main([]), 1)
        self.assertIn("3000", self.out.getvalue())
        self.popen.assert_not_called()

    def test_failed_migration_prevents_startup(self):
        os.environ["UNDERSTOOD_DATABASE_URL"] = "test-database"
        self.popen.return_value.returncode = 2
        self.assertEqual(launch.main(["--external-db", "--skip-build"]), 1)
        self.assertIn("Migrating PostgreSQL failed (exit 2)", self.out.getvalue())
        self.assertEqual(self.popen.call_count, 1)

    def test_interrupt_during_install_stops_the_command(self):
        os.environ["UNDERSTOOD_DATABASE_URL"] = "test-database"
        self.popen.return_value.poll.return_value = None
        with patch("launch.stop") as stop:
            self.assertEqual(launch.main(["--external-db"]), 130)
        stop.assert_called_once_with([self.popen.return_value])

    def test_ready_after_both_endpoints_and_ctrl_c_stops_all(self):
        children = [Mock() for _ in range(3)]
        for child in children:
            child.poll.return_value = None
        self.popen.side_effect = children
        response = self.http.return_value.getresponse.return_value.__enter__.return_value
        response.status = 200
        with patch("launch.stop") as stop, self.assertRaises(KeyboardInterrupt):
            launch.supervise("node")
        commands = [c.args[0] for c in self.popen.call_args_list]
        self.assertEqual(commands[0][-4:], ["--host", "127.0.0.1", "--port", "8000"])
        self.assertEqual(commands[1], [launch.PYTHON, "-m", "app.ingestion.worker"])
        self.assertEqual(
            commands[2], ["node", launch.NEXT, "start", "--hostname", "127.0.0.1", "--port", "3000"]
        )
        self.assertEqual(
            self.http.return_value.request.call_args_list,
            [call("GET", "/readyz"), call("GET", "/")],
        )
        self.assertIn("Understood ready at http://127.0.0.1:3000", self.out.getvalue())
        stop.assert_called_once_with(children)

    def test_worker_exit_after_readiness_stops_siblings(self):
        children = [Mock() for _ in range(3)]
        for child in children:
            child.poll.return_value = None
        children[1].poll.side_effect = [None, 0]
        self.popen.side_effect = children
        self.sleep.side_effect = None
        with patch("launch.reachable", return_value=True), patch("launch.stop") as stop:
            with self.assertRaisesRegex(launch.LaunchError, "worker exited"):
                launch.supervise("node")
        stop.assert_called_once_with(children)

    def test_worker_exit_during_http_probe_does_not_report_ready(self):
        api, worker, web = Mock(), Mock(), Mock()
        self.popen.side_effect = [api, worker, web]
        self.sleep.side_effect = None
        for child in (api, worker, web):
            child.poll.return_value = None

        def probe(port, path):
            if port == launch.WEB_PORT:
                worker.poll.return_value = 1
            return True

        with patch("launch.reachable", side_effect=probe), patch("launch.stop"):
            with self.assertRaisesRegex(launch.LaunchError, "worker exited"):
                launch.supervise("node")
        self.assertNotIn("Understood ready", self.out.getvalue())

    def test_partial_start_failure_cleans_up_only_started_children(self):
        api = Mock()
        self.popen.side_effect = [api, OSError()]
        with patch("launch.stop") as stop, self.assertRaises(OSError):
            launch.supervise("node")
        stop.assert_called_once_with([api])

    def test_unavailable_api_times_out_without_claiming_readiness(self):
        self.popen.return_value.poll.return_value = None
        self.http.return_value.request.side_effect = ConnectionRefusedError()
        with patch("launch.time.monotonic", side_effect=[0, 91]), patch("launch.stop") as stop:
            with self.assertRaisesRegex(launch.LaunchError, "timed out"):
                launch.supervise("node")
        self.assertNotIn("Understood ready", self.out.getvalue())
        stop.assert_called_once()

    def test_posix_cleanup_reaches_descendants_after_leader_exits(self):
        child = Mock(pid=123)
        with patch("launch.WINDOWS", False), patch.object(signal, "SIGKILL", 9, create=True):
            launch.stop([child])
        self.assertEqual(self.killpg.call_args_list, [call(123, signal.SIGTERM), call(123, 9)])

    def test_windows_cleanup_targets_only_the_started_process_tree(self):
        child = Mock(pid=456)
        child.poll.side_effect = [None, None, 1]
        child.wait.side_effect = subprocess.TimeoutExpired("node", 5)
        with (
            patch("launch.WINDOWS", True),
            patch.object(signal, "CTRL_BREAK_EVENT", 1, create=True),
        ):
            launch.stop([child])
        child.send_signal.assert_called_once_with(1)
        self.assertEqual(self.run.call_args.args[0], ["taskkill", "/PID", "456", "/T", "/F"])


if __name__ == "__main__":
    unittest.main()
