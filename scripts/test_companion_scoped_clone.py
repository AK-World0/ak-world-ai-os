import importlib.util
import os
from pathlib import Path
import unittest
from sqlalchemy import Boolean, Column, ForeignKey, MetaData, String, Table, Text, create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

spec = importlib.util.spec_from_file_location("clone", Path(__file__).with_name("companion_scoped_clone.py"))
clone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clone)

@unittest.skipUnless(os.environ.get("AK_CLONE_TEST_URL"), "Disposable PostgreSQL test service required")
class ScopedCopyPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = make_url(os.environ["AK_CLONE_TEST_URL"])
        if url.host != "127.0.0.1" or url.database != "postgres":
            raise RuntimeError("Tests require the disposable loopback CI service")
        cls.admin = create_engine(url, isolation_level="AUTOCOMMIT")
        with cls.admin.connect() as c:
            c.exec_driver_sql("CREATE ROLE ak_companion_stage LOGIN SUPERUSER PASSWORD 'isolated-ci'")
            c.exec_driver_sql("CREATE DATABASE ak_companion_clone_source_ci")
            c.exec_driver_sql("CREATE DATABASE ak_companion_ed0db86 OWNER ak_companion_stage")
        cls.source = create_engine(url.set(database="ak_companion_clone_source_ci"))
        cls.destination = create_engine(url.set(database="ak_companion_ed0db86", username="ak_companion_stage"))
        cls.metadata = MetaData(schema="public")
        m = cls.metadata
        cls.tenants = Table("tenants",m,Column("id",String,primary_key=True))
        cls.users = Table("users",m,Column("id",String,primary_key=True),Column("is_active",Boolean,nullable=False),Column("private_note",Text))
        cls.roles = Table("roles",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")))
        cls.permissions = Table("permissions",m,Column("id",String,primary_key=True),Column("code",String,unique=True))
        cls.links = Table("role_permissions",m,Column("role_id",String,ForeignKey("public.roles.id"),primary_key=True),Column("permission_id",String,ForeignKey("public.permissions.id"),primary_key=True))
        cls.memberships = Table("memberships",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("user_id",String,ForeignKey("public.users.id")),Column("role_id",String,ForeignKey("public.roles.id")))
        cls.devices = Table("executive_devices",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("owner_user_id",String,ForeignKey("public.users.id")),Column("platform",String),Column("status",String),Column("revoked_at",String),Column("profile",Text))
        cls.credentials = Table("device_credentials",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("device_id",String,ForeignKey("public.executive_devices.id")),Column("status",String),Column("revoked_at",String),Column("secret_hash",String))
        cls.commands = Table("device_commands",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("device_id",String,ForeignKey("public.executive_devices.id")),Column("status",String),Column("error_message",Text))
        cls.jobs = Table("job_runs",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("status",String),Column("error_message",Text))
        cls.projects = Table("projects",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")))
        cls.tasks = Table("tasks",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("project_id",String,ForeignKey("public.projects.id")))
        cls.nodes = Table("nodes",m,Column("id",String,primary_key=True),Column("tenant_id",String,ForeignKey("public.tenants.id")),Column("parent_id",String,ForeignKey("public.nodes.id",deferrable=True,initially="DEFERRED")))

    @classmethod
    def tearDownClass(cls):
        cls.source.dispose()
        cls.destination.dispose()
        cls.admin.dispose()

    def setUp(self):
        for engine in (self.source,self.destination):
            self.metadata.drop_all(engine)
            self.metadata.create_all(engine)
        with self.destination.begin() as c:
            c.exec_driver_sql("DROP TABLE IF EXISTS public._ak_companion_staging_guard")
            c.exec_driver_sql("CREATE TABLE public._ak_companion_staging_guard(token text NOT NULL)")
            c.execute(text("INSERT INTO public._ak_companion_staging_guard VALUES (:token)"),{"token":"test-guard"})
        with self.source.begin() as c:
            c.execute(self.tenants.insert(),[{"id":"a"},{"id":"b"}])
            c.execute(self.users.insert(),[{"id":"owner-a","is_active":True,"private_note":"only-a"},{"id":"owner-b","is_active":True,"private_note":"excluded-b"}])
            c.execute(self.roles.insert(),[{"id":"role-a","tenant_id":"a"},{"id":"role-b","tenant_id":"b"}])
            c.execute(self.permissions.insert(),[{"id":"permission-a","code":"jobs.manage"},{"id":"permission-b","code":"unrelated"}])
            c.execute(self.links.insert(),[{"role_id":"role-a","permission_id":"permission-a"},{"role_id":"role-b","permission_id":"permission-b"}])
            c.execute(self.memberships.insert(),[{"id":"member-a","tenant_id":"a","user_id":"owner-a","role_id":"role-a"},{"id":"member-b","tenant_id":"b","user_id":"owner-b","role_id":"role-b"}])
            c.execute(self.devices.insert(),[{"id":"windows-a","tenant_id":"a","owner_user_id":"owner-a","platform":"windows","status":"trusted","revoked_at":None,"profile":"saved-name"},{"id":"android-a","tenant_id":"a","owner_user_id":"owner-a","platform":"android","status":"trusted","revoked_at":None,"profile":"saved-phone"},{"id":"windows-b","tenant_id":"b","owner_user_id":"owner-b","platform":"windows","status":"trusted","revoked_at":None,"profile":"not-copied"}])
            c.execute(self.credentials.insert(),[{"id":"credential-w","tenant_id":"a","device_id":"windows-a","status":"active","revoked_at":None,"secret_hash":"hash-kept-w"},{"id":"credential-a","tenant_id":"a","device_id":"android-a","status":"active","revoked_at":None,"secret_hash":"hash-kept-a"}])
            c.execute(self.commands.insert(),[{"id":"command-a","tenant_id":"a","device_id":"windows-a","status":"queued"}])
            c.execute(self.jobs.insert(),[{"id":"job-a","tenant_id":"a","status":"scheduled"},{"id":"job-b","tenant_id":"b","status":"queued"}])
            c.execute(self.projects.insert(),[{"id":"project-a","tenant_id":"a"},{"id":"project-b","tenant_id":"b"}])
            c.execute(self.tasks.insert(),[{"id":"task-a","tenant_id":"a","project_id":"project-a"}])
            c.execute(self.nodes.insert(),[{"id":"node-a1","tenant_id":"a","parent_id":"node-a2"},{"id":"node-a2","tenant_id":"a","parent_id":"node-a1"}])

    def collect(self):
        with clone.source_snapshot(self.source) as c:
            return clone.collect_rows(c,"a","owner-a")

    def test_scoped_copy_preserves_pairing_permissions_and_source_queues(self):
        tables,selected=self.collect()
        result=clone.write_rows(self.destination,tables,selected,"test-guard")
        self.assertTrue(result["pairing_preserved"])
        with self.destination.connect() as c:
            self.assertEqual(c.execute(select(self.tenants.c.id)).scalars().all(),["a"])
            self.assertEqual(c.execute(select(self.users.c.id)).scalars().all(),["owner-a"])
            self.assertEqual(c.execute(select(self.permissions.c.id)).scalars().all(),["permission-a"])
            self.assertEqual(set(c.execute(select(self.credentials.c.secret_hash)).scalars()),{"hash-kept-w","hash-kept-a"})
            self.assertEqual(c.execute(select(self.commands.c.status)).scalar_one(),"cancelled")
            self.assertEqual(c.execute(select(self.jobs.c.status)).scalar_one(),"cancelled")
            self.assertEqual(set(c.execute(select(self.nodes.c.id)).scalars()),{"node-a1","node-a2"})
        with self.source.connect() as c:
            self.assertEqual(c.execute(select(self.commands.c.status)).scalar_one(),"queued")
            self.assertEqual(c.execute(select(self.jobs.c.status).where(self.jobs.c.id=="job-a")).scalar_one(),"scheduled")
            self.assertEqual(set(c.execute(select(self.users.c.id)).scalars()),{"owner-a","owner-b"})

    def test_source_transaction_actually_rejects_updates(self):
        with self.assertRaises(DBAPIError):
            with clone.source_snapshot(self.source) as c:
                c.execute(self.jobs.update().values(status="cancelled"))
        with self.source.connect() as c:
            self.assertEqual(c.execute(select(self.jobs.c.status).where(self.jobs.c.id=="job-a")).scalar_one(),"scheduled")

    def test_cross_workspace_foreign_key_is_refused(self):
        with self.source.begin() as c:
            c.execute(self.tasks.insert(),{"id":"cross","tenant_id":"a","project_id":"project-b"})
        with self.assertRaisesRegex(clone.CopyRefused,"Cross-workspace"):
            self.collect()

    def test_wrong_fence_cannot_clear_destination(self):
        tables,selected=self.collect()
        with self.destination.begin() as c:
            c.execute(self.tenants.insert(),{"id":"sentinel"})
        with self.assertRaisesRegex(clone.CopyRefused,"fence mismatch"):
            clone.write_rows(self.destination,tables,selected,"wrong")
        with self.destination.connect() as c:
            self.assertEqual(c.execute(select(self.tenants.c.id)).scalar_one(),"sentinel")

    def test_missing_dependency_rolls_back_the_entire_import(self):
        tables,selected=self.collect()
        selected["permissions"].clear()
        with self.assertRaisesRegex(clone.CopyRefused,"foreign-key verification"):
            clone.write_rows(self.destination,tables,selected,"test-guard")
        with self.destination.connect() as c:
            self.assertEqual(c.execute(select(self.users.c.id)).all(),[])

if __name__ == "__main__":
    unittest.main()
