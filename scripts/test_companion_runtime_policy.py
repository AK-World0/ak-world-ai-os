import os
from pathlib import Path
import tempfile
import secrets
import unittest
from companion_runtime_policy import runtime_environment, role_sql, replace_upstream, proxy_config_location, validation_mounts

RELAY = "https://stream-7eb1d87---ak-world-speech-relay-3tbpwfaoda-el.a.run.app"
class PolicyTests(unittest.TestCase):
    def test_runtime_uses_only_new_state_and_preserves_identity_and_governor(self):
        env = runtime_environment({"SPEECH_RELAY_URL": RELAY, "JWT_SECRET": "existing",
            "INTEGRATION_SECRET_KEY": "existing-integration",
            "BRAIN_S3_SECRET_KEY": "old-storage-secret", "POSTGRES_PASSWORD": "old-admin",
            "AI_AGENT_SPEND_GOVERNOR_ENABLED": "true", "AI_AGENT_PROVIDER_EXECUTION_ENABLED": "false"},
            "a"*48, "b"*48)
        self.assertEqual(env["JWT_SECRET"], "existing")
        self.assertEqual(env["INTEGRATION_SECRET_KEY"], "existing-integration")
        self.assertEqual(env["AI_AGENT_SPEND_GOVERNOR_ENABLED"], "true")
        self.assertEqual(env["AI_AGENT_PROVIDER_EXECUTION_ENABLED"], "false")
        self.assertNotIn("BRAIN_S3_SECRET_KEY", env)
        self.assertNotIn("POSTGRES_PASSWORD", env)
        self.assertIn("ak_companion_runtime", env["DATABASE_URL"])
        self.assertEqual(env["BRAIN_MALWARE_SCANNER"], "clamav")
        self.assertEqual(env["BRAIN_MALWARE_FAIL_CLOSED"], "true")
        self.assertEqual(env["FCM_RELAY_ENABLED"], "false")
        self.assertEqual(env["COMPANION_WORKER_ENABLED"], "0")
    def test_unverified_or_credentialled_relay_refused(self):
        for relay in ("http://x", "https://other.a.run.app", RELAY+"?key=x",
                      RELAY.replace("https://", "https://user@"), RELAY+"/unexpected"):
            with self.subTest(relay=relay), self.assertRaises(ValueError):
                runtime_environment({"SPEECH_RELAY_URL": relay}, "a"*48, "b"*48)
    def test_private_environment_and_credential_injection_refused(self):
        with self.assertRaises(ValueError):
            role_sql("x';SELECT 1;--")
        with self.assertRaises(ValueError):
            runtime_environment({"SPEECH_RELAY_URL": RELAY, "JWT_SECRET": "x\nINJECTED=true"}, "a"*48, "b"*48)
    def test_proxy_config_update_preserves_bind_mount_inode(self):
        from companion_activate_runtime import write_inplace
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"Caddyfile"
            path.write_bytes(b"long original content")
            before = path.stat().st_ino
            write_inplace(path, b"new")
            self.assertEqual(path.read_bytes(), b"new")
            self.assertEqual(path.stat().st_ino, before)
            write_inplace(path, b"long original content")
            self.assertEqual(path.read_bytes(), b"long original content")
            self.assertEqual(path.stat().st_ino, before)
    def test_failed_route_activation_restores_previous_bytes_and_inode(self):
        from companion_activate_runtime import guarded_route_switch
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"Caddyfile"
            path.write_bytes(b"old")
            inode = path.stat().st_ino
            calls = []
            def activate():
                self.assertEqual(path.read_bytes(), b"new")
                calls.append("activate")
                raise RuntimeError("synthetic failed public probe")
            def rollback():
                self.assertEqual(path.read_bytes(), b"old")
                calls.append("rollback")
            with self.assertRaisesRegex(RuntimeError, "prior route restored and ready"):
                guarded_route_switch(path, b"old", b"new", activate, rollback)
            self.assertEqual(calls, ["activate", "rollback"])
            self.assertEqual(path.stat().st_ino, inode)
    def test_concurrent_proxy_change_is_never_overwritten(self):
        from companion_activate_runtime import guarded_route_switch
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"Caddyfile"
            path.write_bytes(b"someone-else")
            with self.assertRaises(ValueError):
                guarded_route_switch(path, b"old", b"new",
                                     lambda: self.fail("Must not activate"),
                                     lambda: self.fail("Must not rollback"))
            self.assertEqual(path.read_bytes(), b"someone-else")
    def test_successful_route_activation_keeps_new_bytes(self):
        from companion_activate_runtime import guarded_route_switch
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"Caddyfile"
            path.write_bytes(b"old")
            guarded_route_switch(path, b"old", b"new", lambda: None,
                                 lambda: self.fail("Unexpected rollback"))
            self.assertEqual(path.read_bytes(), b"new")
    def test_only_exact_isolated_upstream_changes(self):
        old = "# isolated\n:8443 {\n    reverse_proxy ak-companion-api-candidate-3a316e3:8000\n}\n"
        new = replace_upstream(old)
        self.assertEqual(new.replace("ak-companion-api-ed0db86", "ak-companion-api-candidate-3a316e3"), old)
        for content in ("reverse_proxy api:8000\n", old+old, old.replace("reverse_proxy", "# reverse_proxy")):
            with self.assertRaises(ValueError):
                replace_upstream(content)


class ProxyMountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name) / "https"
        self.folder.mkdir()
        self.config = self.folder / "Caddyfile"
        self.config.write_text("original")
        self.proxy = {"Config": {"Cmd": ["run", "--config", "/candidate/Caddyfile", "--adapter", "caddyfile"]},
            "Mounts": [{"Type": "bind", "Source": str(self.folder), "Destination": "/candidate", "RW": False},
                {"Type": "bind", "Source": str(self.folder/"caddy.no-file-capabilities"),
                 "Destination": "/usr/bin/caddy", "RW": False}]}
    def tearDown(self):
        self.temp.cleanup()
    def test_actual_vps_directory_bind_is_resolved(self):
        path, runtime = proxy_config_location(self.proxy, self.folder)
        self.assertEqual(path, self.config)
        self.assertEqual(runtime, "/candidate/Caddyfile")
    def test_file_bind_is_also_resolved(self):
        self.proxy["Config"]["Cmd"] = ["run", "--config=/etc/caddy/Caddyfile"]
        self.proxy["Mounts"] = [{"Type": "bind", "Source": str(self.config),
                                "Destination": "/etc/caddy/Caddyfile", "RW": False}]
        self.assertEqual(proxy_config_location(self.proxy, self.folder),
                         (self.config, "/etc/caddy/Caddyfile"))
    def test_candidate_overlay_preserves_parent_certificates_and_binary_mount(self):
        args = validation_mounts(self.proxy["Mounts"], "/root/private-check/Caddyfile", "/candidate/Caddyfile")
        self.assertEqual(args, ["--mount", "type=bind,src="+str(self.folder)+",dst=/candidate,readonly",
            "--mount", "type=bind,src="+str(self.folder/"caddy.no-file-capabilities")+",dst=/usr/bin/caddy,readonly",
            "--mount", "type=bind,src=/root/private-check/Caddyfile,dst=/candidate/Caddyfile,readonly"])
    def test_file_bind_is_replaced_without_duplicate_destination(self):
        mounts = [{"Type": "bind", "Source": str(self.config), "Destination": "/candidate/Caddyfile", "RW": False}]
        args = validation_mounts(mounts, "/new/Caddyfile", "/candidate/Caddyfile")
        self.assertEqual(args, ["--mount", "type=bind,src=/new/Caddyfile,dst=/candidate/Caddyfile,readonly"])
    def test_writable_or_unmounted_config_refused(self):
        self.proxy["Mounts"][0]["RW"] = True
        with self.assertRaises(ValueError):
            proxy_config_location(self.proxy, self.folder)
        self.proxy["Mounts"] = []
        with self.assertRaises(ValueError):
            proxy_config_location(self.proxy, self.folder)
    def test_symlink_escape_and_ambiguous_command_refused(self):
        outside = Path(self.temp.name)/"outside"
        outside.write_text("outside")
        self.config.unlink()
        self.config.symlink_to(outside)
        with self.assertRaises(ValueError):
            proxy_config_location(self.proxy, self.folder)
        self.config.unlink()
        self.config.write_text("original")
        self.proxy["Config"]["Cmd"] += ["--config", "/other"]
        with self.assertRaises(ValueError):
            proxy_config_location(self.proxy, self.folder)
    @unittest.skipUnless(os.environ.get("AK_RUNTIME_DOCKER_TEST") == "1", "Requires disposable Docker fixture")
    def test_real_docker_directory_overlay_never_changes_original_file(self):
        import subprocess
        candidate = Path(self.temp.name)/"new-Caddyfile"
        candidate.write_text("candidate")
        fixture = Path(self.temp.name)/"fixture"
        fixture.mkdir()
        (fixture/"Caddyfile").write_text("original")
        mounts = [{"Type": "bind", "Source": str(fixture), "Destination": "/candidate", "RW": False}]
        args = validation_mounts(mounts, candidate, "/candidate/Caddyfile")
        result = subprocess.run(["docker", "run", "--rm", "--network", "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            *args, "busybox:1.36", "cat", "/candidate/Caddyfile"],
            capture_output=True, text=True, timeout=30, check=True)
        self.assertEqual(result.stdout, "candidate")
        self.assertEqual((fixture/"Caddyfile").read_text(), "original")

@unittest.skipUnless(os.environ.get("AK_RUNTIME_TEST_DSN"), "Requires disposable CI PostgreSQL")
class RuntimeRoleTests(unittest.TestCase):
    def test_actual_database_application_access_without_admin_permissions(self):
        import psycopg
        password = secrets.token_urlsafe(36)
        dsn = os.environ["AK_RUNTIME_TEST_DSN"]
        with psycopg.connect(dsn, autocommit=True) as db:
            db.execute("CREATE TABLE public.application_fixture(id integer PRIMARY KEY, value text)")
            db.execute("CREATE TABLE public._ak_companion_staging_guard(token text)")
            db.execute("INSERT INTO public._ak_companion_staging_guard VALUES ('synthetic-fixture')")
            db.execute("CREATE TABLE public.alembic_version(version_num text)")
            db.execute("INSERT INTO public.alembic_version VALUES ('synthetic-version')")
            db.execute(role_sql(password))
        from psycopg.conninfo import conninfo_to_dict
        args = conninfo_to_dict(dsn)
        args.update(user="ak_companion_runtime", password=password)
        with psycopg.connect(**args, autocommit=True) as db:
            db.execute("INSERT INTO public.application_fixture VALUES (1,'before')")
            db.execute("UPDATE public.application_fixture SET value='after' WHERE id=1")
            self.assertEqual(db.execute("SELECT value FROM public.application_fixture").fetchone()[0], "after")
            db.execute("DELETE FROM public.application_fixture WHERE id=1")
            self.assertEqual(db.execute("SELECT version_num FROM public.alembic_version").fetchone()[0], "synthetic-version")
            for statement in ("SELECT * FROM public._ak_companion_staging_guard",
                "DELETE FROM public._ak_companion_staging_guard",
                "DELETE FROM public.alembic_version", "CREATE TABLE public.escape(id integer)",
                "ALTER ROLE ak_companion_runtime SUPERUSER",
                "SET session_replication_role='replica'", "TRUNCATE public.application_fixture"):
                with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    db.execute(statement)
            flags = db.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
            self.assertEqual(flags, (False,)*5)

if __name__ == "__main__":
    unittest.main()
