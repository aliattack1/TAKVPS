# TAKVPS — Ubuntu Server Toolkit: The Next 40 Ideas

> Compiled 2026-12-21 against the live repo (commit `b16c4fc`, 1013 tests, v5 wave landed).
> Scope: **completely new features that use what an Ubuntu server already ships with.**
> Every item was checked against the existing code first — the method is in Appendix 3.
>
> Excluded per your instruction: idea 6 (anomaly detection), section C (all AI), section E
> (all platform/build). Nothing from those categories appears below, and nothing already
> implemented is re-proposed.
>
> Effort: S < half a day · M a few days · L a week+.
> "Verified absent" = grep over `ui/ services/ native/` (source only, `.pyc` and
> `services/risk.py` excluded) returned zero real hits for the listed keyword.

---

## A. Hardware & physical health

The app sees CPU/RAM/disk as numbers. It has never once asked the *hardware*
how it feels. Ubuntu ships every tool needed; none of it is wired in.

### 1. SMART disk health (`smartctl`) — S/M
Every drive self-reports failure weeks before it dies. We show none of it.
- **What**: per-drive table — model, temperature, power-on hours, reallocated
  sectors, pending sectors, SSD wear (% used) — plus the drive's own
  failure-prediction verdict (`smartctl -H`).
- **Commands**: `smartctl -a /dev/sda` per drive; drive list from
  `lsblk -d -o NAME,MODEL,TRAN` and `smartctl --scan`.
- **Plug-in**: new `services/smart.py` (pure parser) + a "Disks" tab on the
  Health page; TEC-style warnings (rising realloc count) feed the health
  score the same way `##FAILED` units do, and the Fleet LIGHT probe gains a
  `##SMART` section so the worst drive shows on the fleet tile.
- **Value**: catches the #1 cause of sudden VPS data loss. Zero daemon needed.
- **Verified absent**: `smartctl`, `reallocated` — 0 hits. (`nvme` hits are the
  Minecraft MOTD string, not NVMe.)

### 2. CPU frequency, governor & thermal throttling — S
A server that thermal-throttles looks "slow" with no explanation, and
`top` won't tell you.
- **What**: current frequency per core vs max, active governor
  (`performance`/`powersave`), core temperatures, and a throttling verdict.
- **Commands**: `cpupower frequency-info`, `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq`,
  `turbostat --quiet sleep 3` (package `linux-tools`), `sensors` (`lm-sensors`).
- **Plug-in**: `services/cpu_power.py` + panel on the Monitor page next to
  load; a "throttled" badge on the Overview when `turbostat` reports >0% busy
  at reduced frequency.
- **Value**: explains mysterious latency; one tap can set
  `cpupower frequency-set -g performance` (confirm-gated).
- **Verified absent**: `cpufreq`, `governor`, `turbostat`, `lm-sensors` — 0 hits.

### 3. Hardware inventory (`dmidecode`, `lscpu`, `lsusb`, `lspci`) — S
There is no "what am I actually renting?" page. VPS buyers get lied to.
- **What**: CPU model/cores/flags, RAM total + DIMM layout, motherboard/
  vendor string, disk controllers, PCI devices, USB devices.
- **Commands**: one combined script:
  `lscpu; free -b; dmidecode -t memory -t bios 2>/dev/null; lspci; lsusb`.
- **Plug-in**: extend `services/sysinfo.py` (it already parses one snapshot;
  add sections) and render a "Hardware" expansion on the Overview page.
- **Value**: prove you got the specs you pay for; useful in support tickets.
- **Verified absent**: all four commands — 0 hits each.

### 4. UPS & power state (NUT / `ipmitool`) — M
A server on a dying UPS reboots mid-write. With NUT installed this is
readable over SSH in one line.
- **What**: on-line vs on-battery, battery charge %, minutes remaining,
  load %. For dedicated boxes with BMC: fan speeds, PSU status, SEL log tail
  via `ipmitool`.
- **Commands**: `upsc ups@localhost` (package `nut-client`), `ipmitool sensor list`,
  `ipmitool sel list | tail -20`.
- **Plug-in**: `services/power.py`; alert-engine keys `ups:on-battery`,
  `ups:low-battery`; digest gains a power line.
- **Value**: turns unexplained reboots into a named cause.
- **Verified absent**: `upsc`, `nut-client`, `ipmitool` — 0 hits.

### 5. RAID & multi-filesystem state — M
Cheap boxes increasingly ship 2 disks; mdadm/btrfs/ZFS pools degrade
silently and the only symptom is `df` lying.
- **What**: array state per device — `U_` maps for mdadm, pool health for
  ZFS, scrub status for btrfs — with a degraded-state alert.
- **Commands**: `cat /proc/mdstat`, `zpool status -x` (if present),
  `btrfs filesystem df /` (if present), `cat /proc/mdstat | grep -A2 md`.
- **Plug-in**: `services/arrays.py`; alert keys `raid:md0` etc.; Fleet tile
  shows a degraded badge. Works in "absent" mode (single disk = quiet).
- **Value**: the difference between "array rebuilding" and "array gone".
- **Verified absent**: `mdstat`, `zpool`, `btrfs`, `mdadm` — 0 hits (the `zfs`
  hit in game_servers.py is a Minecraft description typo-adjacent string,
  checked by hand).

### 6. Filesystem & SSD hygiene — S
Ubuntu defaults are tuned for laptops, not always-on servers.
- **What**: one audit screen — is `fstrim.timer` enabled? `noatime` on data
  mounts? `vm.swappiness` sane? TRIM run date. Each with a confirm-gated fix.
- **Commands**: `systemctl is-enabled fstrim.timer`, `grep noatime /etc/fstab`,
  `cat /proc/sys/vm/swappiness`, `ls -la /var/lib/systemd/timers`.
- **Plug-in**: `services/fs_tuning.py` + a card on the new Disk Usage page
  (drill-down already exists there — adds a "tuning" tab).
- **Value**: less wear, less IO wait; takes 30 seconds to check.
- **Verified absent**: `fstrim`, `noatime`, `swappiness`, `fstab` — 0 hits.

---

## B. Network & connectivity

### 7. Bandwidth & latency measurement (`iperf3`) — S
"Is it the server or the route?" is currently unanswerable.
- **What**: run a timed TCP/UDP throughput test between the server and a
  target host (another one of your servers, or a public iperf endpoint),
  plus latency stats — right from the phone, over one SSH exec.
- **Commands**: `iperf3 -c <host> -t 5 -J` (JSON output → clean parsing);
  server side auto-started with `iperf3 -s -D` when needed, cleaned up after.
- **Plug-in**: `services/nettest.py` (pure JSON parser) + "Test speed" on the
  Network page; result feeds the Traffic budget's daily-rate estimate.
- **Value**: settle "my app is slow" arguments with numbers.
- **Verified absent**: `iperf`, `speedtest` — 0 hits.

### 8. Route quality monitor (`mtr`) — S
Traceroute exists (6 hops, one shot). What's missing is *loss per hop over
time*, which is what actually identifies a bad transit link.
- **What**: `mtr --report` (100 pings, one command) → per-hop loss/latency
  table; a hop with >5% loss that downstream hops *also* lose marks the
  fault location. Save runs; compare against the previous run.
- **Commands**: `mtr -rwzc 100 <host>` (`mtr-tiny` is enough).
- **Plug-in**: `services/mtr.py`; new tab on the Network page; charts reuse
  `services/charts.py`.
- **Value**: evidence to take to your VPS provider.
- **Verified absent**: `mtr` — 0 hits (traceroute exists and stays).

### 9. DNS resolver inspector — S
Nobody can currently see *which* resolver the server uses, or whether
DNSSEC validation is on. Slow DNS is invisible in every metric we have.
- **What**: active resolver + all fallbacks, per-interface DNS, DNSSEC state,
  cache size, and a resolution-timing test for 5 common names.
- **Commands**: `resolvectl status`, `resolvectl statistics`,
  `resolvectl query <name>` timings, `cat /etc/resolv.conf`.
- **Plug-in**: `services/resolver.py` + card on Network page; slow-resolution
  (>300ms average) becomes a health-score penalty.
- **Value**: misconfigured resolvers cost every request tens of ms.
- **Verified absent**: `resolv.conf`, `systemd-resolved`, `resolvectl` — 0 hits.

### 10. Per-process network accounting (`nethogs` + `ss`) — M
The Monitor shows totals; nothing attributes bandwidth to a process.
- **What**: top bandwidth consumers (process name + PID + KB/s up/down) over
  a 5-second sample, and the same table for the Traffic-budget widget lines.
- **Commands**: `nethogs -t -c 3 <iface>` (text mode, 3 cycles) with an
  `ss -tnp` join for connection counts.
- **Plug-in**: `services/nettop.py`; a "Who's using the pipe?" panel on the
  Monitor; feeds digests ("top talker: nginx 2.1 GB/day").
- **Value**: finds the run-away cron or compromised process.
- **Verified absent**: `nethogs` — 0 hits.

### 11. Service-level port audit (`nmap` self-scan) — M
The firewall page lists rules; it cannot say *what's actually answering*.
- **What**: from the server itself, scan its own public IP (loopback-free),
  identify service + version per open port (`-sV`), diff against the
  expected-set stored from the last audit, flag anything new or unexpected.
- **Commands**: `nmap -sV -T4 -p- <public-ip> -oX -` (XML out → pure parser).
- **Plug-in**: `services/selfscan.py`; results join the config-drift
  fingerprint (section added: `##nmap`), so "unexpected listener" shows up
  as drift too.
- **Value**: catches the backdoor that the firewall page can't see.
- **Verified absent**: `nmap` — 0 hits.

### 12. TLS deep audit (`testssl.sh` / `openssl s_client`) — M
The Certificates page knows *when* certs expire. Not *how bad* the TLS is.
- **What**: per-domain grade — protocol versions, cipher suites, HSTS,
  OCSP stapling, session resumption, chain completeness — as a letter table.
- **Commands**: `testssl.sh --quiet --severity low <host>` if present, else
  fall back to `openssl s_client -connect host:443 -tls1_3` probes.
- **Plug-in**: `services/tls_audit.py`; "TLS" tab on the Certificates page;
  a low grade feeds the Compliance report (which exists — this enriches it).
- **Value**: the difference between "has a cert" and "has TLS".
- **Verified absent**: `testssl`, `strict-transport`, `HSTS` — 0 hits.

---

## C. OS & package lifecycle

### 13. Release upgrade assistant (`do-release-upgrade`) — L
The packages page can update. It cannot upgrade the *release* — the single
highest-stakes action a server owner takes.
- **What**: a guided, staged flow — preflight (disk space, third-party repos,
  `Prompt` setting), a Timeshift snapshot if available, the upgrade in a
  runsheet, a post-check, and an explicit "if this fails, restore" note.
- **Commands**: `do-release-upgrade -f DistUpgradeViewNonInteractive`;
  preflight: `ubuntu-advantage status`, `apt policy`, `df -P /`.
- **Plug-in**: `services/release_upgrade.py`; new card on the Packages page
  shown only when `lsb_release` says an upgrade target exists.
- **Value**: turns a 3-hour white-knuckle SSH session into a wizard.
- **Verified absent**: `do-release`, `ubuntu-advantage` — 0 hits.

### 14. Ubuntu Pro / ESM coverage — S
Whether a box is under Pro/ESM changes its real security posture; the
compliance report (just built) currently can't say.
- **What**: `pro status` parsed — livepatch on/off, ESM apps/infra
  enabled, contract expiry — into the Compliance report and a Settings card.
- **Commands**: `pro status --format json` when available, plain otherwise.
- **Plug-in**: `services/pro_status.py` → feeds `services/compliance.py`.
- **Value**: auditors ask exactly this question.
- **Verified absent**: `ubuntu-pro`, `esm` — 0 hits.

### 15. Boot performance (`systemd-analyze`) — S
Reboot time is a black box. Ubuntu ships the profiler.
- **What**: total boot time, kernel time, userspace time, the 10 slowest
  units, and the critical chain for the slowest one.
- **Commands**: `systemd-analyze; systemd-analyze blame | head -10;
  systemd-analyze critical-chain`.
- **Plug-in**: `services/boot.py`; panel on the new page or Health tab;
  digest line "boot 12.4s (kernel 2.1s)".
- **Value**: after a kernel update, know if you regressed.
- **Verified absent**: `systemd-analyze` — 0 hits.

### 16. Post-update restart advisor (`needrestart`) — S
Updates land; services keep running the *old* vulnerable code until restart.
Nobody tells the user this.
- **What**: after any package update run, list services using deleted
  libraries (`needrestart -b` machine-readable), offer one-tap restarts.
- **Commands**: `needrestart -r l -b` (list mode).
- **Plug-in**: hook into the packages page post-update step; also a
  digest line ("3 services need restart").
- **Value**: closes the most common security gap in Ubuntu workflows.
- **Verified absent**: `needrestart` — 0 hits. (Existing `reboot-required`
  flag is covered; this is the per-service granularity on top.)

### 17. System snapshots (Timeshift) — M
We gate risky commands with confirmations; there's no restore point.
- **What**: create/list/delete btrfs-or-rsync Timeshift snapshots around
  high-risk actions (release upgrade, bulk deletions); "restore" offered in
  the failure path of any runsheet.
- **Commands**: `timeshift --create --comments "pre-takvps-<op>"`,
  `timeshift --list`, `timeshift --restore --snapshot <id>`.
- **Plug-in**: `services/snapshot.py`; called from `services/runner.py`'s
  runsheet when risk=writes and the tool exists.
- **Value**: undo at the *filesystem* level, not just the command level.
- **Verified absent**: `timeshift` — 0 hits.

### 18. Log storage forecasting — S
Journal vacuum exists as a quick action (7-day cap). What doesn't exist is
knowing the journal is about to eat the disk *before* it does.
- **What**: journal disk usage + growth rate from `journalctl --disk-usage`
  samples over time, a 30-day projection, and a logrotate config check
  (missing rotations for big /var/log files).
- **Commands**: `journalctl --disk-usage`, `du -sk /var/log`,
  `logrotate --debug /etc/logrotate.conf 2>&1 | head -5`.
- **Plug-in**: `services/log_forecast.py`; joins the disk-usage page's
  cleanup assistant as a second tab.
- **Value**: /var full is the classic 3am outage.
- **Verified absent**: `logrotate` — 0 hits (vacuum itself exists and stays).

---

## D. Security & audit

### 19. On-demand malware scan (ClamAV) — M
Nothing in the app can answer "is there a webshell in my www root?".
- **What**: signature scan of chosen paths (www roots, /tmp, home) with a
  progress sheet; findings list with per-file actions; freshclam before scan
  if signatures are stale.
- **Commands**: `freshclam --quiet`, `clamscan -i --recursive --bell <path>`.
- **Plug-in**: `services/malware.py` + card on the Hardening page.
- **Value**: the one question every hacked-box owner asks first.
- **Verified absent**: `clamav`, `freshclam` — 0 hits.

### 20. Lynis hardening audit — M
The compliance report (v5) reports *our* catalog's statuses. Lynis grades
the whole OS — 300+ tests — and Ubuntu ships it in apt.
- **What**: run Lynis, parse the score + warnings + suggestions, render as a
  second page of the Compliance report; "suggestion" rows deep-link to the
  matching hardening actions when we have them.
- **Commands**: `lynis audit system --quick` (tarball, no repo needed).
- **Plug-in**: `services/lynis.py` → `services/compliance.py` gains a
  "Lynis" section (the report builder already accepts new sections).
- **Value**: an external, neutral grader next to our own claims.
- **Verified absent**: `lynis` — 0 hits.

### 21. Account hygiene (expiry, dormancy, sessions) — S
The Users page lists users and keys. It cannot see stale or risky *policy*.
- **What**: per-user password expiry (`chage -l`), days-since-login
  (`lastlog`), users with valid shells but no logins in 90d, active
  `loginctl` sessions; one-tap: lock dormant accounts.
- **Commands**: `chage -l <user>`, `lastlog`, `loginctl list-sessions`,
  `usermod -L <user>` (lock).
- **Plug-in**: `services/account_policy.py`; a "Hygiene" tab on the Users page.
- **Value**: dormant accounts are the quiet backdoor.
- **Verified absent**: `chage`, `loginctl`, `lastlog` — 0 hits. (Existing:
  login history + top attacker IPs — kept, not duplicated.)

### 22. Attack-surface intelligence on failed logins — S
We already parse `lastb` for top IPs. The next step is acting on it.
- **What**: cross-reference failed-login sources with the firewall (ufw):
  suggest ban rules for repeat offenders, suggest unbans for expired
  grudges, and show per-SSH-key usage counts from the auth log.
- **Commands**: `lastb -n 500`, `ufw status numbered`,
  `journalctl -u ssh --since -24h | grep 'Accepted publickey'`.
- **Plug-in**: `services/attack_intel.py`; "Review suggestions" on the
  Users → Logins tab; every ban/unban goes through the risk gate.
- **Value**: turns data we already fetch into an action loop.
- **Verified absent**: cross-referencing logic — 0 hits (`lastb` only feeds
  the existing top-IP list today).

### 23. File integrity monitoring (AIDE) — M
Config drift (v5) compares configs on demand. AIDE watches continuously
and catches *any* file change, then tells you which.
- **What**: initialize DB, schedule weekly checks via the existing cron
  manager, show added/changed/removed files, and merge the report into the
  drift dialog as a second source.
- **Commands**: `aide --init && mv aide.db.new aide.db`, `aide --check`.
- **Plug-in**: `services/fim.py`; installs via the hardening catalog pattern;
  results join `services/config_drift.py`'s diff view.
- **Value**: the tripwire that runs when you're not looking.
- **Verified absent**: `aide` — 0 hits.

### 24. Integrity manifests (`sha256sum`) — S
Every archive we ship (backup tar.gz) and every transfer we make lands
with no checksum. That's just faith.
- **What**: (a) backup archives get a sidecar `.sha256` written at creation
  and verified before any "diff vs backup" or restore; (b) transfers get
  end-to-end checksums in the transfer queue UI.
- **Commands**: `sha256sum <file>` both sides; `sha256sum -c <file>.sha256`.
- **Plug-in**: `services/integrity.py`; hooks in `services/backups.py`
  (write), the diff-vs-backup flow (verify), and `services/transfers.py`.
- **Value**: silent corruption is real; detecting it is two lines of shell.
- **Verified absent**: `sha256sum` — 0 hits.

### 25. Kernel security flags (`sysctl`) — S
Ubuntu defaults are decent; nobody can currently *check or fix* the dozen
sysctls that matter (SYN cookies, ptrace scope, unprivileged BPF, kptr
restrict).
- **What**: an audit table of ~12 hardening-relevant sysctls with
  current-vs-recommended, confirm-gated apply, and inclusion in the
  compliance report.
- **Commands**: `sysctl net.ipv4.tcp_syncookies kernel.kptr_restrict ...`,
  writes via drop-in file `/etc/sysctl.d/99-takvps.conf` + `sysctl --system`.
- **Plug-in**: `services/sysctl_audit.py`; card on Hardening page; feeds
  compliance + drift fingerprints.
- **Value**: one screen for the kernel's opinion of your security.
- **Verified absent**: `sysctl` — 0 hits.

---

## E. Data lifecycle

### 26. Modern backup engines (restic / borg) — M
Backups are tar.gz (fine for configs, weak for data). Off-server
*destinations* exist (v1.7); the *format* is the gap.
- **What**: choose restic or borg as the backup engine — deduplicated,
  encrypted, with prune policies. First run bootstraps the binary; repos
  live on the existing destination types.
- **Commands**: `restic backup <path> --repo <dest>`,
  `restic forget --keep-daily 7 --prune`; `borg create` equivalents.
- **Plug-in**: `services/backups.py` gains an `engine` field; the Backups
  page shows engine per job; restore lists snapshots per engine.
- **Value**: 10× less bandwidth for changed-heavy data; encryption at rest.
- **Verified absent**: `restic`, `borg` — 0 hits (the selfhosted MinIO
  description mentioning restic is marketing copy for that app, checked).

### 27. Backup restore drills — M
An untested backup is a hope, not a backup.
- **What**: "Verify this backup" — extracts the archive (or restic snapshot)
  to `/tmp/takvps-verify/`, checksums every file against the manifest,
  reports per-file integrity + a diff summary vs the live tree, then cleans
  up. Scheduled weekly via the cron manager.
- **Commands**: existing restore path + `sha256sum -c`, plus `diff -r`.
- **Plug-in**: `services/restore_drill.py`; button on every backup row;
  digest gains "last verified" per backup.
- **Value**: the only metric of a backup that matters.
- **Verified absent**: any verify-restore logic — 0 hits.

### 28. Database maintenance mode — M
The DB page runs SQL. It never runs *maintenance*.
- **What**: per engine — Postgres: `vacuumdb -az`, bloat from
  `pg_stat_user_tables.n_dead_tup`, replication lag from
  `pg_stat_replication`; MySQL: `mysqlcheck -A --optimize`, slave status;
  each with history so you can see bloat shrink.
- **Commands**: `vacuumdb --all --analyze`, `mysqlcheck`,
  `psql -c "SELECT ... n_dead_tup ..."`.
- **Plug-in**: `services/dbs.py` gains a maintenance section; the Databases
  page gets a "Maintenance" tab with per-DB actions.
- **Value**: slow queries are often just bloat.
- **Verified absent**: `vacuumdb`, `pg_stat_replication` — 0 hits.

### 29. Web log analytics (`goaccess`) — S
Nginx's access log is fetched for tailing. It's never been *analyzed*.
- **What**: top URLs, referrers, status codes, visitor count, bandwidth per
  URL — rendered from goaccess' JSON output, per site.
- **Commands**: `goaccess /var/log/nginx/access.log -o json --no-progress`
  (pure parser after that).
- **Plug-in**: `services/webstats.py`; "Analytics" tab on the Nginx page.
- **Value**: the only traffic data a self-hoster actually reads.
- **Verified absent**: `goaccess`, `referrers` — 0 hits.

### 30. Saved sync jobs (`rsync`) — M
Folder sync exists as a manual dialog. It can't be saved, scheduled, or
repeated, and it can't run server-to-server.
- **What**: named jobs — source/dest (local↔remote via our SSH, or
  remote↔remote with a second connection), dry-run preview, schedule via
  the existing cron manager, last-run result + diff count.
- **Commands**: `rsync -a --delete --stats` (+ `--dry-run` for preview).
- **Plug-in**: `services/sync_jobs.py` (store) extending the folder-transfer
  plan builders that already exist; page section beside folder sync.
- **Value**: the "push my builds" and "nightly mirror" cases, done once.
- **Verified absent**: `rsync -a` — 0 hits (folder transfer uses its own
  SFTP walker today, which stays for interactive use).

### 31. Persistent metric history (`sar` / sysstat) — M
The Monitor's charts have a rolling in-memory window. After a reboot or app
restart, history is gone; there's no "what was CPU at 3am?".
- **What**: install sysstat, enable it, and read `sar` history into the
  charts for arbitrary past windows — hourly for 7 days, daily for a month.
- **Commands**: `sar -u`, `sar -r`, `sar -n DEV`, `sar -d` (all read
  `/var/log/sysstat/saXX` files — no daemon interaction needed).
- **Plug-in**: `services/sar_history.py`; Monitor page gains a "History"
  range picker that swaps the live series for sar data.
- **Value**: turns the monitor from a dashboard into a record.
- **Verified absent**: `sar`, `sysstat`, `sa1` — 0 hits.

---

## F. Sessions, units & scheduling

### 32. Scheduled power & wake (`rtcwake`, `at`, WOL) — M
Quick actions can reboot now. Nothing can schedule, and nothing can wake.
- **What**: schedule shutdown/boot windows ("off 02:00, on 06:00" for a
  dev box), one-shot delayed jobs, and Wake-on-LAN for boxes that support it
  (send from the *phone* on the LAN, or from an always-on peer).
- **Commands**: `rtcwake -m off -s <secs>` (where supported), `echo cmd | at
  now + 30 minutes`, `etherwake <mac>` / `wakeonlan <mac>`.
- **Plug-in**: `services/power_sched.py`; new "Schedule" card on Quick
  Actions; goes through the risk gate like every power action.
- **Value**: real money on metered boxes; silence on lab boxes.
- **Verified absent**: `rtcwake`, `at now`, `wake-on-lan` — 0 hits.

### 33. systemd drop-in editor — S
Services page can start/stop/see units. It cannot *configure* one, and
drop-ins are the safe way (never edit the vendor unit).
- **What**: per-unit override editor — `systemctl edit` semantics done
  properly: write `/<unit>.d/takvps.conf`, show merged result
  (`systemd-analyze cat-config`), one-tap `daemon-reload`, with revert.
- **Commands**: `systemctl cat <unit>`, writes to
  `/etc/systemd/system/<unit>.d/`, `systemctl daemon-reload`.
- **Plug-in**: `services/unit_overrides.py`; "Override" action on the
  Services page rows, opening in the existing editor with save-as-root.
- **Value**: makes the single most common sysadmin task safe and reversible.
- **Verified absent**: drop-in editing — 0 hits (the hardening *catalog*
  ships drop-in config files for its own actions; nothing edits user units).

### 34. Unit sandboxing profiles — S
Even we can't tell a user "make nginx's unit hardened" today.
- **What**: one-tap per-unit sandbox — apply `ProtectSystem=strict`,
  `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectHome=yes`, `CapabilityBoundingSet`
  — as a drop-in (via idea 33), with `systemd-analyze security <unit>`
  showing the before/after exposure score.
- **Commands**: `systemd-analyze security <unit>` (score 0–10).
- **Plug-in**: same services page flow; feeds the compliance report.
- **Value**: blast-radius reduction you can *measure*.
- **Verified absent**: sandbox directives — 0 hits.

### 35. One-shot job queue (`at`) — S
Cron exists for recurring work. One-shot ("restart this in 20 minutes,
  once") has no UI.
- **What**: view/queue/cancel `at` jobs with due times; create from anywhere
  via "Run later" on any action sheet.
- **Commands**: `atq`, `atrm <id>`, `echo "<cmd>" | at <time>`.
- **Plug-in**: `services/at_jobs.py`; panel on the Cron page (which already
  renders systemd timers alongside crontabs — same pattern).
- **Value**: "later, once" is a real category of admin intent.
- **Verified absent**: `atq` — 0 hits.

### 36. Live cgroup resource view — S
`top`-style per-process CPU exists. What's missing is the *slice* view:
what is user.slice vs system.slice vs docker.slice actually consuming, and
which cgroup is pinning the box.
- **What**: a tree — slice → service → process — with CPU%, memory, and IO
  per node, refreshed on the monitor cadence.
- **Commands**: `systemd-cgtop -n 3 --depth=3` (batch mode).
- **Plug-in**: `services/cgroups.py`; tab on the Processes page.
- **Value**: answers "which *service* is heavy" without pid archaeology.
- **Verified absent**: `cgtop`, `cgroup` — 0 hits.

---

## G. Interface & data presentation

### 37. Disk-health home-screen widget — S
The native widget family covers metrics/fleet/certs. SMART (idea 1) is the
glanceable one that saves data.
- **What**: a 4×2 "Disks" widget — per-drive dot, temperature, wear %,
  realloc sectors — worst drive as the hero number; alerts reuse the
  existing fleet tile plumbing.
- **Plug-in**: `DisksWidget.java` beside the existing widget classes; one
  entry in each patcher list; `smartctl` output parsed in `RemoteCmd.java`.
- **Value**: hardware failure is the one outage you can prevent.
- **Verified absent**: no disk widget exists in
  `native/android-widget/java/dev/takvps/takvps/` (checked the full class list).

### 38. Custom-metric formula builder — M
Custom metrics exist as raw commands. Users can't compose the common ones
  ("RAM minus cache", "disk IO read+write", "net down as Mbps").
- **What**: a builder that assembles new series from existing ones with
  arithmetic — pick series, operator, constant — stored as a formula
  evaluated client-side each poll; charts get the derived series for free.
- **Plug-in**: `services/monitor.py`'s custom-metric path gains a `formula`
  type; the Settings custom-metrics list renders both kinds.
- **Value**: the 80% of custom metrics that are just math on existing data.
- **Verified absent**: formula composition — 0 hits (custom metrics are
  shell commands only).

### 39. Fleet-wide command history — S
Terminal history is per-device. Snippets are per-device. Moving between
  phone and desktop loses both.
- **What**: `history.jsonl` per server, appended on every command (terminal
  and AI), deduped, capped; ↑ recall and the palette both read it; optional
  "never sync commands matching <pattern>" filter (secrets).
- **Plug-in**: `storage/history.py`; hooks in the terminal capture path
  (which exists for in-app history — extends to persistent) + palette.
- **Value**: muscle memory that survives device changes.
- **Verified absent**: persistent cross-session history — 0 hits (today's
  `cmd_history` is an in-memory list on the view class, checked).

### 40. Export anything to CSV/JSON — S
Every table in the app (monitor history, alerts, activity, backups, fleet
  probes) is rendered UI. None of it can leave the device as data.
- **What**: a share-sheet on every list view — CSV ( Numbers/Excel) and
  JSON (for jq/scripting), written to the app's export dir and offered via
  the OS share intent.
- **Plug-in**: `services/table_export.py`; one-row toolbar addition per page.
- **Value**: turns the app from a viewer into a data source.
- **Verified absent**: any CSV export — 0 hits.

---

## Appendix 1 — Self-hosted catalog additions (all verified absent)

The catalog has 100+ apps. These Ubuntu-friendly gaps came up repeatedly in
the research and all grep to zero in `services/selfhosted.py` / `stacks.py`:

| App | Category | Why it belongs |
|---|---|---|
| **Grist** | data/spreadsheets | Not-Airtable; complements existing nocodb/appsmith line |
| **Kimai** | time-tracking | The one business tool the catalog lacks entirely |
| **Firefly III** | personal finance | Repeatedly requested self-hosted staple |
| **Healthchecks** | cron monitoring | Pairs with our cron manager — oncron ping URLs |
| **Enclosed** | secure notes | Minimal, privacy-first; no note tool in catalog |
| **AzuraCast** | web radio | The only major self-hosted media gap left |
| **OwnCast** | live streaming | Pairs with existing jellyfin/immich media line |

## Appendix 2 — Quick actions from Ubuntu's own CLI (all verified absent)

Tiny, high-leverage, each a card on the Quick Actions or Settings page:

- `hostnamectl set-hostname` — rename the server (updates the app's label too)
- `timedatectl set-timezone <tz>` — fix wrong-clock mysteries (digests/alerts depend on it)
- `pro motd-news disable` — kill Ubuntu's ads in the login banner
- `systemd-analyze` card (see idea 15)
- `loginctl` session list (see idea 21)

## Appendix 3 — Verification method (what "verified absent" means)

For every idea above, between 2026-12-19 and 2026-12-21:

```
grep -rilF --include="*.py" --include="*.java" --exclude-dir=__pycache__ \
     "<keyword>" ui services native
```

with `services/risk.py` excluded (it's a classifier word-list, not a feature)
and every `.pyc` hit discarded. Borderline hits were then read in source and
resolved by hand:

- `smartctl` / `zpool` / `mdadm` / `btrfs` / `iperf` / `mtr` / `nmap` /
  `testssl` / `clamav` / `lynis` / `chage` / `loginctl` / `atq` /
  `sha256sum` / `rsync -a` / `goaccess` / `sysctl` / `fstab` / `swappiness` /
  `fstrim` / `noatime` / `needrestart` / `do-release` / `timeshift` /
  `restic` / `borg` / `logrotate` / `resolvectl` / `upsc` / `ipmitool` /
  `dmidecode` / `lscpu` / `turbostat` / `cpupower` / `rtcwake` /
  `wake-on-lan` / `vacuumdb` / `sar` / `cgtop` / `systemd-analyze` /
  `grist` / `kimai` / `firefly` / `healthchecks` / `enclosed` /
  `azuracast` / `owncast` — **zero source hits**
- Existing features deliberately NOT re-proposed (verified present): login
  history + top attacker IPs, journal vacuum, reboot-required flag,
  backup destinations (s3/sftp/rclone), folder drag-drop upload, bulk file
  selection, per-page help, cron manager with systemd timers, config drift,
  traffic budgets, scheduled digests, uptime accounting, compliance report,
  biometric lock, editor undo/redo, diff-vs-backup, and the entire v5 wave.
- The `zfs`/`motd`/`prometheus`/`sensors`/`cipher`/`apt-listchanges` hits
  were all checked by hand: Minecraft MOTD strings, catalog marketing copy,
  and an i18n label — none are features.
