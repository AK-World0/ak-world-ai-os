# Confirmed VPS reboot recovery — 2026-10-19

Owner read-only evidence: /proc/stat host boot 2026-10-17T20:59:39Z.
Protected API/proxy/PostgreSQL/Redis/ClamAV have identical container IDs,
images and application Config, and restarted around 20:59:54Z.
API/proxy HostConfig differences are restricted to Dns/DnsOptions/DnsSearch.
Proxy mounts differ only in order. Old 3a316e3 candidate is exited.
Active d035dcf scoped-delivery API/worker are running with matching saved IDs.

The first streaming upgrade refused before image build/runtime changes.
Do not overwrite the original protected-baseline.private.json.
Targeted driver accepts only this pinned boot epoch and starts within 120 seconds,
same ID/image/Config, exactly equivalent mounts, same network memberships,
same HostConfig except null/missing versus empty DNS arrays.
Actual DNS changes remain rejected. Unavailable/OOM protected services rejected.
The single retired 3a316e3 candidate may remain exited; it is never restarted.
Original baseline hash and allowed normalization are saved in a new private
reboot-continuity record alongside the current prebuild snapshots.
Current fingerprints are then enforced across build and isolated route switch.
Existing FCM scope/cutoff, rollback, signer and pairing protections remain.
No application source changes; target remains tested 58944e785ad688d934984e98e5d0c64ccc58d8af.
Recovery requires fresh tools CI and actual owner terminal output.
Physical acceptance NOT_TESTED; final installer NOT_RELEASED.
