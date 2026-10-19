"""Prevent a second isolated rollout from resetting delivery scope/history fences."""
import copy
import unittest
from companion_streaming_upgrade_policy import PRIOR_SOURCE, verify_active, continuing_environment
from companion_streaming_upgrade_policy import (
    verify_protected_snapshot, CONFIRMED_BOOT, RETIRED_CANDIDATE,
)

class ConfirmedRebootTests(unittest.TestCase):
    def setUp(self):
        old={"Id":"same-container","Image":"same-image","Config":{"User":"akworld"},
            "HostConfig":{"Dns":None,"DnsOptions":None,"DnsSearch":None,
                          "ReadonlyRootfs":True,"CapDrop":["ALL"]},
            "Mounts":[{"Destination":"/app","Source":"existing","RW":False},
                      {"Destination":"/data","Source":"existing-volume","RW":True}],
            "NetworkSettings":{"Networks":{"original":{}}},
            "State":{"StartedAt":"2026-09-28T06:04:58.134114285Z","Running":True,
                     "Status":"running","OOMKilled":False}}
        self.before={"protected-api":old,RETIRED_CANDIDATE:copy.deepcopy(old)}
        self.now=copy.deepcopy(self.before)
        for name,value in self.now.items():
            value["HostConfig"].update(Dns=[],DnsOptions=[],DnsSearch=[])
            value["Mounts"].reverse()
            if name!=RETIRED_CANDIDATE:
                value["State"]["StartedAt"]="2026-10-17T20:59:54.349604909Z"
        self.now[RETIRED_CANDIDATE]["State"].update(Running=False,Status="exited")

    def verify(self):
        verify_protected_snapshot(self.before,self.now,CONFIRMED_BOOT)

    def test_observed_reboot_null_empty_dns_mount_order_and_retired_exit_accepted(self):
        saved=copy.deepcopy((self.before,self.now))
        self.verify()
        self.assertEqual((self.before,self.now),saved)

    def test_real_dns_change_refused_for_each_dns_field(self):
        host=self.now["protected-api"]["HostConfig"]
        for key in ("Dns","DnsOptions","DnsSearch"):
            host[key]=["unexpected-change"]
            with self.assertRaises(ValueError): self.verify()
            host[key]=[]

    def test_image_identity_or_application_configuration_change_refused(self):
        for key,value in (("Id","replacement"),("Image","new-image"),("Config",{"User":"root"})):
            original=self.now["protected-api"][key]
            self.now["protected-api"][key]=value
            with self.assertRaises(ValueError): self.verify()
            self.now["protected-api"][key]=original

    def test_mount_security_or_network_change_refused(self):
        original=copy.deepcopy(self.now)
        for change in (
            lambda: self.now["protected-api"]["Mounts"][0].update(RW=False),
            lambda: self.now["protected-api"]["HostConfig"].update(ReadonlyRootfs=False),
            lambda: self.now["protected-api"]["NetworkSettings"]["Networks"].update(other={}),
        ):
            change()
            with self.assertRaises(ValueError): self.verify()
            self.now=copy.deepcopy(original)

    def test_later_restart_or_unknown_host_boot_refused(self):
        from datetime import timedelta
        with self.assertRaises(ValueError):
            verify_protected_snapshot(self.before,self.now,CONFIRMED_BOOT+timedelta(days=1))
        self.now["protected-api"]["State"]["StartedAt"]="2026-10-19T07:00:00Z"
        with self.assertRaises(ValueError): self.verify()

    def test_protected_service_shutdown_or_oom_refused(self):
        for update in ({"Running":False,"Status":"exited"},{"OOMKilled":True}):
            original=copy.deepcopy(self.now["protected-api"]["State"])
            self.now["protected-api"]["State"].update(update)
            with self.assertRaises(ValueError): self.verify()
            self.now["protected-api"]["State"]=original

    def test_missing_protected_container_refused(self):
        del self.now[RETIRED_CANDIDATE]
        with self.assertRaises(ValueError): self.verify()

class StreamingUpgradeContinuityTests(unittest.TestCase):
    def setUp(self):
        self.record={"source_commit":PRIOR_SOURCE,"api_id":"api-original","worker_id":"worker-original",
            "fcm_enabled":True,"replays_copied_history":False,
            "notification_cutoff":"2026-10-17T09:29:51+00:00"}
        def runtime(identity):
            return {"Id":identity,"State":{"Running":True},"Config":{"Labels":{"ak.source":PRIOR_SOURCE}}}
        self.api=runtime("api-original")
        self.worker=runtime("worker-original")
        self.plan={"tenant_id":"selected-tenant","owner_user_id":"selected-owner"}
        self.env={name:"unchanged-private-fixture" for name in (
            "DATABASE_URL","REDIS_URL","BRAIN_STORAGE_BACKEND","BRAIN_STORAGE_ROOT",
            "BRAIN_CLAMAV_HOST","BRAIN_MALWARE_FAIL_CLOSED","FCM_RELAY_URL",
            "FCM_RELAY_HMAC_FILE","JWT_SECRET","INTEGRATION_SECRET_KEY")}
        self.env.update(FCM_RELAY_ENABLED="true",COMPANION_NOTIFICATION_DELIVERY_ENABLED="0",WORKER_KEY="old-key")
        self.worker_env=dict(self.env,COMPANION_WORKER_ENABLED="1",COMPANION_NOTIFICATION_DELIVERY_ENABLED="1",
            COMPANION_DELIVERY_TENANT_ID=self.plan["tenant_id"],COMPANION_DELIVERY_OWNER_ID=self.plan["owner_user_id"],
            COMPANION_DELIVERY_NOT_BEFORE=self.record["notification_cutoff"])

    def test_verified_active_checkpoint_accepted(self):
        verify_active(self.record,self.api,self.worker)

    def test_old_activation_or_replaced_runtime_refused(self):
        for target,key,value in ((self.record,"source_commit","ed0db86"),(self.record,"fcm_enabled",False),
            (self.record,"replays_copied_history",True),(self.api,"Id","replacement")):
            baseline=copy.deepcopy(target)
            target[key]=value
            with self.assertRaises(ValueError):
                verify_active(self.record,self.api,self.worker)
            target.clear();target.update(baseline)
        self.worker["State"]["Running"]=False
        with self.assertRaises(ValueError):
            verify_active(self.record,self.api,self.worker)

    def test_original_cutoff_scope_and_all_settings_survive_upgrade(self):
        original=copy.deepcopy((self.env,self.worker_env))
        api,worker,cutoff=continuing_environment(self.record,self.env,self.worker_env,self.plan,"new-key")
        self.assertEqual(cutoff,self.record["notification_cutoff"])
        self.assertEqual(worker["COMPANION_DELIVERY_NOT_BEFORE"],cutoff)
        for before,after in zip(original,(api,worker)):
            self.assertEqual(after,{**before,"WORKER_KEY":"new-key"})
        self.assertEqual((self.env,self.worker_env),original)

    def test_missing_naive_or_shifted_cutoff_refused(self):
        for cutoff in (None,"", "2026-10-17T09:29:51", "2026-10-18T09:29:51+00:00"):
            record={**self.record,"notification_cutoff":cutoff}
            with self.assertRaises(ValueError):
                continuing_environment(record,self.env,self.worker_env,self.plan,"new-key")

    def test_changed_owner_tenant_activation_or_runtime_credentials_refused(self):
        for key,value in (("COMPANION_DELIVERY_OWNER_ID","other-owner"),
            ("COMPANION_DELIVERY_TENANT_ID","other-tenant"),("COMPANION_NOTIFICATION_DELIVERY_ENABLED","0"),
            ("FCM_RELAY_ENABLED","false"),("DATABASE_URL","other-database"),("JWT_SECRET","changed")):
            worker={**self.worker_env,key:value}
            with self.assertRaises(ValueError):
                continuing_environment(self.record,self.env,worker,self.plan,"new-key")

if __name__=="__main__":
    unittest.main()
