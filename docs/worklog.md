# Work log

Chronological record of each step for the Veolia security-reporting and Bank of
Hawaii OpenSCAP work, including every command run on M5. Times are
America/Chicago unless marked UTC. This file never contains passwords, tokens,
private keys, community strings, or other secret values; credentials are named
by their Controller object only.

Scope labels: **read-only** (no state changed), **Mac** (external development
device only), **M5 change** (requires the user's explicit approval first).

## 2026-11-16 — Phase 0: read-only discovery

### Repository (Mac, read-only)

- `main` clean and equal to `origin/main` at `6a391d8`. Controller runtime pin
  remains `d7d2d71`; the two later commits are documentation only.
- `requirements.yml` is empty; managed-host roles use built-ins only.

### M5 capacity (read-only, ~17:25 CST / 23:25 UTC)

Commands, via `ssh diem@192.168.86.44`:

```bash
date -Is; hostname; free -h; swapon --show; vmstat 5 3; df -h / /home
podman ps --format "{{.Names}}\t{{.Status}}"
```

| Item | Observation |
| --- | --- |
| RAM | 30 GiB total, 22 GiB used, 8.3 GiB available |
| Swap | 15.6 GiB partition, 4.0 GiB used; vmstat si/so 0 in all three samples |
| Root / home | 62 GiB / 816 GiB available |
| Running AAP containers | Controller, EDA (API, daphne, web, 2 workers, 2 activation workers), gateway and proxy, Hub (api, content, web, 2 workers), PostgreSQL, Redis, receptor, Ansible MCP |

Swap in use grew from about 0.5 GiB (October) to 4.0 GiB, but no swap-in/out
occurred while sampled. The Lightspeed and metrics containers listed in the
September server reference were not in the running list; not investigated.

### Demo guests (read-only)

Commands, using `virsh --readonly --connect qemu:///system`:

```bash
virsh version
virsh list --all
virsh dominfo <domain>
virsh dumpxml --inactive <domain>   # filtered to memory, os, loader, disk lines
virsh snapshot-list <domain>
virsh domblkinfo <domain> vda --human
virsh domblklist aap-demo-rhel-standard --details
virsh pool-list --all
```

| Domain | State | vCPU | Memory (max/current) | Firmware | Disk | Snapshots |
| --- | --- | --- | --- | --- | --- | --- |
| `aap-demo-rhel-standard` | running | 2 | 2 GiB / 2 GiB | BIOS (no loader/nvram) | qcow2 `vda`, 40 GiB virtual, 5.5 GiB allocated; seed ISO `sda` raw cdrom | none |
| `aap-demo-rhel-exception` | running | 2 | 2 GiB / 2 GiB | BIOS (no loader/nvram) | qcow2 `vda`, 40 GiB virtual, 5.2 GiB allocated; seed ISO raw cdrom | none |

Libvirt 11.10.0, QEMU 10.1.0. Both domains are persistent with autostart
disabled. BIOS firmware and a qcow2 system disk allow internal snapshots; the
read-only seed ISO must be excluded from the snapshot explicitly.

### AAP license (read-only)

Command (selected nonsecret fields only):

```bash
podman exec automation-controller-task awx-manage shell -c "
from awx.conf.license import get_license
d = get_license()
for k in ('license_type','subscription_name','valid_key','compliant','date_expired',
          'license_date','time_remaining','trial','instance_count','current_instances'):
    print(k, '=', d.get(k))"
```

Result: 60-day Self-Supported trial (100 managed nodes), `valid_key: True`,
`compliant: False`, `date_expired: True`, expiry 2026-11-08 04:59:59 UTC
(about 8.8 days before this check), 3 current instances. Jobs will fail until
the user installs a renewed subscription.

### Event-Driven Ansible decision environments (read-only)

Commands:

```bash
podman images --format "{{.Repository}}:{{.Tag}} {{.Digest}}"
podman exec automation-eda-api aap-eda-manage shell -c "<list DecisionEnvironment id, name, image_url>"
```

EDA defines `Default Decision Environment`
(`registry.redhat.io/ansible-automation-platform-27/de-supported-rhel9:latest`)
and `Hub Default Decision Environment` (`rhel-m5.lan/de-supported-rhel9:latest`).
No `de-` image is cached in the `diem` user's Podman storage, so its collection
content is unverified. Only the supported EE (`ee-supported-rhel9`, digest
`563d524b…`) is cached.

### Runtime EE content (Mac, read-only)

Started the external validation VM with `podman machine start auto-lab-validation`,
then ran through Navigator with the pinned runtime image ID
`sha256:d0ec1ac135c1eb831bb6c5fa6784e9ebebc407bec6141823b89c665b2a65f511`:

```bash
ansible-navigator exec --eei "$runtime_ee" --pp never --dc false --mode stdout \
  'ansible-galaxy collection list'
```

Relevant collections already in the EE: `servicenow.itsm` 2.15.1 (includes
`configuration_item`, `attachment_upload`, `api` modules and the
`servicenow.itsm.records` EDA polling source), `redhat.rhel_system_roles`
1.120.5 (includes `rhc`), `redhat.insights` 1.3.1, `ansible.eda` 2.12.1,
`ansible.utils` 6.0.3, `ansible.posix` 2.2.0. No new download is needed for the
runtime EE; any adoption will be declared and pinned in `requirements.yml`.

## 2026-11-16 — AAP subscription renewal verified (read-only, ~17:42 CST)

The user installed a new subscription through the AAP UI. Same `awx-manage`
field-limited read as above:

| Field | Value |
| --- | --- |
| Subscription | Red Hat Developer Subscription for Individuals (`license_type: enterprise`, `trial: False`) |
| Status | `valid_key: True`, `compliant: True`, `date_expired: False` |
| Expiry | 2027-02-04 04:59:59 UTC |
| Managed nodes | 16 licensed, 3 counted |

The 16-node limit is ample for the two demo guests. `rhel_standard` was still
at 2 GiB with no snapshots at this check; the resize had not yet been run.

## 2026-11-16 — M5 memory-pressure investigation (read-only)

User request: determine whether M5 has real memory pressure or only stale
swap, identify consumers, and propose fixes. Nothing was changed.

### Pressure indicators (~17:43–17:46 CST)

Commands, as `diem` over SSH:

```bash
cat /proc/pressure/memory /proc/pressure/cpu /proc/pressure/io
grep -o "psi=[^ ]*" /proc/cmdline; grep CONFIG_PSI /boot/config-$(uname -r)
free -h; swapon --show; vmstat -w 5 12
grep -E "MemTotal|MemAvailable|Cached|SwapCached|AnonPages|Shmem:|Slab|SReclaimable|Committed_AS|CommitLimit" /proc/meminfo
cat /proc/sys/vm/swappiness; uptime; id
journalctl --list-boots; journalctl --disk-usage
journalctl -k --since "-30 days" --no-pager | grep -iE "out of memory|oom"
podman inspect -f "{{.State.OOMKilled}} {{.RestartCount}}" <each container>
# 60-second delta of reclaim/swap counters:
grep -E "^(pswpin|pswpout|pgmajfault|allocstall_normal|allocstall_movable|pgscan_direct|pgsteal_direct|pgscan_kswapd|oom_kill) " /proc/vmstat
```

- **PSI is unavailable.** `/proc/pressure/*` is absent: the RHEL 10 kernel
  (`6.12.0-211.54.1.el10_2`) is built with `CONFIG_PSI_DEFAULT_DISABLED=y` and
  no `psi=1` boot argument is set. Kernel reclaim/swap counters were used instead.
- `free`: 30 GiB total, 23 GiB used, 7.8 GiB available; swap 4.0 GiB of 15.6 GiB
  used, 0.55 GiB of it also cached in RAM. Swappiness 10. Uptime 64 days.
- `vmstat -w 5 12` (60 s): `so` 0 in every sample; `si` 0–30 KiB/s; CPU 98–99 % idle.
- 60-second counter deltas: `pswpout` 0, `pswpin` 67 pages (~0.26 MiB),
  `pgmajfault` 38, direct reclaim (`allocstall_*`, `pgscan_direct`) 0, `kswapd` scans 0.
- Since boot: `oom_kill` 0; `pswpout` 1,750,210 pages (~6.7 GiB written to
  swap over 64 days); `allocstall_movable` 16,005 and `pgscan_direct` 822,330,
  so direct reclaim happened at some earlier point but is not happening now.
- No container is marked OOM-killed and none has restarted.
- The `diem` account is in `systemd-journal`, so no sudo was needed. The journal
  only covers 2026-11-14 10:49 EST onward (622 MiB on disk); the kernel log in that
  window has no entries. The `oom_kill` counter covers the full 64-day uptime.
  For a sudo-level view in the user's own terminal:
  `sudo journalctl -k --since "-30 days" --no-pager | grep -iE "out of memory|oom"`.

**Conclusion:** no current memory pressure. The 4 GiB of swap is stale cold
pages written during earlier reclaim episodes (likely installation or image/content
work); it is only trickling back in. Headroom, not active pressure, is the
constraint: about 7.8 GiB is available before the planned +2 GiB for `rhel_standard`.

### Consumers (~17:45 CST)

Commands:

```bash
podman stats --no-stream --format "{{.Name}} {{.MemUsage}}" | sort -k2 -h
ps -eo pid,user,rss,comm --sort=-rss | head -20
ps -eo pid,rss,args --sort=-rss | grep qemu-kvm      # mapped to guest names
awk '/^Name:/{n=$2} /^VmSwap:/{...}' /proc/[0-9]*/status   # per-process swap
cat /sys/fs/cgroup/<container cgroup>/memory.{current,swap.current,peak,max}
podman top <container> comm                         # worker process counts
lscpu
```

| Consumer | RSS / cgroup memory | Swap | Lifetime peak | Processes |
| --- | --- | --- | --- | --- |
| `automation-eda-api` | 4.1 GiB | 0.49 GiB | 4.3 GiB | 29 gunicorn workers + master |
| `automation-hub-api` | 4.0 GiB | 0.04 GiB | 3.9 GiB | 29 pulpcore-api workers + master |
| `automation-controller-web` | 3.8 GiB | 0.56 GiB | 4.5 GiB | 29 uwsgi workers + master, nginx |
| `automation-gateway` | 3.2 GiB | 0.35 GiB | 3.5 GiB | 29 uwsgi workers + master, nginx |
| qemu `aap-demo-rhel-exception` | 1.9 GiB | 0.15 GiB | — | guest |
| qemu `aap-demo-rhel-standard` | 1.9 GiB | 0.14 GiB | — | guest |
| `automation-controller-task` | 0.7 GiB | 0.65 GiB | 1.5 GiB | dispatcher, callback receivers |
| `postgresql` | 0.4 GiB | 0.13 GiB | 0.6 GiB | 116 connections (pulp 45, eda 39, gateway 16, awx 9) |
| Every other container | ≤ 0.22 GiB each | ≤ 0.27 GiB each | — | — |
| `ansiblemcp` | 0.10 GiB | 0.04 GiB | 0.26 GiB | — |

No container has a memory limit (`memory.max = max`). The four API services
together hold about 15 GiB, roughly half of RAM, almost entirely in web worker
processes of about 130 MiB each.

The worker counts come from installer defaults. `inventory-growth` sets none of the
tuning variables below, so the defaults apply:
`controller_uwsgi_processes`, `gateway_uwsgi_processes`, `eda_gunicorn_workers`,
and `hub_api_workers` all default to `ansible_processor_vcpus * 2 + 1`. The
observed 29 workers per service implies the installer saw 14 vCPUs (the
i5-14500HX has 14 cores and 20 threads). Checked by grepping only those variable
names in `inventory-growth`, the README tables, and the installer roles'
`defaults/main.yml`; no secret-bearing lines were read.

PostgreSQL (`SHOW` read-only): `shared_buffers` 3156 MB, `effective_cache_size`
6313 MB, `work_mem` 4 MB, `max_connections` 1024. Only touched shared buffers are
resident (host `Shmem` is 0.7 GiB), so this is a growth ceiling rather than
current use.

### Peak behavior during an AAP job (18:46–18:58 EST)

A read-only sampler ran on M5 over SSH (script kept in the Mac session scratchpad,
not the repository). It recorded `vmstat -w -t 5 144`, `MemAvailable` and swap
every 30 s, `podman stats` every 2 min, and `/proc/vmstat` reclaim/swap counter
deltas across the window. It wrote three small temporary files under M5 `/tmp`
and removed them on exit.

The user launched **Auto Lab | Scheduled audit and report** at the Controller UI.
Read back with `awx-manage shell` (job status and artifact dispositions only):

| ID | Type | Name | Status | Duration |
| --- | --- | --- | --- | --- |
| 111 | Workflow | Auto Lab \| Scheduled audit and report | successful | 23:50:44–23:51:03 UTC |
| 112 | Job | Auto Lab \| Pre-check targets | successful | 6 s, EE 6 |
| 113 | Job | Auto Lab \| Check policy | successful | 8 s, EE 6, revision `d7d2d71` |
| 114 | Job | Auto Lab \| Report policy | successful | 3 s, EE 6 |

Job 113 dispositions: `rhel_standard` snmp_service `pass`, snmp_community
`approved_deviation`, console_login_banner `pass`; `rhel_exception`
snmp_service `approved_deviation`, snmp_community `not_applicable`,
console_login_banner `approved_waiver`. All six match the documented demo,
so the SNMP exception demo still passes after the license renewal (guest at 2 GiB).

Memory during the job:

- `MemAvailable`: 7.95 GiB before, low of 7.53 GiB at job start (−430 MiB),
  then 7.55–7.70 GiB after (about 0.3 GiB lower, mostly pages faulted back from swap).
- Swap-in burst 18:50:40–18:51:05: peak `si` 20.7 MiB/s for one 5-s interval;
  163 MiB swapped in over the window (`pswpin` 41,680 pages), 33,678 major faults.
  **`so` stayed 0 throughout; swap use fell from 4,114 to 4,095 MiB.**
- `free` dipped to 315 MiB with kswapd reclaiming page cache (58,654 scans);
  direct reclaim was negligible (4 allocation stalls, 284 pages); `oom_kill` 0.
- CPU stayed 91–99 % idle. The 19-s job fell between 30-s container listings,
  so the job's EE container was not captured individually.

**Interpretation:** the job paged cold Controller/dispatcher code back in from swap,
which adds a little latency, but nothing new was pushed to swap and there was
no sustained reclaim. This is a headroom issue, not active pressure.

### Further read-only checks for the proposals

```bash
# PSS and swap per web/API worker, from /proc/<pid>/smaps_rollup (diem-owned processes)
# README rows for container_pull_images, registry_*, *_skip_install
grep -nE "^\[" inventory-growth             # group headers only
sed -n 13,24p inventory-growth              # host lines of four groups, secret-filtered
systemctl --user list-unit-files | grep -iE "lightspeed|metrics|mcp"
systemctl --user list-units --all | grep -iE "lightspeed|metrics|mcp"
podman ps -a --filter status=exited --filter status=created
grep -nE "PLAY RECAP|lightspeed|automationmetrics" aap_install.log | tail
```

| Service | Processes | Total PSS | PSS per process | Swap |
| --- | --- | --- | --- | --- |
| `automation-controller-web` (uwsgi) | 30 | 3,669 MiB | 122 MiB | 389 MiB |
| `automation-gateway` (uwsgi) | 30 | 2,823 MiB | 94 MiB | 102 MiB |
| `automation-eda-api` (gunicorn) | 30 | 3,992 MiB | 133 MiB | 387 MiB |
| `automation-hub-api` (pulpcore-api) | 30 | 3,947 MiB | 131 MiB | 8 MiB |

- `container_pull_images` defaults to `true` and is not set in `inventory-growth`:
  an installer re-run would pull newer `:latest` component images.
- `inventory-growth` still lists `rhel-m5.lan` under `[automationmetrics]` and
  `[ansiblelightspeed]`. Their containers exited about two months ago
  (`automation-metrics-web` and `ansible-lightspeed` with code 137, i.e. SIGKILL;
  the cause is unknown because the journal only covers 2026-11-14 onward).
  The metrics units are enabled but failed; `ansible-lightspeed.service` is
  disabled and failed. The last installer run finished 2026-09-12 20:52. A
  re-run with the current inventory would probably recreate and start both.
- A `vault-dev` container exists in the created state (never started); it is unrelated.

### Proposed options (not applied; each needs user approval)

| # | Option | Expected saving | Risk / cost | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | Set `controller_uwsgi_processes`, `gateway_uwsgi_processes`, `eda_gunicorn_workers`, `hub_api_workers` to 5 in `inventory-growth` and re-run the installer | About 11 GiB PSS (24 fewer processes × 94–133 MiB each), plus ~0.9 GiB of their swap; expect 9–11 GiB once workers warm up | Lower concurrent API/UI throughput (fine for a single-user lab); installer re-run restarts every AAP container (roughly 20–30 min outage). Must also pin images and keep metrics/Lightspeed down (rows 2–3) | **Do it**, in a planned window, after an installer backup |
| 2 | `container_pull_images=false` for that re-run | — | Without it, the re-run becomes an unplanned upgrade of every `:latest` image, including the Controller EE tag | Required with #1 |
| 3 | Keep metrics and Lightspeed off for the re-run (`automationmetrics_skip_install=true`; remove `rhel-m5.lan` from `[ansiblelightspeed]`) | Prevents adding back services that were stopped two months ago | Verify the installer's behavior for a removed group in the README first; it may not uninstall, only skip | Required with #1 |
| 4 | `postgresql_shared_buffers=1GB` (and `postgresql_effective_cache_size` to match) in the same re-run | ~0 GiB now (only touched buffers are resident); caps up to ~2 GiB of future growth | Smaller DB cache; negligible at lab scale; no extra restart cost if bundled with #1 | Optional; bundle with #1 |
| 5 | Stop/disable `ansiblemcp` | ~0.1 GiB RSS + 0.04 GiB swap | Loses MCP access; a re-run would restart it unless its group is removed | Not worth it unless unused |
| 6 | `sudo swapoff -a && sudo swapon -a` | 0 GiB RAM — it moves ~4 GiB of cold pages back into RAM (available falls to about 3.5 GiB) | Minutes of heavy I/O; transient pressure; swap refills over time | **Skip**: restarts in #1 release most container swap anyway (~3.3 GiB is held by containers) |
| 7 | Enable PSI: `sudo grubby --update-kernel=ALL --args=psi=1`, then reboot | Observability only | Needs a reboot | Pair with the 64 GB RAM upgrade shutdown |

Independent of these options, the `rhel_standard` resize (+2 GiB) fits now:
available would fall from about 7.6 GiB to about 5.6 GiB, above the 3 GiB margin.

## 2026-11-16 — Step 1: `rhel_standard` resize to 4 GiB (user-run)

The user skipped the `pre-resize` snapshot. They received the following commands
to run in their own terminal (`ssh -t diem@192.168.86.44`); the shutdown wait
self-terminates after 120 s, and `virsh destroy` is never used:

```bash
mkdir -p ~/aap-demo-bootstrap/xml-backups
virsh --readonly -c qemu:///system dumpxml --inactive aap-demo-rhel-standard \
  > ~/aap-demo-bootstrap/xml-backups/aap-demo-rhel-standard-2g-20261116.xml
sudo virsh shutdown aap-demo-rhel-standard
timeout 120 bash -c 'until sudo virsh domstate aap-demo-rhel-standard | grep -qx "shut off"; do sleep 3; done' \
  && echo SHUT_OFF || echo "NOT SHUT OFF AFTER 120s - STOP HERE AND TELL ME"
free -g | awk '/^Mem:/ {print "available GiB:", $7}'     # continue only if >= 7
sudo virsh setmaxmem aap-demo-rhel-standard 4G --config
sudo virsh setmem aap-demo-rhel-standard 4G --config
sudo virsh dominfo aap-demo-rhel-standard | grep -E 'memory|Autostart'
sudo virsh start aap-demo-rhel-standard
```

Status at the last read-only check: not yet run (domain running, 2 GiB; no
`xml-backups` directory; M5 available memory 7.3 GiB).

## 2026-11-16 — Step 2: draft installer re-run plan (NOT run; awaiting user review)

### Research (read-only, on M5)

Sources: the installer `README.md` (829 lines), `ansible.cfg`, `inventory-growth`
(variable **names** and nonsecret values only; secret values never read out),
the `ansible.containerized_installer` 2.7.0 collection's `playbooks/*.yml` and
role tasks, `podman volume` sizes, and PostgreSQL database sizes.

Findings:

- **Variables (README tables and role defaults):** `gateway_uwsgi_processes`,
  `controller_uwsgi_processes`, `eda_gunicorn_workers`, `hub_api_workers`;
  each defaults to `ansible_processor_vcpus * 2 + 1`.
  `container_pull_images` (default `true`) controls pulling newer images.
- **PostgreSQL is supported:** `postgresql_shared_buffers` and
  `postgresql_effective_cache_size` are README variables passed into the
  container as `POSTGRESQL_SHARED_BUFFERS` / `POSTGRESQL_EFFECTIVE_CACHE_SIZE`
  and rendered into `postgresql.conf`. When unset, `facts.yml` computes them from
  host memory (currently 3156 MB / 6313 MB).
- **Removed components:** the README does not describe removal. In the collection,
  every metrics/Lightspeed play in `install.yml` targets only its inventory
  group (`hosts: automationmetrics`, `hosts: ansiblelightspeed`), and gateway
  service-key registration runs only `when: groups.get('<group>') | length > 0`.
  With the groups removed, the installer simply **skips** them: it neither stops
  nor uninstalls anything. The exited containers, user unit files, volumes,
  `metrics_service` (15 MB) and `lightspeed` (10 MB) databases, and existing
  gateway registrations remain as they are now. `uninstall.yml` covers the
  whole platform (all groups); it is not a per-component uninstaller and must
  not be used here.
- **Preflight constraint:** `roles/preflight/tasks/automationmetrics.yml` fails if
  `[automationcontroller]` is present and `[automationmetrics]` is empty unless
  `automationmetrics_skip_install=true`. That flag is therefore required.
- **Metrics units are still `enabled`** (failed state). They would try to start at
  the next M5 reboot (for example the 64 GB upgrade) regardless of this re-run.
  `ansible-lightspeed.service` is already disabled.
- `ansible.cfg` defaults to `./inventory` (a different, older file from 2026-08-19);
  the deployment used `inventory-growth`, so `-i inventory-growth` must be explicit.
- `ansible_connection=local`; `sudo -n` requires a password, so installer runs use `-K`.
- **Security finding:** `inventory-growth` and `inventory` are mode `0644`
  (world-readable) and contain plaintext passwords.
- **Backup (`backup.yml`):** writes temporary archives to `~/aap/backups` on the
  host, fetches them to `$PWD/backups` (the installer directory when run from
  there; `backup_dir` overrides), then removes the temporary copies. Archives
  include PostgreSQL dumps per component, the Hub data volume (851 MiB), `~/aap/tls`,
  and Podman's secrets store. **They contain secrets** and must be kept private.
  Current data: databases about 120 MB total, Hub 851 MiB, `~/aap/lightspeed`
  13 MiB. Expected duration about 5–10 minutes (estimate, not measured).
  Metrics/Lightspeed backups dump their databases through the running
  `postgresql` container, so their stopped app containers should not block it.
- `restore.yml` restores the components in the given inventory from `./backups`.
- The original installation ran 2026-09-12 19:22–20:52 (90 min, including image pulls).

### Proposed procedure (for user review; do not run)

All commands are run by the user on M5 from
`~/ansible-automation-platform-containerized-setup-2.7-6`. Sudo prompts happen
only in the user's terminal. No command prints secret values.

**A. Pre-checks and baseline (read-only)**

```bash
cd ~/ansible-automation-platform-containerized-setup-2.7-6
free -h | tee ~/aap-tuning-before-free.txt
podman stats --no-stream --format "{{.Name}} {{.MemUsage}}" | sort -k2 -h | tee ~/aap-tuning-before-stats.txt
podman images --digests --format "{{.Repository}}:{{.Tag}} {{.Digest}}" | sort | tee ~/aap-tuning-before-images.txt
systemctl --user list-units --all --no-pager --plain 'automation-*' 'receptor*' 'redis*' 'postgresql*' 'ansiblemcp*' \
  | tee ~/aap-tuning-before-units.txt
df -h /home
# No Controller jobs running (Claude can check this with awx-manage, read-only)
```

**B. Protect and copy the inventory**

```bash
chmod 600 inventory-growth inventory
cp -p inventory-growth inventory-growth.pre-tuning-20261116
ls -l inventory-growth*
```

**C. Backup (installer playbook, before any edit, so metrics/Lightspeed are included)**

```bash
time ansible-playbook -i inventory-growth ansible.containerized_installer.backup -K
chmod 700 backups && ls -lh backups/
```

Proceed only if the backup succeeds and `backups/` lists the component tarballs.

**D. Edit the inventory (no secret values printed)**

```bash
# Remove both groups (header, host, trailing blank line) and their variables
sed -i -E '/^\[(automationmetrics|ansiblelightspeed)\]$/,/^$/d; /^(automationmetrics_|lightspeed_)[a-z_]*=/d' inventory-growth
cat -s inventory-growth > inventory-growth.tmp && mv inventory-growth.tmp inventory-growth && chmod 600 inventory-growth
cat >> inventory-growth <<'VARS'

# Memory tuning 2026-11-16: no image upgrades; metrics/Lightspeed not managed
container_pull_images=false
automationmetrics_skip_install=true
gateway_uwsgi_processes=5
controller_uwsgi_processes=5
eda_gunicorn_workers=4
hub_api_workers=3
postgresql_shared_buffers=1024MB
VARS
diff -u inventory-growth.pre-tuning-20261116 inventory-growth \
  | sed -E 's/^([-+ ][A-Za-z_]*(password|token|secret)[A-Za-z_]*=).*/\1<hidden>/'
ansible-inventory -i inventory-growth --graph      # groups only; never use --list here
```

Expected masked diff (line numbers approximate):

```diff
@@ [automationmetrics] / [ansiblelightspeed] groups
-[automationmetrics]
-rhel-m5.lan
-
-[ansiblelightspeed]
-rhel-m5.lan
-
@@ [all:vars]
-automationmetrics_pg_host=<unchanged value>
-automationmetrics_pg_password=<hidden>
-automationmetrics_controller_read_pg_host=<unchanged value>
-automationmetrics_controller_read_pg_password=<hidden>
-
-lightspeed_admin_password=<hidden>
-lightspeed_pg_host=<unchanged value>
-lightspeed_pg_password=<hidden>
 mcp_public_base_url=https://rhel-m5.lan
 routable_hostname=rhel-m5.lan
-lightspeed_chatbot_disable_https=true
+
+# Memory tuning 2026-11-16: no image upgrades; metrics/Lightspeed not managed
+container_pull_images=false
+automationmetrics_skip_install=true
+gateway_uwsgi_processes=5
+controller_uwsgi_processes=5
+eda_gunicorn_workers=4
+hub_api_workers=3
+postgresql_shared_buffers=1024MB
```

`postgresql_effective_cache_size` is a planner hint, not an allocation, so it
stays at its computed default. `[ansiblemcp]` and all other groups are unchanged.

**E. Install re-run**

```bash
time ansible-playbook -i inventory-growth ansible.containerized_installer.install -K
```

Expected duration about 20–40 minutes (estimate; images are already local and
pulling is disabled). Treat AAP (UI, API, jobs, EDA) as unavailable for the whole run.

**F. Post-checks**

```bash
systemctl --user list-units --all --no-pager --plain 'automation-*' 'receptor*' 'redis*' 'postgresql*' 'ansiblemcp*'
# Expected: every unit active except automation-metrics-* and ansible-lightspeed*,
# which stay in their earlier failed/inactive state.
podman images --digests --format "{{.Repository}}:{{.Tag}} {{.Digest}}" | sort \
  | diff ~/aap-tuning-before-images.txt -     # expect no output (no upgrade)
for n in automation-gateway automation-controller-web automation-eda-api automation-hub-api; do
  printf "%s: " $n; podman top $n comm | grep -cE "uwsgi|gunicorn|pulpcore-api"; done
# Expected 6 / 6 / 5 / 4 (workers + master)
podman exec postgresql psql -U postgres -Atc "SHOW shared_buffers"   # expect 1GB
podman stats --no-stream --format "{{.Name}} {{.MemUsage}}" | sort -k2 -h
free -h; diff ~/aap-tuning-before-free.txt <(free -h)
```

Claude then confirms read-only: license compliant (awx-manage), and, after
the user launches **Auto Lab | Scheduled audit and report**, the six expected
dispositions. Expected saving: about 9–11 GiB (24–26 fewer web processes in each
of the four services, at 94–133 MiB PSS each), plus release of most container swap.

**G. Rollback**

1. Preflight or early failure, with nothing restarted: `cp -p inventory-growth.pre-tuning-20261116 inventory-growth`.
2. Installer failure or unhealthy services after changes: restore only the tuning
   by deleting the appended block, then re-run step E. Restoring the full
   pre-tuning copy instead would make the installer redeploy and start metrics and
   Lightspeed (they are in that file), which differs from today's running state.
3. Data damage: restore from the backup with the pre-tuning inventory (it matches
   the backup's component set):
   `ansible-playbook -i inventory-growth.pre-tuning-20261116 ansible.containerized_installer.restore -K`
   from the installer directory (reads `./backups`).

**Optional, separate:** `systemctl --user disable automation-metrics-web.service
automation-metrics-scheduler.service automation-metrics-tasks.service` (no sudo) keeps the
metrics service from starting at the next M5 reboot.

## 2026-11-16 — Step 1 executed: resize done (user-run, ~18:16 CST)

The user ran the step 1 commands above in their terminal. Output (abridged):
XML backup `~/aap-demo-bootstrap/xml-backups/aap-demo-rhel-standard-2g-20261116.xml`
(6,864 bytes); clean shutdown printed `SHUT_OFF` within the 120-s limit;
available memory with the guest off was 9 GiB (≥ 7 required);
`dominfo` after `setmaxmem`/`setmem --config`: max and used memory 4,194,304 KiB,
autostart disabled; the domain started.

The user also ran `sudo dmidecode -t memory` (filtered): two 16 GiB DDR4-3200 SODIMMs
(`SKIHOTAR-16GB-3200`, non-ECC) at `Controller0-ChannelA-DIMM0` and
`Controller1-ChannelA-DIMM0`; maximum capacity reported 128 GiB. For the 64 GB
upgrade, plan on two 32 GiB DDR4-3200 SODIMMs replacing both modules (only two
populated locators were reported).

Verification from the Mac through Navigator (runtime image ID `d0ec1ac…`, local
SSH overlay; read-only):

```bash
ansible-navigator run playbooks/precheck_targets.yml --limit rhel_standard \
  -i inventories/lab/hosts.yml -i inventories/local/m5.yml --eei "$runtime_ee" --pp never --dc false
ansible-navigator exec --eei "$runtime_ee" --pp never --dc false \
  'ansible rhel_standard -i inventories/lab/hosts.yml -i inventories/local/m5.yml \
   -m ansible.builtin.setup -a "filter=ansible_memtotal_mb,ansible_swaptotal_mb,ansible_uptime_seconds"'
```

Pre-check: `ok=9 changed=0 unreachable=0 failed=0`. Guest `ansible_memtotal_mb`
3655 (4 GiB minus kernel reservations), no guest swap, uptime 202 s.
Next: the audit workflow must return the six expected dispositions before the
`cis-baseline` snapshot.

## 2026-11-16 — Installer walkthrough, step 1: baseline and vault prerequisites (read-only)

The user asked to vault the installer passwords and carry out the re-run plan,
with a step-by-step walkthrough. Read-only checks on M5:

- The installer README never mentions Ansible Vault. Vaulted variables are
  standard Ansible behavior (`ansible-core` 2.16.16 on M5), not an installer feature.
- Format check of the 16 credential variables in `inventory-growth` (printed
  only name and booleans: quoted / space / `#` / single-quote / non-empty; never values):
  all are unquoted, contain no spaces, `#` or single quotes, and are non-empty. They
  can be moved into YAML as single-quoted strings without any escaping.
- Controller had 0 running, pending, or waiting jobs.

## 2026-11-16 — Guest inventory cross-check (read-only)

```bash
virsh --readonly -c qemu:///system list --all
virsh --readonly -c qemu:///system dominfo <domain>      # max memory, autostart
virsh --readonly -c qemu:///system snapshot-list aap-demo-rhel-standard
cat ~/aap-demo-bootstrap/bundle/targets.tsv
ls ~/aap-demo-bootstrap/bundle/; grep -nE "mem|cpu" ~/aap-demo-bootstrap/bundle/settings.env
```

- Libvirt: `aap-demo-rhel-standard` running, 4 GiB; `aap-demo-rhel-exception`
  running, 2 GiB; both autostart disabled; no snapshots yet.
- `targets.tsv` (2026-10-23) lists exactly the two guests: inventory name, domain,
  MAC `52:54:00:a5:09:01` / `:02`, address `.101` / `.102`, `rhel9.8`. These match
  the lab inventory and `docs/managed-targets.md`.
- `settings.env` still sets `memory_mib=2048` and `vcpus=2` for every guest. The
  bootstrap preserves existing domains, so it does not shrink the resized guest,
  but a re-provisioned `rhel_standard` would come back at 2 GiB. A leftover Oracle
  `meta-data` file from the retired guest is still in the bundle (unused; not removed).

## 2026-11-16 — Post-resize audit (user-launched; verified read-only, ~18:29 CST)

The user launched **Auto Lab | Scheduled audit and report**. Read back with
`awx-manage shell` (status and artifact dispositions only):

| ID | Type | Name | Status |
| --- | --- | --- | --- |
| 115 | Workflow | Auto Lab \| Scheduled audit and report | successful |
| 116 | Job | Auto Lab \| Pre-check targets | successful |
| 117 | Job | Auto Lab \| Check policy | successful (EE 6, revision `d7d2d71`, 00:29:03–00:29:11 UTC) |
| 118 | Job | Auto Lab \| Report policy | successful |

Job 117 dispositions: `rhel_standard` snmp_service `pass`, snmp_community
`approved_deviation`, console_login_banner `pass`; `rhel_exception`
snmp_service `approved_deviation`, snmp_community `not_applicable`,
console_login_banner `approved_waiver`. All six match the documented demo with
`rhel_standard` at 4 GiB. The `cis-baseline` snapshot is cleared to proceed.

## 2026-11-16 — `cis-baseline` snapshot (user-run, 19:30 EST)

Command chain run by the user (each step gated with `&&`):

```bash
sudo -v && sudo virsh shutdown aap-demo-rhel-standard && \
timeout 120 bash -c 'until sudo virsh domstate aap-demo-rhel-standard | grep -qx "shut off"; do sleep 3; done' && \
echo SHUT_OFF && \
sudo virsh snapshot-create-as aap-demo-rhel-standard cis-baseline \
  --description "CIS starting point: 4 GiB, SNMP demo verified (workflow 115)" \
  --diskspec vda,snapshot=internal --diskspec sda,snapshot=no --atomic && \
sudo virsh snapshot-list aap-demo-rhel-standard --details && \
sudo virsh start aap-demo-rhel-standard || echo "STOPPED - paste me the output above"
```

Result: `SHUT_OFF`, then `Domain snapshot cis-baseline created`. The chain then
stopped at `snapshot-list --details`, an option that does not exist in this virsh
(an error in the supplied command, not a libvirt failure), so the guest was
left shut off and was not started by the chain.

Read-only verification (`virsh --readonly`: `domstate`, `snapshot-list`,
`snapshot-info`, `snapshot-dumpxml`): domain `shut off`; snapshot `cis-baseline`
created 2026-11-16 19:30:39 -0500, state `shutoff`, location `internal`, current,
no parent or children; `vda` internal, `sda` (seed ISO) excluded, memory state not
saved; the stored domain definition has 4,194,304 KiB memory.

Correct follow-up commands: `sudo virsh snapshot-list aap-demo-rhel-standard`,
`sudo virsh snapshot-info aap-demo-rhel-standard cis-baseline`.
Revert (guest shut off first): `sudo virsh snapshot-revert aap-demo-rhel-standard cis-baseline`.
Delete: `sudo virsh snapshot-delete aap-demo-rhel-standard cis-baseline`.
Next: user starts the guest with `sudo virsh start aap-demo-rhel-standard`.

## 2026-11-16 — Guest restarted after snapshot (user-run)

The user ran `sudo virsh start aap-demo-rhel-standard`. Verified: `domstate`
running; Navigator pre-check against `rhel_standard`: `ok=9 changed=0 failed=0`.

## 2026-11-16 — Installer walkthrough, step 2: protect and copy the inventory (M5 change, user-approved)

Run by Claude over SSH, in `~/ansible-automation-platform-containerized-setup-2.7-6`;
no file contents were displayed:

```bash
stat -c "%a %U:%G %s bytes %n" inventory-growth inventory
chmod 600 inventory-growth inventory
cp -p --no-clobber inventory-growth inventory-growth.pre-tuning-20261116
stat -c "%a %U:%G %s bytes %n" inventory-growth inventory inventory-growth.pre-tuning-20261116
cmp -s inventory-growth inventory-growth.pre-tuning-20261116
sha256sum inventory-growth inventory-growth.pre-tuning-20261116 | cut -c1-16
```

| File | Before | After |
| --- | --- | --- |
| `inventory-growth` (1,218 bytes) | `0644` | `0600` |
| `inventory` (3,662 bytes, older unused file) | `0644` | `0600` |
| `inventory-growth.pre-tuning-20261116` | — | `0600`, byte-identical (`cmp`), SHA-256 prefix `51a9a37f4171dc41` for both |

The rollback copy still contains plaintext credentials (by design, until the
vault step is verified) and is now readable only by `diem`.

## 2026-11-16 — Installer walkthrough, step 3: backup (user-run, 19:33–19:34 EST)

```bash
cd ~/ansible-automation-platform-containerized-setup-2.7-6
time ansible-playbook -i inventory-growth ansible.containerized_installer.backup -K && \
chmod 700 backups && ls -lh backups/
```

Result: `localhost ok=42 changed=1 failed=0`; `rhel-m5.lan ok=60 changed=32 failed=0`;
`real 1m6.6s`. The output contained only deprecation warnings (`Conditional result ... was of
type 'int'`) and host-pattern warnings for the absent `execution_nodes`/`redis` groups.
`backups/` (mode `0700`) holds 857 MB in ten archives: hub 844 MB; controller
2.7 MB; eda 1.6 MB; automationmetrics 1.5 MB; gateway 1.4 MB; lightspeed, mcp,
postgresql, receptor, redis 1.3 MB each. The archives include secrets (Podman secret
store, TLS) and stay on M5.

Verification by Claude (read-only): `gzip -t` passed for all ten archives.

**Side effect found:** the backup's `Online postgresql container image workflow`
task reported `changed`. Because `container_pull_images` defaults to `true`,
the backup pulled a newer `registry.redhat.io/rhel9/postgresql-15:latest`:

| Image ID | Tag | Build date | Release label | In use |
| --- | --- | --- | --- | --- |
| `f855c6be0942` | now untagged (`<none>`) | 2026-09-02 | 1788330321 | running `postgresql` container (PostgreSQL 15.18) |
| `4268eb691da0` | `postgresql-15:latest` | 2026-11-12 | 1794520203 | not yet used by a running service |

The running database is unchanged. However, an install re-run recreates the
`postgresql` container from the local `:latest` tag, so even with
`container_pull_images=false` it would move PostgreSQL to the November image
(same major version 15; patch level not established). Decision requested from the user
before step 4. Commands: `gzip -t`, `stat`, `podman images`, `podman inspect`,
`podman image inspect` (labels), `podman exec postgresql postgres --version`,
and `grep` of `aap_install.log`.

## 2026-11-16 — PostgreSQL image tag restored (user chose option 1; Claude ran it)

```bash
podman tag 4268eb691da0 registry.redhat.io/rhel9/postgresql-15:pulled-20261116
podman tag f855c6be0942 registry.redhat.io/rhel9/postgresql-15:latest
podman image inspect registry.redhat.io/rhel9/postgresql-15:latest --format "{{.Id}}"
podman inspect -f "{{.Image}}" postgresql
```

`:latest` again resolves to `f855c6be0942…` (2026-09-02), the same image ID as the
running `postgresql` container. The November image is retained as
`postgresql-15:pulled-20261116`. No container was restarted.

## 2026-11-16 — Pre-tuning baseline captured (read-only measurements, ~19:50 EST)

Saved on M5 as `~/aap-tuning-before-{free,stats,images,units}.txt` (mode `0600`)
using `free -h`, `podman stats --no-stream`, `podman images --digests` (18 lines),
and `systemctl --user list-units` (26 units). At capture: 7.8 GiB available,
4.0 GiB swap used. All 23 core units active/running; `ansible-lightspeed`,
`automation-metrics-scheduler`, and `automation-metrics-web` failed;
`automation-metrics-tasks` inactive.

## 2026-11-16 — Installer walkthrough, step 4 preparation: vault check playbook

Claude wrote `~/aap-vault-check.yml` on M5 (mode `0600`, no secrets). It loads
the vault file into a separate `vaulted` namespace (`no_log`), prints only
`<name>: MATCH|MISMATCH` per variable compared with the inventory given by `-i`,
asserts 16 string credentials that all exist in that inventory, and fails on
any mismatch without printing values. `ansible-playbook --syntax-check` passed
(host `ansible-core` 2.16.16; this host-side helper is not repository automation).

## 2026-11-16 — Installer walkthrough, step 4a–4c: vault created; first check failed (helper bug)

The user ran 4a (16 credential lines written as single-quoted YAML under `umask 077`),
4b (`ansible-vault encrypt ... --output vault-aap.yml && shred -u vault-aap.yml.plain`),
and 4c (`ansible-playbook -i inventory-growth.pre-tuning-20261116 ~/aap-vault-check.yml --ask-vault-pass`).
Read-only confirmation by Claude: `vault-aap.yml` exists, mode `0600`, 2,558 bytes, header
`$ANSIBLE_VAULT;1.1;AES256`; no `.plain` file remains; `inventory-growth` still has its
16 credential lines (removal is step 4d).

4c failed at the report task with `'ansible' is undefined`. Cause (Claude's error):
the helper had been written through a single-quoted SSH command, which stripped the
single quotes from its Jinja expressions (for example `lookup(ansible.builtin.vars, ...)`).
`--syntax-check` does not evaluate Jinja, so it did not catch this. No values were printed
and nothing was changed.

Fix: the playbook was rewritten as a local file and first tested in the runtime EE
(image ID `d0ec1ac…`, `ansible-core` 2.16.19) with dummy, non-secret fixtures in the
session scratchpad. (A first fixture attempt was itself wrong: zsh does not word-split
`$names`, so it produced an empty vault; rebuilt with bash.) Results:

| Test | Result |
| --- | --- |
| 16 matching dummy credentials | 16 × `MATCH`, `ok=4 failed=0` |
| `hub_pg_password` changed in the inventory | `hub_pg_password: MISMATCH`, final assert `failed=1` |
| Dummy values in output of both runs | 0 occurrences |

The tested file was copied with `scp` to `~/aap-vault-check.yml` (mode `0600`).
SHA-256 prefix `2ce4a21ab79be4a4` matches on the Mac and M5. Dummy fixtures were deleted.

## 2026-11-16 — Installer walkthrough, step 4c re-run and 4d: credentials moved to vault

4c re-run by the user with the fixed helper:
`ansible-playbook -i inventory-growth.pre-tuning-20261116 ~/aap-vault-check.yml --ask-vault-pass`.
All 16 reported `MATCH`; assertion "16 vaulted string credentials, all present in the
inventory" passed; per-variable equality assertions passed; `ok=4 changed=0 failed=0`.
Vaulted variables: `postgresql_admin_username`, `postgresql_admin_password`,
`registry_username`, `registry_password`, `gateway_admin_password`, `gateway_pg_password`,
`controller_admin_password`, `controller_pg_password`, `hub_admin_password`, `hub_pg_password`,
`eda_admin_password`, `eda_pg_password`, `automationmetrics_pg_password`,
`automationmetrics_controller_read_pg_password`, `lightspeed_admin_password`, `lightspeed_pg_password`.

4d run by Claude over SSH (no values displayed):

```bash
P="^[a-z_]*(password|username)[a-z_]*="
sed -i -E "/$P/d" inventory-growth
sed -i -E "/$P/d" inventory-growth.pre-tuning-20261116
grep -cE "$P" <file>; stat -c %a <file>
awk -F= '/^[A-Za-z_][A-Za-z0-9_]*=/{print $1}' inventory-growth    # names only
grep -ciE "pass|secret|token" inventory-growth inventory-growth.pre-tuning-20261116
```

Both files went from 65 to 49 lines, with 16 credential lines removed, 0 remaining, mode
`0600` kept, and 0 lines matching `pass|secret|token`. Remaining variable names in
`inventory-growth`: `ansible_connection`, `redis_mode`, `gateway_pg_host`,
`controller_pg_host`, `controller_percent_memory_capacity`, `hub_pg_host`,
`hub_seed_collections`, `eda_pg_host`, `automationmetrics_pg_host`,
`automationmetrics_controller_read_pg_host`, `lightspeed_pg_host`,
`mcp_public_base_url`, `routable_hostname`, `lightspeed_chatbot_disable_https`.

From here on, every installer run (install, backup, restore) needs
`-e @vault-aap.yml --ask-vault-pass`. The rollback copy now also depends on the vault
(it still lists the metrics and Lightspeed groups, whose credentials are in the vault).
The older, unused `inventory` file (2026-08-19, mode `0600`) still contains plaintext
credentials; not changed, pending the user's decision.

## 2026-11-16 — Installer walkthrough, step 4 verification and step 5: tuning edit

User check (names only):
`ansible -i inventory-growth rhel-m5.lan -e @vault-aap.yml --ask-vault-pass -m ansible.builtin.debug -a "msg={{ query('ansible.builtin.varnames', '_(password|username)$') | sort }}"`
returned exactly the 16 vaulted names.

Step 5, run by Claude as a script piped to `ssh ... 'bash -s'` (avoiding inline quoting).
The script refuses to run if the file was already edited or still contains credentials:

```bash
sed -i -E '/^\[(automationmetrics|ansiblelightspeed)\]$/,/^$/d; /^(automationmetrics_|lightspeed_)[a-z_]*=/d' inventory-growth
cat -s inventory-growth > inventory-growth.tmp && mv inventory-growth.tmp inventory-growth
# appended block:
container_pull_images=false
automationmetrics_skip_install=true
gateway_uwsgi_processes=5
controller_uwsgi_processes=5
eda_gunicorn_workers=4
hub_api_workers=3
postgresql_shared_buffers=1024MB
```

Result: `inventory-growth` mode `0600`, 753 bytes. `diff -u` against the rollback copy
shows only the removal of the `[automationmetrics]` and `[ansiblelightspeed]` groups,
`automationmetrics_pg_host`, `automationmetrics_controller_read_pg_host`,
`lightspeed_pg_host`, and `lightspeed_chatbot_disable_https`, collapsed blank lines, and
the appended block. `ansible-inventory --graph`: `automationgateway`,
`automationcontroller`, `automationhub`, `automationeda`, `ansiblemcp`, `database`,
each with `rhel-m5.lan`.

The installer's preflight (`roles/preflight/tasks/database.yml`) requires
`postgresql_shared_buffers` to match `^\d+MB$`; `1024MB` complies (`1GB` would fail).
Controller had 0 running, pending, or waiting jobs before step 6.

## 2026-11-16 — Pre-run check: every container's image vs. its current tag (read-only)

Prompted by the user: earlier, only PostgreSQL had been compared. For every running
container, and for the four stopped metrics/Lightspeed containers, the running image
ID (`podman inspect -f {{.Image}}`) was compared with the ID the container's tag
resolves to now (`podman image inspect <ImageName>`).

Result: all 22 running containers match their tags (`mcp-server`, `controller`,
`eda-controller`, `eda-controller-ui`, `gateway`, `gateway-proxy`, `hub`, `hub-web`,
`receptor`, `redis-6`, and `postgresql-15` → `f855c6be0942`). The stopped
`metrics-service` and `lightspeed` containers also match their tags. There are no
untagged images. The only image created in the last 30 days is the retained
`postgresql-15:pulled-20261116`. With `container_pull_images=false`, the re-run should
recreate every service from the image it runs today.

Clarification recorded for the user: the installer README does not describe what happens
to components removed from the inventory. The "skipped, not uninstalled" conclusion
comes from reading the installer collection (`install.yml` play targets,
`automationgateway/tasks/postinstall.yml` group conditions, the preflight
`automationmetrics.yml` assertion, and the whole-platform scope of `uninstall.yml`), not
from documentation. It has not been observed in a run yet; step 7 post-checks will confirm it.

## 2026-11-16 — What the re-run does to metrics/Lightspeed (code trace, read-only)

The user asked for the exact effect on containers, user units, databases, and images.
The installer README does not cover this; the answer below comes from tracing
`ansible.containerized_installer` 2.7.0. The install plays run on `rhel-m5.lan` through
the `common`, `postgresql`, `redis`, `automationgateway`, `receptor`,
`automationcontroller`, `automationeda`, `automationhub`, and `ansiblemcp` roles. The
`automationmetrics` and `ansiblelightspeed` roles are only called from plays targeting
their own (now removed) groups.

Commands: `grep` of `playbooks/install.yml` plays and roles; `grep` of shared roles for
metrics/Lightspeed references and for `state: absent`, prune, and image/database removal
(excluding uninstall/backup/restore files); reading `common/tasks/main.yml`,
`common/tasks/images.yml`, `common/tasks/postgresql.yml`,
`automationgateway/templates/proxy.yml.j2`, `automationgateway/tasks/postinstall.yml`;
read-only `podman exec automation-gateway aap-gateway-manage list_services`.

| Item | Effect of the re-run | Evidence |
| --- | --- | --- |
| Containers (`automation-metrics-{web,tasks,scheduler}`, `ansible-lightspeed*`) | Nothing: left in their current exited state | Only their own roles manage them; not run |
| User systemd units | Nothing: files stay; metrics units remain enabled/failed, Lightspeed disabled/failed | No shared-role task references them |
| Databases `metrics_service`, `lightspeed` and their roles | Nothing: kept | Created only by their own roles' `postgresql.yml`; `postgresql` role has no drop/absent task |
| Images `metrics-service-rhel9`, `lightspeed-rhel9` | Nothing: kept, not pulled | Image list adds them only when the host is in their group; `force: container_pull_images` (false) pulls only missing images; the only `state: absent` image tasks remove temporary bundle directories |
| **Gateway service nodes** `Node metrics - rhel-m5.lan`, `Node lightspeed - rhel-m5.lan` | **Removed** | `postinstall.yml` lists current nodes and runs `ansible.platform.service_node ... state: absent` for any node not in the rendered `proxy.yml.j2`, which omits both when their groups are absent |
| Gateway service types, clusters `metrics`/`lightspeed`, services, routes | Nothing: left in place (clusters become node-less) | Only create/update tasks loop over the rendered lists; no removal task for them |

Currently registered Gateway nodes (before the re-run): gateway, controller, hub, eda,
metrics, and lightspeed, each `rhel-m5.lan`.

This corrects the earlier worklog statement that Gateway registrations "remain as they
are": the two service nodes will be deleted. Reversal: add the groups back and re-run
the installer (which would also redeploy and start both services), or restore the gateway
from the 19:34 backup. Awaiting the user's decision before step 6.

## 2026-11-16 — Installer walkthrough, step 6: re-run failed at PostgreSQL start (user-run, ~20:18–20:19 EST)

```bash
time ansible-playbook -i inventory-growth ansible.containerized_installer.install \
  -e @vault-aap.yml --ask-vault-pass -K
```

Result: `localhost ok=32 failed=0`; `rhel-m5.lan ok=118 changed=8 failed=1`; `real 1m4.3s`.
Preflight passed, including the `postgresql_shared_buffers` format check; the Lightspeed and
metrics checks and plays were skipped (group-pattern warnings for `ansiblelightspeed` and
`automationmetrics`). Image pulls all reported `ok` (none changed). The run failed at
`postgresql : Manage postgresql container via systemd` with "Unable to start service
postgresql.service ... did not take the steps required by its unit configuration".
Gateway, Controller, EDA, Hub, and MCP plays were never reached.

Read-only diagnosis by Claude (`systemctl --user status/show`, `podman ps/inspect/logs`,
`journalctl _SYSTEMD_USER_UNIT=postgresql.service`, `journalctl` user-manager lines; the
user journal itself is not persistent):

1. 20:19:21: the installer's container update (new `POSTGRESQL_SHARED_BUFFERS`) asked the old
   PostgreSQL to stop. It received a *smart* shutdown, which waits for client sessions; the
   still-running AAP services kept reconnecting ("the database system is shutting down").
2. 20:19:31: the old container was killed (exit 137); the unit failed and systemd's
   `Restart=on-failure` started a restart while podman was replacing the container
   ("no container with name or ID postgresql found", missing old `conmon.pid`).
3. 20:19:32: the installer's own `systemd state=started` call overlapped that restart. The restart
   ended `Failed with result 'protocol'` at 20:19:42 (podman also logged SIGTERM → SIGKILL after
   10 s), and that failure is what the installer reported.
4. 20:19:42: systemd's second automatic restart (`NRestarts=2`) started the new container
   successfully. PostgreSQL logged "not properly shut down; automatic recovery", redo finished
   normally (the end-of-WAL "invalid record length" is expected), and the server accepted
   connections at 20:19:43.

State at 20:27–20:30 EST (read-only):

- `postgresql` running since 20:19:42 on image `f855c6be0942` (PostgreSQL 15.18, unchanged),
  `POSTGRESQL_SHARED_BUFFERS=1024MB`, `SHOW shared_buffers` = `1GB`, `max_connections` 1024,
  `effective_cache_size` 6313MB (computed).
- All seven databases present: awx 40 MB, eda 13 MB, gateway 14 MB, lightspeed 10 MB,
  metrics_service 15 MB, postgres 7.5 MB, pulp 24 MB.
- Every other AAP user unit active/running (unchanged, still at old worker counts); only the
  pre-existing metrics units are failed/inactive.
- Controller reads its license from the database (`compliant True`, `expired False`); 0 running jobs.
  Gateway `list_services` still shows 6 nodes, so node removal has not happened yet.
- `free -h`: 6.7 GiB available.

Assessment: a transient restart race during container replacement, not a configuration or
data problem. The PostgreSQL container now matches the desired configuration, so a re-run
should not recreate it again. The rollback copy and the 19:34 backup remain available.
Awaiting the user's decision.

## 2026-11-16 — Step 6, second run: failed at Gateway start, same race (user-run, ~20:30–20:31 EST)

Same install command. Result: `rhel-m5.lan ok=288 changed=16 failed=1`, `real 1m20.9s`.
This run passed PostgreSQL (no container replacement) and failed at
`automationgateway : Manage automation gateway containers via systemd` for
`automation-gateway.service` ("did not take the steps required by its unit configuration");
`automation-gateway-proxy.service` reported `ok`.

Read-only diagnosis (system journal, `systemctl --user show`, `podman ps`, the unit's `PIDFile`):
the same pattern as PostgreSQL. When the installer replaces a container, the old unit's process
exits and systemd's `Restart=on-failure` restarts the *old* unit definition. That restart fails
("no container with name or ID ... found", "Can't open PID file .../<old-id>/userdata/conmon.pid",
`Failed with result 'protocol'`), and it overlaps the installer's own `systemd state=started` call,
which then reports failure. Podman also had to SIGKILL the old `automation-gateway` after 10 s.
Self-recovery: `automation-gateway` active at 20:31:20 after 2 automatic restarts;
`automation-gateway-proxy` active at about 20:32:35 after 3 restarts (it waited out the 90-s start
timeout on the old PID file, then started with the regenerated unit, whose `PIDFile` now
references the new container `3c8dbf39fc22`).

This is a generic interaction between the installer's container replacement and the generated
`Restart=on-failure` units on this host (podman 5.8.2, RHEL 10.2), not specific to PostgreSQL.
The earlier assessment that "none of them waits on clients the way PostgreSQL did" was wrong;
the trigger is container replacement itself.

State at 20:33 EST (read-only): `automation-gateway` 6 uwsgi processes (5 workers + master,
new setting applied); Controller web, EDA API, Hub API still 30 each (not reached). Gateway
service nodes are still all 6 (the post-install node cleanup has not run). All core units
active/running; only the pre-existing metrics units are failed/inactive. Available memory 9.0 GiB
(was 6.7 GiB before this run).

## 2026-11-16 — Step 6, third run: success (user-run, ~20:33–20:40 EST)

Same install command. Result: `localhost ok=32 changed=0 failed=0`;
`rhel-m5.lan ok=677 changed=49 unreachable=0 failed=0 rescued=0 ignored=0`; `real 7m19.4s`.
A scan of this run's portion of `aap_install.log` for `fatal:`, `failed:`, `...ignoring`, `FAILED`,
and `ERROR` found nothing besides the recap. Controller, EDA, and Hub did not hit the restart race
on this run.

## 2026-11-16 — Step 7: post-checks (read-only, ~20:53 EST)

Commands: `systemctl --user list-units/show` diffed against `~/aap-tuning-before-units.txt`;
`podman images --digests` diffed against `~/aap-tuning-before-images.txt`; per-container
image ID vs. tag ID; `podman top <c> comm` worker counts; `psql SHOW shared_buffers`,
`postgres --version`, and database sizes; `aap-gateway-manage list_services`; `podman ps -a`
for the metrics/Lightspeed containers; `free -h`, `vmstat -w 5 3`, `podman stats`;
`awx-manage` license read; CA-verified `curl --cacert ~/aap/tls/ca.cert https://rhel-m5.lan/api/gateway/v1/ping/`.

| Check | Result |
| --- | --- |
| User units | Identical to baseline: all core units active/running; `ansible-lightspeed` and two metrics units failed and one inactive, as before. Only `postgresql.service` shows `NRestarts=2` (from run 1) |
| Images | `podman images --digests` identical to baseline; all 22 running containers match their tags (no upgrade) |
| Workers (incl. master) | Gateway 6, Controller web 6, EDA API 5, Hub API 4 (targets 5/5/4/3 workers) |
| PostgreSQL | `shared_buffers` 1GB; PostgreSQL 15.18; all 7 databases present (awx 40 MB, eda 13, gateway 14, lightspeed 10, metrics_service 15, postgres 7.5, pulp 24) |
| Gateway services | Nodes for gateway, controller, hub, eda; `metrics` and `lightspeed` clusters remain **without nodes** (as predicted by the code trace) |
| Metrics/Lightspeed leftovers | Containers still exited (unchanged), images retained, databases retained |
| Gateway API | HTTP 200 on `/api/gateway/v1/ping/` with CA verification |
| License | Developer Subscription for Individuals, compliant, not expired; 0 running jobs |

Memory, before (19:50, baseline file) → after (20:53):

| Measure | Before | After |
| --- | --- | --- |
| `free` available | 7.8 GiB | **17 GiB** (+9.2 GiB) |
| Used | 22 GiB | 12 GiB |
| Swap used | 4.0 GiB | 237 MiB |
| `automation-controller-web` | 4.17 GB | 1.08 GB |
| `automation-eda-api` | 4.15 GB | 0.65 GB |
| `automation-hub-api` | 4.11 GB | 0.43 GB |
| `automation-gateway` | 3.34 GB | 0.78 GB |

`vmstat` after: swap-in/out 0, CPU 99 % idle. The 9.2 GiB gain matches the 9–11 GiB estimate;
restarting the services also released most of the stale swap without a `swapoff` cycle.
Remaining post-check: the audit workflow's six dispositions (needs a launch by the user).

## 2026-11-16 — Metrics units disabled (user-run, ~20:55 EST)

```bash
systemctl --user disable automation-metrics-web.service automation-metrics-scheduler.service automation-metrics-tasks.service
```

Output: removed the three `default.target.wants` links. They will no longer start at boot;
containers, unit files, images, and the `metrics_service` database are untouched.

## 2026-11-16 — Old `inventory` file deleted (user-run)

The user ran `rm -i inventory` in the installer directory (the unused 2026-08-19 file with
plaintext credentials). `ls` confirmed it is gone; `inventory-growth` (mode `0600`, 753 bytes)
remains. Read-only follow-up: no remaining file in the installer directory has
`*password*=`/`*username*=` lines. `ansible.cfg` still sets `inventory = ./inventory`, which
now points to a missing file; every installer command must pass `-i inventory-growth`
explicitly (as all of today's commands did).
The scan also matched the installer's own `README.md` (unmodified since the 2026-08-19
extraction, 74,736 bytes): lines 584–585 are `automationmetrics_*_password=` examples in its
metrics-service section. Checked without printing values: both are 14–16-character
placeholder-style strings from vendor documentation, not deployment credentials.

## 2026-11-17 — Post-tuning audit and snapshot check (read-only, ~17:58 CST)

The user launched **Auto Lab | Scheduled audit and report**. Read back with `awx-manage shell`:
workflow 120 successful (23:58:32–23:58:50 UTC), with pre-check 121, check 122, and report 123
all successful; job 122 used EE 6 at revision `d7d2d71`. Dispositions: `rhel_standard`
snmp_service `pass`, snmp_community `approved_deviation`, console_login_banner `pass`;
`rhel_exception` snmp_service `approved_deviation`, snmp_community `not_applicable`,
console_login_banner `approved_waiver`. All six as expected, so jobs run end to end on the
tuned platform. (Job 119 is Controller's routine activity-stream cleanup.)

`virsh --readonly`: both guests running; `cis-baseline` present on `aap-demo-rhel-standard`
(internal, `shutoff` state, current, created 2026-11-16 19:30:39 -0500); max memory 4 GiB,
autostart disabled. `free -h`: 17 GiB available, 235 MiB swap used.

## 2026-11-17 — Documentation (Mac, branch `ops/m5-tuning`)

Updated `.codex/skills/server-info/references/m5.md`: dated capacity table (September, before
tuning, after tuning), memory hardware, PSI note, November platform state (subscription,
installer inventory and vault, worker/PostgreSQL tuning, metrics/Lightspeed handling, image-tag
restore, installer restart race, backup location), current guests, revised open decisions. The
reference remains a draft pending user review. Updated `docs/managed-targets.md` with the
guest RAM/MAC table, the resize procedure, the `cis-baseline` snapshot with revert/delete
commands, and the bootstrap `memory_mib` caveat. Added this work log. Committed locally only;
the user reviews and pushes. No automation, inventory, or Controller configuration changed in
the repository, so no Navigator run applies; structure, relative links, whitespace, and secret
scans were checked.

## 2026-12-04 — CIS use case: discovery (read-only, ~08:30–08:50 CST)

Branch: `main` fast-forwarded locally to `ops/m5-tuning` (`d592552`, not pushed); work
continues on `boh/cis-compliance` from that commit.

### M5 host and guests (read-only)

Commands, via `ssh diem@192.168.86.44`:

```bash
hostname; uptime; whoami
free -h; df -h / /var /home; podman system df
V="virsh --readonly --connect qemu:///system"
$V list --all
$V dominfo <domain>; $V domblklist <domain> --details; $V domblkinfo <domain> <path> --human
$V snapshot-list <domain> [--tree]
podman exec automation-controller-task awx-manage check_license
podman exec -i automation-controller-task awx-manage shell   # get_license() fields only
podman exec -i automation-controller-task awx-manage shell   # JobHostSummary for rhel_standard after the snapshot
```

| Item | Observation |
| --- | --- |
| RAM / swap | 30 GiB total, 16 GiB available; swap 15 GiB, 0 used |
| Disk | `/` (includes `/var`) 61 GiB free; `/home` 811 GiB free |
| Podman (`diem`) | 18 images 18.2 GB (5.7 GB reclaimable), 22/29 containers running |
| Guests | `aap-demo-rhel-standard` 2 vCPU / 4 GiB, disk 8.8 GiB used; `aap-demo-rhel-exception` 2 vCPU / 2 GiB, 5.8 GiB used; both running |
| Snapshots | `cis-baseline` on `aap-demo-rhel-standard` (2026-11-16 19:30:39 -0500, shutoff); none on `rhel_exception` |
| AAP license | enterprise, compliant, not expired, valid until 2027-02-03 23:59 EST (the user's "expired Nov 8" note was stale) |

Controller jobs that touched `rhel_standard` after the snapshot (2026-11-17 00:30 UTC):
15 host summaries, jobs 121–181 (pre-check, check policy, Lightspeed registration,
security facts/report, CMDB sync/report). None failed on the guest except two
`Security facts to CMDB` attempts (165, 169) that were retried successfully.

### `rhel_standard` drift since `cis-baseline` (read-only)

Command, via `ssh -J diem@192.168.86.44 aapdemo@192.168.122.101` with the pinned
guest known-hosts file: `uptime -s`, `rpm -qa` by install time, `ls -l` on
subscription/insights files, `find /etc -newermt "2026-11-17 00:31 UTC"`,
`systemctl is-active auto-lab-reports`, `rpm -q` for OpenSCAP packages, `free -h`.

- No RPMs installed since the snapshot. `scap-security-guide`, `openscap-scanner`,
  and `openscap-utils` are not installed. RHEL 9.8; 3.6 GiB visible, 3.1 GiB available.
- Changed since the snapshot: Lightspeed/insights registration and tags
  (2026-11-17), `auto-lab-reports.service` (the `security_dashboard` report viewer,
  `python3 -m http.server 8080`, active, 2026-11-19), RHSM facts and an
  entitlement certificate, and boot-time rewrites (`tuned`, `resolv.conf`) after a
  2026-11-24 reboot. Reverting to `cis-baseline` would undo the Veolia changes.

### Mac research (no M5 involvement)

- `ansible-tmm/solution-guides` at `b77de26` contains only the guide Markdown; the
  `profiles/` code it describes is not public. Decision (user): build Layer 1 from the
  guide's documented design using public Red Hat content.
- CentOS Stream 9 container: `scap-security-guide-0.1.82-1.el9`, `openscap-utils` /
  `openscap-scanner 1.3.16-1.el9`. `autotailor` supports `-j/--json-tailoring`.
- SSG CIS playbooks: `rhel9-playbook-cis.yml` (L2 Server, 401 selected rules) and
  `rhel9-playbook-cis_server_l1.yml` (295). Rule IDs are task tags (e.g.
  `sshd_set_keepalive`, `accounts_tmout`, `banner_etc_issue_cis`); `partition_for_*`
  rules have no Ansible tasks. Modules used beyond `ansible.builtin`:
  `ansible.posix.sysctl`, `ansible.posix.mount`, `community.general.ini_file`.

## 2026-12-04 — CIS use case: build and validation (Mac, ~09:00–10:30 CST)

User decisions this session: Layer 1 built by us from public Red Hat content (guide code
not public), `autolab.*` namespace, one `compliance-cis-rhel9` EE, autotailor JSON
tailoring, API launch through a dedicated execute-only user, AAP tokens only in
empty-secret credentials, lockout guard, `cis-baseline-2026-12` snapshot before the
first remediation. Recorded in `docs/use-cases/cis-openscap-l2.md`.

### M5 / guest (read-only)

Via `ssh -J diem@192.168.86.44 aapdemo@192.168.122.101` (pinned known-hosts):
`id`, `getent passwd aapdemo`, `sudo -n true`, `sudo -n chage -l aapdemo`, sudoers.d
entries, authorized key types, `systemctl is-active firewalld nftables`, `getenforce`,
`update-crypto-policies --show`, `sudo -n authselect current`, `login.defs` UID/password
lines, `sudo -n sshd -T` (selected keys). Result: `aapdemo` UID 1000, ed25519 keys,
`NOPASSWD:ALL`, password never expires, firewalld and nftables inactive, SELinux
enforcing, crypto policy DEFAULT, no authselect profile, `PasswordAuthentication no`.

Via `ssh diem@192.168.86.44` and `podman exec … awx-manage shell` (read-only queries):
the "Red Hat Ansible Automation Platform" credential type's injectors, and the names of
existing execution environments, projects and job templates. Finding: the live
`Auto Lab | Policy Demo` project runs `a2a328b` (`servicenow-cmdb`), while
`controller/demo.yml` pins `225a3c5`; rerunning `configure_controller.yml` would move it,
so CIS objects use a separate playbook, project and inventory.

No changes on M5, the guests, or Controller.

### Mac

- Research in a CentOS Stream 9 container: SSG 0.1.82 variables, rule tags, banner rule
  behaviour (`cis_banner_text` is remediation-only), `autotailor -j` output, and that
  autotailor silently accepts an unknown base profile (checked in code instead).
- `ansible/product-demos` cloned to the session scratchpad (commit `90dea07`) for the
  comparison table; the four RedHatOfficial lockout variables do not appear in it.
- Commits on `boh/cis-compliance` (local only, not pushed): spec and log, Layer 1,
  exception-model generalization, Layer 2, lint fixes and fixture test, Controller config,
  docs.
- Validation through Navigator: yamllint and ansible-lint (production) pass; unit tests
  18 + 13 pass; all playbooks syntax-check; existing SNMP/banner tests pass;
  `tests/cis_workflow.yml` passes. Not yet: the compliance EE, any scan, Controller.

## 2026-12-04 — CIS use case: lockout and SELinux checks (read-only, ~10:22 CST)

Via `ssh -J diem@192.168.86.44 aapdemo@192.168.122.101`: `getenforce`, `sestatus`,
`sudo -n chage -l aapdemo`, `systemctl is-active auto-lab-reports`, `sudo -n semanage
port -l | grep -w 8080`, `sudo -n ausearch -m AVC -ts this-week` (count only), `ss -ltnp`,
`curl http://127.0.0.1:8080/`, `ps -o label= -p <viewer pid>`, `ls -dZ` on the reports dir.

- SELinux Enforcing, config enforcing, policy targeted.
- `aapdemo`: last change 2026-09-17, max 99999, min 0, never expires.
- Report viewer active, listening on 0.0.0.0:8080, HTTP 200 locally, process label
  `unconfined_service_t`; 8080 is `http_cache_port_t`; 0 AVC records this week.

Decision (user): `accounts_password_set_min_life_existing` joins the always-skip guard.
Branch renamed `boh/cis-compliance` -> `cis/compliance`; spec renamed to
`docs/use-cases/cis-openscap-l2.md`. The user authorized pushes of `main`,
`cis/compliance` and `servicenow-cmdb` for this task.

### EE build (Mac)

`localhost/compliance-cis-rhel9:0.1.82-1`, image ID `55df6a5f5233…`, amd64, from
`ee-minimal-rhel9@sha256:e5fbdcbf…`. `ansible.posix` 2.2.0 downloaded from
console.redhat.com (certified), `community.general` 11.4.10 from Galaxy. CentOS Stream 9
supplied SSG 0.1.82-1, openscap 1.3.16-1 and some dependencies (rpm-build, rpm-build-libs,
python3-rpm, rpm-sign-libs, elfutils). The first build failed only at the final
`ansible-galaxy collection list` check (two names in one call); fixed. Token check: 0
matches in the final image history and logs; the galaxy-stage intermediate image that held
it was removed; 0 images in local storage contain it.

## 2026-12-04 — CIS use case: first scans of rhel_standard from the Mac (~10:30–10:45 CST)

Navigator on the Mac, EE `localhost/compliance-cis-rhel9:0.1.82-1`, inventory
`inventories/lab/hosts.yml` + `inventories/local/m5.yml`, `-l rhel_standard`. Guest changes:
`openscap-scanner` (and dependencies) installed for each scan and removed again; datastream,
tailoring and raw results under `/tmp/` on the guest; NDJSON copies under
`/var/tmp/compliance-results/<run>/` (test copies deleted afterwards).

- In-EE checks: SSG 0.1.82, openscap 1.3.16, `ansible.posix` 2.2.0, `community.general`
  11.4.10; both remediation playbooks syntax-check; guard rejects no tags and
  `medium_severity`; `--list-tasks --tags banner_etc_issue_cis,file_permissions_etc_issue`
  lists only those tasks plus the SSG fact gathering.
- `cis_validate.yml` on real content failed: SSG rule IDs contain hyphens (12 in L2, e.g.
  `package_net-snmp_removed`). Pattern fixed; validate then reported L2 401 rules with
  `partition_for_var` tailored out, L1 295 rules.
- L1 scan: 295 rules, pass 150, fail 110, notapplicable 35. First run failed afterwards in
  the publish block (empty `delegate_to` templated before the block condition); fixed.
- L2 scan with tailoring (`cis_autolab_rhel_standard`) and publish: 401 rules, fail 194,
  pass 170, notapplicable 36, notselected 1 (`partition_for_var`); 184 failing rules have an
  SSG task, 64 failing rules are reboot-tagged. `sudo_remove_nopasswd` fails here.
- Memory (2 s sampling over ssh): `oscap` runs ~8–10 s; peak RSS ~403 MiB (L1) and
  ~375 MiB (L2 tailored); guest MemAvailable fell from ~3.1 GiB to ~2.7 GiB.
- Removing only `openscap-scanner` left `openscap`, `libxslt`, `xmlsec1`, `xmlsec1-openssl`
  (only required by each other). Removed with an ad-hoc `ansible.builtin.dnf state=absent`
  through Navigator; Layer 1 now removes every package the assessment added. Two further L2
  runs: changed=10 each (scanner install/remove, copies, fetch, normalize, publish), all five
  packages absent afterwards.

## 2026-12-04 — CIS use case: EE pushed to the private hub (~10:50 CST)

Lab CA installed in the Podman machine at `/etc/containers/certs.d/rhel-m5.lan/ca.crt`
(TLS verified: `curl --cacert … https://rhel-m5.lan/v2/` -> 401, verify result 0). The user
logged in to `rhel-m5.lan` inside the machine. Inside `auto-lab-validation`:
`podman tag` and `podman push --digestfile` -> `rhel-m5.lan/compliance-cis-rhel9:0.1.82-1`,
manifest `sha256:db46eb599864dc3678f9935f69ab7a4c52959919c79616d6bb11d384689e6c46`
(confirmed with `skopeo inspect --raw`). This adds content to the M5 private hub only.

## 2026-12-04 — CIS use case: native OpenSCAP reports (~10:50–11:00 CST)

User request: OpenSCAP's native HTML report per host and scan, generated in the EE and
linked from our report. Finding: `oscap xccdf generate report` (1.3.16) has no tailoring
option, and the native report omits rules not evaluated, so `partition_for_var` is absent
rather than "not selected" (tested on the saved L2 results, with and without `--profile`).

Layer 1 now generates `<host>-report.html` in the EE and publishes it with the findings
and `<host>-tailoring.xml`. Layer 2 publishes under the report viewer root
(`/var/tmp/auto-lab-reports/cis-scans/<Layer 1 job id>/`) and links each native report.

Live preview (Navigator from the Mac): tailored L2 scan with run id `mac-preview`
(changed=11, scanner and dependencies removed again), then `playbooks/cis_report.yml`
with that assessment. On the guest: `/var/tmp/auto-lab-reports/mac-preview/` holds
`cis-report-assessment.{html,json}`; the viewer returned HTTP 200 for both reports and for
the existing `133/` and `181/` folders; our report links
`../cis-scans/mac-preview/rhel_standard-report.html`. Preview files left in place for review.

## 2026-12-04 — CIS use case: Controller bootstrap stage (~11:10 CST)

Admin session recreated the documented way, outside the repository: private folder
`/private/tmp/auto-lab-cis-session` (0700) with the lab CA, a Navigator config mounting it
read-only at `/run/aap-session`, and `create-token.py`. The user ran the script (password
not echoed, not stored); it created temporary write-scoped gateway token ID 7 and wrote it
only to `auth.json` (0600). To revoke and delete when the Controller steps finish.

`ANSIBLE_NAVIGATOR_CONFIG=<session>/navigator.json ansible-navigator run
playbooks/configure_cis_controller.yml -e @/run/aap-session/auth.json -e aap_cis_stage=bootstrap
-e aap_cis_revision=a3cff58e… -e aap_cis_ee_image=rhel-m5.lan/compliance-cis-rhel9@sha256:db46eb59…`
-> ok=12 changed=10 failed=0. Read back through the API: project 27 `Auto Lab | CIS
Compliance` successful at `a3cff58`; inventory 4 `Auto Lab | CIS targets` (2 hosts; groups
cis_targets, database_servers, demo_targets, rhel); EE 7 (pull missing, registry credential 10);
credentials 9 (lab CA), 10 (hub registry), 11 (installer token), 12 (launcher token), the last
three with empty secrets; temporary install job templates 29 (L1) and 30 (L2).

## 2026-12-04 — CIS use case: install.yml and workflow stage (~11:20–11:30 CST)

The user filled `Auto Lab | Private hub registry` and `Auto Lab | CIS installer token` (a new
admin token, Write scope) in the UI. Launched through the API with the session token:
temporary JT 29 -> job 196 and JT 30 -> job 197, both successful (~5 s); they created
`CIS L1 Server | Assessment` (31), `CIS L1 Server | Remediation` (32),
`CIS L2 Server | Assessment` (33), `CIS L2 Server | Remediation` (34): EE 7, inventory 4,
limit `cis_targets`, Guest SSH + host-key credentials, assessment `ssg_version: 0.1.82`,
remediation `become_enabled` with prompted tags/skip tags. This also proved TLS from a job
container to the gateway with the lab CA credential.

Bootstrap rerun with `aap_cis_install_templates_state=absent` removed JTs 29/30 but also
**replaced the inputs of credentials 10 and 11, wiping the user's hub username/password and
the installer token** (`update_secrets: false` does not prevent this). Fixed: those
credentials now use `state: exists` (create once, never update). The installer token was no
longer needed; the hub credential must be re-entered by the user. A later bootstrap rerun
changed only the inventory sync.

The first workflow-stage run failed: the `controller_api` lookups do not see the play's
`environment:`; host and token are now passed explicitly. Workflow stage then: ok=15,
changed=9 — launcher user `autolab-cis-launcher` (no password) with JobTemplate Execute on
JTs 31–34 only (role check passed: no other users or teams), six Layer 2 job templates, the
`Auto Lab | CIS compliance` workflow with survey, approval node and nine nodes, operator
execute and approver approve roles, and the disabled schedule
`Auto Lab | CIS L2 drift scan - disabled` on JT 33.

## 2026-12-04 — CIS use case: first workflow runs (~11:30–12:00 CST)

API launches of `Auto Lab | CIS compliance` (template 41) with the survey answers passed
explicitly (an API launch without them returns 400 even though the survey has defaults).

- Workflow 204: assess job 206 failed — `localhost` steps do not see `group_vars/cis_targets`.
  Fixed (results host and banner text read from the target hosts); pushed `0d58ecb`;
  project 27 advanced through the bootstrap stage.
- Workflow 210: ran to the approval, but every per-host artifact was keyed
  `{{ inventory_hostname }}` (set_stats does not template keys): untailored scan, no
  evidence in classify. Approval 216 denied. Fixed in Layer 1 and Layer 2, regression test
  added; pushed `7a037bd`; project 27 advanced.
- Workflow 220 (baseline): validate 221, assess 222 -> `CIS L2 Server | Assessment` 223 run by
  `autolab-cis-launcher` on the tailored profile (194 fail, 170 pass, 36 NA, 1 not selected),
  classify 224 (empty plan, skip list = exception + guard), report 225. Approval 226 approved
  (empty plan, so no Remediation job could start): remediate 227 launched nothing, reboot
  228 skipped, rescan 229, report 231 — workflow successful in 117 s.
- Drift job 232 (`Seed intentional drift - admin only`, JT 13) wrote OS details to `/etc/issue`
  on rhel_standard (mode 0600).
- Workflow 233: classify 237 plans `job_tags=[banner_etc_issue_cis]` (195 fail);
  `file_permissions_etc_issue` passes (0600 is stricter than CIS requires). **Approval 239
  left pending** until the user takes the `cis-baseline-2026-12` snapshot.

## 2026-12-04 — CIS use case: report redesign and final demo runs (~12:00–12:20 CST)

- Report redesigned for business readers. Data fix found on the way: `cis_ids` also matched
  CIS Controls and PCI DSS references; now only CIS Benchmark references (`0ca8e52`).
  Pushed `e81e773`; project 27 advanced through the bootstrap stage.
- User decision: no `cis-baseline-2026-12` snapshot. Workflow 233 had been canceled by the
  approval timeout.
- Workflow 247: plan `job_tags=[banner_etc_issue_cis]`, approval 253 approved; Remediation job
  255 run by the launcher user with the six-rule skip list, changed=1; no reboot; rescan 258:
  banner fail -> pass (195 -> 194 failing). Successful in 116 s.
- Guest check (read-only ssh): `/etc/issue` holds the existing banner text, 0644 root:root;
  passwordless sudo and password aging for the automation account unchanged; scanner absent.
- Workflow 260: empty plan, no Remediation job, before/after identical (95 s).
- `Auto Lab | Check policy` job 272: successful, changed=0.
- Cleanup: gateway token 7 revoked (`DELETE /api/gateway/v1/tokens/7/` -> 204; a follow-up
  call with it -> 401) and `/private/tmp/auto-lab-cis-session` deleted. Still in AAP: the
  launcher token in `Auto Lab | CIS launcher token` (needed for the demo) and the hub
  registry credential.

## 2026-12-04 — CIS use case: `cis-baseline-2026-12` snapshot (user-run, 13:15 EST)

The user took the snapshot after the verified demo runs. Read-only check (`virsh --readonly`
`snapshot-list`, `domstate`, `snapshot-info`): `cis-baseline-2026-12` created 2026-12-04
13:15:42 -0500, internal, state running, current; `cis-baseline` unchanged; domain running.
Guest (read-only ssh): up since 2026-11-24, passwordless sudo works, report viewer active,
`/etc/issue` has the existing banner text, mode 644. Revert command recorded in the spec.
