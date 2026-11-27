"""Read-only counters. NVIDIA indexes are local to this host; no UUID leaves the probe."""
import csv
import os
import platform
import re
import shutil
import time
from pathlib import Path

from .hardware import HardwareProbe, timestamp

MIB = 1024 ** 2


def counter(value, source, reason=None):
    return dict(bytes=value, source=source, status='available' if value is not None else 'unavailable',
                reason=None if value is not None else reason or 'counter_unavailable')


def owners(rows, roots):
    """A child belongs to its nearest declared root; never charge a worker to Commander."""
    explicit = {pid: role for role, pid in roots.items() if pid in rows}
    result = {role: [] for role in roots}
    for pid in rows:
        current = pid
        seen = set()
        while current in rows and current not in seen:
            if current in explicit:
                role = explicit[current]
                if role != 'commander' or pid == current:
                    result[role].append(pid)
                break
            seen.add(current)
            current = rows[current][0]
    return result


def linux_row(path):
    try:
        fields = (path / 'stat').read_text().rsplit(')', 1)[1].split()
        return int(fields[1]), fields[19]
    except (OSError, IndexError, ValueError):
        return None


def proc_rows(proc, deadline):
    rows = {}
    for path in proc.iterdir():
        if time.monotonic() >= deadline:
            return {}
        if path.name.isdecimal():
            row = linux_row(path)
            if row:
                rows[int(path.name)] = row
    return rows


def nvidia(probe, deadline, groups, wsl):
    cmd = shutil.which('nvidia-smi') or '/usr/lib/wsl/lib/nvidia-smi'
    def query(option):
        raw = probe._command([cmd, option, '--format=csv,noheader,nounits'], deadline)
        return csv.reader(raw.decode(errors='replace').splitlines())
    cards = {}
    totals = {}
    for row in query('--query-gpu=index,uuid,memory.used'):
        if len(row) == 3:
            idx, uuid, used = (v.strip() for v in row)
            if idx.isdigit():
                key = 'nvidia:' + idx
                cards[uuid] = key
                totals[key] = counter(int(used)*MIB if used.isdigit() else None, 'nvidia-smi.memory.used')
    if not totals:
        totals['unavailable'] = counter(None, 'nvidia-smi.memory.used', 'gpu_query_unavailable')
    by_role = {role: {key:counter(None, 'nvidia-smi.compute-apps', 'no_attributable_process_sample')
                      for key in totals} for role in groups}
    if wsl:
        for cards_by_role in by_role.values():
            for value in cards_by_role.values():
                value['reason'] = 'wsl_host_pid_mapping_unverified'
        return totals, by_role
    lookup = {pid: role for role, pids in groups.items() for pid in pids}
    used_by = {}
    for row in query('--query-compute-apps=gpu_uuid,pid,used_gpu_memory'):
        if len(row) != 3:
            continue
        uuid, pid, used = (v.strip() for v in row)
        role = lookup.get(int(pid)) if pid.isdigit() else None
        if role and uuid in cards:
            k = role, cards[uuid]
            prev = used_by.get(k, 0)
            used_by[k] = prev + int(used)*MIB if used.isdigit() and prev is not None else None
    for (role, gpu), used in used_by.items():
        by_role[role][gpu] = counter(used, 'nvidia-smi.compute-apps')
    return totals, by_role


def linux_memory(probe, roots, deadline):
    proc = probe.root / 'proc'
    rows = proc_rows(proc, deadline)
    groups = owners(rows, roots)
    total_gpu, gpu = nvidia(probe, deadline, groups, probe._is_wsl())
    components = {}
    for role, pids in groups.items():
        pss = 0 if pids else None
        for pid in pids:
            if time.monotonic() >= deadline:
                pss = None
                break
            path = proc / str(pid)
            values = re.search(r'^Pss:\s+(\d+) kB$', probe._read('/proc/%d/smaps_rollup'%pid), re.M)
            if not values or linux_row(path) != rows[pid]:
                pss = None
                break
            pss += int(values[1])*1024
        root = roots[role]
        stable = bool(root in rows and linux_row(proc / str(root)) == rows[root])
        if not stable or any(linux_row(proc / str(pid)) != rows[pid] for pid in pids):
            pss = None
            gpu[role] = {key:counter(None, 'nvidia-smi.compute-apps', 'process_unavailable_or_changed') for key in total_gpu}
        components[role] = dict(ram=counter(pss, 'proc.smaps_rollup.pss'), gpus=gpu[role],
                                process_instance=('%s:%s'%(root,rows[root][1])) if stable else None)
    mem = dict(re.findall(r'^(MemAvailable|MemTotal):\s+(\d+) kB$', probe._read('/proc/meminfo'), re.M))
    used = (int(mem['MemTotal'])-int(mem['MemAvailable']))*1024 if len(mem)==2 else None
    return components, dict(ram=counter(used,'proc.meminfo.total_minus_available'),gpus=total_gpu)


def mac_memory(probe, roots, deadline):
    def processes():
        rows, rss = {}, {}
        raw = probe._command(['ps','-axo','pid=,ppid=,rss=,lstart='],deadline).decode(errors='replace')
        for line in raw.splitlines():
            fields = line.strip().split(None,3)
            if len(fields)==4 and all(v.isdecimal() for v in fields[:3]):
                pid,parent,kib = map(int,fields[:3])
                rows[pid],rss[pid] = (parent,fields[3]),kib*1024
        return rows,rss
    rows,rss = processes()
    groups = owners(rows,roots)
    unified = platform.machine() == 'arm64'
    raw = probe._command(['vm_stat'],deadline).decode(errors='replace')
    size = re.search(r'page size of (\d+) bytes',raw)
    page = re.search(r'^Pages free:\s+(\d+)\.',raw,re.M)
    physical = probe._command(['sysctl','-n','hw.memsize'],deadline).strip()
    used = int(physical)-int(size[1])*int(page[1]) if physical.isdigit() and size and page else None
    after,_ = processes()
    gpu = {'metal:0':counter(None,'Metal','system_counter_unavailable')}
    parts = {}
    for role,pids in groups.items():
        stable = bool(pids) and all(rows[pid]==after.get(pid) for pid in pids)
        parts[role] = dict(ram=counter(sum(rss[p] for p in pids) if stable else None,'ps.rss_sum'),
                           gpus={'metal:0':counter(None,'Metal','per_process_counter_unavailable')},
                           process_instance=('%s:%s'%(roots[role],rows[roots[role]][1])) if stable else None)
    return parts, dict(ram=counter(used,'hw.memsize_minus_vm_stat_free'),gpus=gpu), unified


def collect_memory(roots, probe=None):
    probe = probe or HardwareProbe()
    deadline = time.monotonic()+1.25
    unified = False
    if probe.system=='Darwin':
        parts, system, unified = mac_memory(probe,roots,deadline)
    elif probe.system=='Linux':
        parts, system = linux_memory(probe,roots,deadline)
    else:
        system = dict(ram=counter(None,'os','unsupported_platform'),gpus={})
        parts = {role:dict(system,process_instance=None) for role in roots}
    return dict(components=parts,system=system,unified_memory=unified,ram_gpu_overlap=unified,
                measured_at=timestamp())
