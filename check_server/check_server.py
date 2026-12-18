#!/usr/bin/env python3
"""
Комплексная проверка сервера перед добавлением как ноды Remnawave.
# apt install iperf3 && iperf3 -s
Запускается с вашей машины (рабочая станция или сервер панели) и проверяет
доступность, задержку, потери пакетов, MTU, порты и пропускную способность.

Примеры:
    python check_server.py
    python check_server.py 203.0.113.10
    python check_server.py vpn-node.example.com --node-port 2222 --panel-ip 198.51.100.5
"""

from __future__ import annotations

import argparse
import ipaddress
import platform
import re
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urlparse

import requests
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

REMNANODE_DEFAULT_PORT = 2222
COMMON_VPN_PORTS = (80, 443, 8443, 2053, 2083, 2087, 2096, 8080, 8880, 1080, 5201)
IP_API_URL = "http://ip-api.com/json/{host}?fields=status,message,country,countryCode,regionName,city,isp,org,as,reverse,query"


@dataclass
class CheckResult:
    name: str
    status: str  # ok | warn | fail | skip
    summary: str
    details: list[str] = field(default_factory=list)


@dataclass
class ServerReport:
    target: str
    resolved_ip: str
    results: list[CheckResult] = field(default_factory=list)

    def add(self, result: CheckResult) -> None:
        self.results.append(result)


def is_windows() -> bool:
    return platform.system().lower() == "windows"


def resolve_target(host: str) -> str:
    try:
        return socket.gethostbyname(host.strip())
    except socket.gaierror as exc:
        raise SystemExit(f"Не удалось разрешить адрес «{host}»: {exc}") from exc


def validate_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def console_encoding() -> str:
    if is_windows():
        return "cp866"
    return "utf-8"


def run_command(cmd: list[str], timeout: float = 60.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
        )
        encoding = console_encoding()
        stdout = proc.stdout.decode(encoding, errors="replace")
        stderr = proc.stderr.decode(encoding, errors="replace")
        return proc.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"
    except FileNotFoundError:
        return -1, "", "not_found"


def status_from_threshold(
    value: float,
    ok_max: float,
    warn_max: float,
    lower_is_better: bool = True,
) -> str:
    if lower_is_better:
        if value <= ok_max:
            return "ok"
        if value <= warn_max:
            return "warn"
        return "fail"
    if value >= ok_max:
        return "ok"
    if value >= warn_max:
        return "warn"
    return "fail"


def check_dns(report: ServerReport, host: str, ip: str) -> None:
    details: list[str] = []
    if validate_ip(host):
        details.append("Введён IP-адрес, DNS-резолв не требуется.")
        try:
            hostname, _, _ = socket.gethostbyaddr(ip)
            details.append(f"Обратный DNS (PTR): {hostname}")
        except (socket.herror, socket.gaierror):
            details.append("Обратный DNS (PTR): не настроен.")
        report.add(CheckResult("DNS", "ok", f"IP {ip}", details))
        return

    details.append(f"Домен «{host}» -> {ip}")
    try:
        hostname, _, _ = socket.gethostbyaddr(ip)
        details.append(f"Обратный PTR: {hostname}")
    except (socket.herror, socket.gaierror):
        details.append("Обратный PTR: не найден.")
    report.add(CheckResult("DNS", "ok", f"Резолв успешен -> {ip}", details))


def check_geo(report: ServerReport, ip: str) -> None:
    try:
        resp = requests.get(IP_API_URL.format(host=ip), timeout=8)
        data = resp.json()
    except requests.RequestException as exc:
        report.add(CheckResult("Геолокация", "skip", "Не удалось получить данные", [str(exc)]))
        return

    if data.get("status") != "success":
        report.add(
            CheckResult(
                "Геолокация",
                "skip",
                data.get("message", "ошибка API"),
                [],
            )
        )
        return

    location = f"{data.get('city', '?')}, {data.get('regionName', '?')}, {data.get('country', '?')}"
    isp = data.get("isp") or data.get("org") or "?"
    asn = data.get("as") or "?"
    details = [f"Провайдер: {isp}", f"ASN: {asn}", f"Reverse: {data.get('reverse') or '—'}"]
    report.add(CheckResult("Геолокация", "ok", location, details))


def parse_ping_windows(output: str) -> tuple[list[float], float]:
    rtts: list[float] = []
    for match in re.finditer(r"(?:time|время)\s*[=<]\s*(\d+)\s*(?:ms|мс)", output, re.IGNORECASE):
        rtts.append(float(match.group(1)))

    reply_lines = len(re.findall(r"\bTTL=\d+", output, re.IGNORECASE))
    if len(rtts) < reply_lines:
        rtts.extend([0.5] * (reply_lines - len(rtts)))

    sent_match = re.search(r"(?:Sent|отправлено)\s*=\s*(\d+)", output, re.IGNORECASE)
    recv_match = re.search(r"(?:Received|получено)\s*=\s*(\d+)", output, re.IGNORECASE)
    if sent_match and recv_match:
        sent = int(sent_match.group(1))
        received = int(recv_match.group(1))
        loss = ((sent - received) / sent * 100) if sent else 100.0
        return rtts, loss

    loss_match = re.search(r"(\d+)\s*%\s*(?:loss|потерь)", output, re.IGNORECASE)
    loss = float(loss_match.group(1)) if loss_match else 100.0
    return rtts, loss


def parse_ping_unix(output: str) -> tuple[list[float], float]:
    rtts: list[float] = []
    for match in re.finditer(r"time[=<]([\d.]+)\s*ms", output, re.IGNORECASE):
        rtts.append(float(match.group(1)))
    loss_match = re.search(r"(\d+(?:\.\d+)?)%\s*packet loss", output, re.IGNORECASE)
    loss = float(loss_match.group(1)) if loss_match else 100.0
    return rtts, loss


def check_ping(report: ServerReport, ip: str, count: int) -> list[float]:
    if is_windows():
        cmd = ["ping", "-n", str(count), "-w", "2000", ip]
    else:
        cmd = ["ping", "-c", str(count), "-W", "2", ip]

    code, stdout, stderr = run_command(cmd, timeout=count * 3 + 10)
    output = stdout + stderr

    if code != 0 and "TTL" not in output and "ttl" not in output.lower():
        report.add(
            CheckResult(
                "ICMP Ping",
                "fail",
                "Хост не отвечает на ping",
                [output.strip() or stderr.strip() or "Нет ответа"],
            )
        )
        return []

    parser = parse_ping_windows if is_windows() else parse_ping_unix
    rtts, loss = parser(output)

    if not rtts:
        report.add(
            CheckResult(
                "ICMP Ping",
                "fail" if loss >= 100 else "warn",
                f"Потери пакетов: {loss:.0f}%",
                [output.strip()],
            )
        )
        return []

    avg = statistics.mean(rtts)
    jitter = statistics.pstdev(rtts) if len(rtts) > 1 else 0.0
    loss_status = status_from_threshold(loss, 0, 2, lower_is_better=True)
    latency_status = status_from_threshold(avg, 80, 200, lower_is_better=True)
    overall = "fail" if "fail" in (loss_status, latency_status) else (
        "warn" if "warn" in (loss_status, latency_status) else "ok"
    )

    details = [
        f"Отправлено/получено: {len(rtts)}/{count}",
        f"Потери: {loss:.1f}%",
        f"RTT min/avg/max: {min(rtts):.1f} / {avg:.1f} / {max(rtts):.1f} ms",
        f"Джиттер (σ): {jitter:.1f} ms",
    ]
    report.add(
        CheckResult(
            "ICMP Ping",
            overall,
            f"avg {avg:.1f} ms, потери {loss:.1f}%",
            details,
        )
    )
    return rtts


def ping_with_size(ip: str, size: int) -> bool:
    if is_windows():
        cmd = ["ping", "-n", "1", "-f", "-l", str(size), "-w", "1500", ip]
    else:
        cmd = ["ping", "-c", "1", "-M", "do", "-s", str(size), ip]
    code, stdout, stderr = run_command(cmd, timeout=8)
    text = (stdout + stderr).lower()
    if is_windows():
        return code == 0 and "fragment" not in text and "general failure" not in text
    return code == 0 and "frag needed" not in text and "message too long" not in text


def check_mtu(report: ServerReport, ip: str) -> None:
    # ICMP header 8 + IP header 20; payload sizes below are for ping -s / -l
    if is_windows():
        low, high = 1200, 1472
    else:
        low, high = 1200, 1472

    best = low
    while low <= high:
        mid = (low + high) // 2
        if ping_with_size(ip, mid):
            best = mid
            low = mid + 1
        else:
            high = mid - 1

    if is_windows():
        path_mtu = best + 28
    else:
        path_mtu = best + 28

    status = "ok" if path_mtu >= 1400 else ("warn" if path_mtu >= 1280 else "fail")
    details = [
        f"Максимальный безфрагментный ICMP payload: {best} байт",
        "Для VPN рекомендуется path MTU ≥ 1400 (лучше 1500).",
        "При MTU < 1400 возможны проблемы с QUIC/TLS и высокой нагрузкой.",
    ]
    report.add(CheckResult("Path MTU", status, f"~{path_mtu} байт", details))


def tcp_probe(ip: str, port: int, timeout: float = 2.0) -> tuple[bool, float | None, str | None]:
    start = time.perf_counter()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((ip, port))
        elapsed_ms = (time.perf_counter() - start) * 1000
        banner = None
        try:
            sock.settimeout(0.5)
            data = sock.recv(128)
            if data:
                banner = data.decode("utf-8", errors="replace").strip()[:80]
        except OSError:
            pass
        return True, elapsed_ms, banner
    except OSError:
        return False, None, None
    finally:
        sock.close()


def scan_ports(ip: str, ports: Iterable[int], workers: int = 32) -> dict[int, tuple[bool, float | None, str | None]]:
    unique_ports = sorted(set(ports))
    results: dict[int, tuple[bool, float | None, str | None]] = {}

    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_map = {executor.submit(tcp_probe, ip, port): port for port in unique_ports}
        for future in as_completed(future_map):
            port = future_map[future]
            results[port] = future.result()
    return results


def check_ports(
    report: ServerReport,
    ip: str,
    node_port: int,
    extra_ports: list[int],
    panel_ip: str | None,
) -> dict[int, tuple[bool, float | None, str | None]]:
    ports = [node_port, *COMMON_VPN_PORTS, *extra_ports]
    if panel_ip and validate_ip(panel_ip):
        # Порт ноды критичен именно для панели; отдельно не дублируем скан.
        pass

    scan = scan_ports(ip, ports)
    open_ports = [p for p, (ok, _, _) in scan.items() if ok]
    node_open = scan.get(node_port, (False, None, None))[0]

    details: list[str] = []
    for port in sorted(scan):
        ok, latency, banner = scan[port]
        label = []
        if port == node_port:
            label.append("NODE_PORT")
        if ok:
            line = f"TCP {port}: ОТКРЫТ ({latency:.0f} ms)"
            if banner:
                line += f" — {banner}"
            if label:
                line += f" [{', '.join(label)}]"
            details.append(line)

    closed = [p for p in sorted(scan) if not scan[p][0]]
    if closed:
        details.append("Закрыты: " + ", ".join(str(p) for p in closed))

    if node_open:
        status = "ok"
        summary = f"NODE_PORT {node_port} доступен"
    else:
        status = "warn"
        summary = f"NODE_PORT {node_port} закрыт с этой машины"
        details.append(
            "Для Remnawave NODE_PORT должен быть доступен с IP панели "
            "(firewall: разрешить только panel IP)."
        )

    if not any(scan[p][0] for p in COMMON_VPN_PORTS):
        details.append(
            "Типичные VPN-порты (80/443/…) закрыты — это нормально до установки Xray, "
            "но проверьте inbounds в Config Profile."
        )
    elif len(open_ports) >= 8:
        details.append(
            "Открыто много портов одновременно — возможен CDN/прокси перед сервером. "
            "Проверяйте именно IP ноды, а не фронт Cloudflare."
        )

    report.add(CheckResult("TCP-порты", status, summary, details))
    return scan


def check_tcp_latency(report: ServerReport, ip: str, port: int, samples: int = 40) -> None:
    latencies: list[float] = []
    failures = 0
    for _ in range(samples):
        ok, latency, _ = tcp_probe(ip, port, timeout=3.0)
        if ok and latency is not None:
            latencies.append(latency)
        else:
            failures += 1
        time.sleep(0.05)

    if not latencies:
        report.add(
            CheckResult(
                "TCP-задержка",
                "fail",
                f"Порт {port} недоступен",
                [f"Неудачных попыток: {failures}/{samples}"],
            )
        )
        return

    avg = statistics.mean(latencies)
    jitter = statistics.pstdev(latencies) if len(latencies) > 1 else 0.0
    loss_pct = failures / samples * 100
    latency_status = status_from_threshold(avg, 100, 250)
    jitter_status = status_from_threshold(jitter, 15, 40)
    loss_status = status_from_threshold(loss_pct, 1, 5)
    overall = max(
        (latency_status, jitter_status, loss_status),
        key=lambda s: {"ok": 0, "warn": 1, "fail": 2}[s],
    )

    details = [
        f"Порт: {port}",
        f"Успешных замеров: {len(latencies)}/{samples}",
        f"TCP connect min/avg/max: {min(latencies):.1f} / {avg:.1f} / {max(latencies):.1f} ms",
        f"Джиттер: {jitter:.1f} ms",
        f"Потери соединений: {loss_pct:.1f}%",
    ]
    report.add(CheckResult("TCP-задержка", overall, f"avg {avg:.1f} ms на :{port}", details))


def check_tls(report: ServerReport, ip: str, port: int = 443) -> None:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    try:
        with socket.create_connection((ip, port), timeout=4) as raw:
            with context.wrap_socket(raw, server_hostname=ip) as tls:
                cipher = tls.cipher()
                version = tls.version()
                cert = tls.getpeercert()
                subject = dict(x[0] for x in cert.get("subject", ())) if cert else {}
                cn = subject.get("commonName", "—")
    except OSError as exc:
        report.add(CheckResult("TLS", "skip", f"Порт {port} без TLS", [str(exc)]))
        return

    details = [
        f"Версия: {version}",
        f"Cipher: {cipher[0] if cipher else '—'}",
        f"CN сертификата: {cn}",
    ]
    report.add(CheckResult("TLS", "ok", f"TLS на :{port}", details))


def measure_http_throughput(url: str, duration_sec: float = 5.0) -> tuple[float, int]:
    start = time.perf_counter()
    total_bytes = 0
    deadline = start + duration_sec

    with requests.get(url, stream=True, timeout=10, verify=False) as resp:
        resp.raise_for_status()
        for chunk in resp.iter_content(chunk_size=256 * 1024):
            if not chunk:
                continue
            total_bytes += len(chunk)
            if time.perf_counter() >= deadline:
                break

    elapsed = time.perf_counter() - start
    if elapsed <= 0:
        return 0.0, total_bytes
    mbps = (total_bytes * 8) / elapsed / 1_000_000
    return mbps, total_bytes


def check_bandwidth(
    report: ServerReport,
    ip: str,
    port_scan: dict[int, tuple[bool, float | None, str | None]],
    test_url: str | None,
    duration: int,
) -> None:
    details: list[str] = []
    best_mbps = 0.0

    if shutil.which("iperf3"):
        if port_scan.get(5201, (False,))[0]:
            code, stdout, stderr = run_command(
                ["iperf3", "-c", ip, "-p", "5201", "-t", str(min(duration, 10)), "-f", "m"],
                timeout=duration + 15,
            )
            if code == 0:
                for line in stdout.splitlines():
                    if "receiver" in line.lower() or "sender" in line.lower():
                        details.append(line.strip())
                    match = re.search(r"([\d.]+)\s+Mbits/sec", line)
                    if match:
                        best_mbps = max(best_mbps, float(match.group(1)))
            else:
                details.append(f"iperf3: {stderr.strip() or stdout.strip()}")
        else:
            details.append("iperf3 найден локально, но порт 5201 на сервере закрыт.")
    else:
        details.append("iperf3 не установлен — пропуск нативного теста пропускной способности.")

    candidate_urls: list[str] = []
    if test_url:
        candidate_urls.append(test_url)
    else:
        for port in (443, 80, 8080, 8443):
            if port_scan.get(port, (False,))[0]:
                scheme = "https" if port in (443, 8443) else "http"
                candidate_urls.append(f"{scheme}://{ip}:{port}/")

    for url in candidate_urls:
        try:
            mbps, nbytes = measure_http_throughput(url, duration_sec=min(duration, 8))
            if nbytes > 0:
                details.append(f"HTTP {url}: ~{mbps:.1f} Mbps ({nbytes // 1024} KiB за замер)")
                best_mbps = max(best_mbps, mbps)
                break
        except requests.RequestException as exc:
            details.append(f"HTTP {url}: {exc}")

    if best_mbps <= 0:
        details.append(
            "Пропускную способность не удалось измерить без агента на сервере. "
            "Для точного теста установите на ноде: apt install iperf3 && iperf3 -s "
            "и откройте TCP 5201 только для вашего IP."
        )
        report.add(CheckResult("Пропускная способность", "skip", "Нет данных", details))
        return

    measured_via_iperf = any("Mbits/sec" in line for line in details)
    if measured_via_iperf:
        status = status_from_threshold(best_mbps, 500, 100, lower_is_better=False)
    else:
        # HTTP-замер без файла на сервере даёт только ориентир, не провал.
        status = status_from_threshold(best_mbps, 500, 50, lower_is_better=False)
        if status == "fail":
            status = "warn"
        details.append("HTTP-замер неточный — для production используйте iperf3.")
    report.add(
        CheckResult(
            "Пропускная способность",
            status,
            f"~{best_mbps:.0f} Mbps",
            details,
        )
    )


def check_traceroute(report: ServerReport, ip: str) -> None:
    if is_windows():
        cmd = ["tracert", "-d", "-w", "2000", ip]
    else:
        cmd = ["traceroute", "-n", "-w", "2", "-q", "1", ip]

    code, stdout, stderr = run_command(cmd, timeout=120)
    output = stdout or stderr
    lines = [line.strip() for line in output.splitlines() if line.strip()]

    hop_count = 0
    timeouts = 0
    for line in lines[1:]:
        if re.search(r"\*|\btimed out\b|request timed out", line, re.IGNORECASE):
            timeouts += 1
        if re.search(r"\d+\.\d+\.\d+\.\d+", line):
            hop_count += 1

    status = "ok" if timeouts == 0 else ("warn" if timeouts <= 2 else "fail")
    details = lines[:25]
    if len(lines) > 25:
        details.append(f"… ещё {len(lines) - 25} строк")

    report.add(
        CheckResult(
            "Трассировка",
            status if code in (0, 1) else "warn",
            f"~{hop_count} хопов, таймаутов: {timeouts}",
            details,
        )
    )


def check_remnawave_requirements(report: ServerReport) -> None:
    details = [
        "Минимум для Remnawave Node: 1 vCPU, 1 GB RAM, Docker + Docker Compose.",
        "Режим сети контейнера: network_mode: host.",
        f"NODE_PORT (по умолчанию {REMNANODE_DEFAULT_PORT}) — API для панели, закрыть в firewall для всех кроме IP панели.",
        "Для плагинов (Torrent Blocker и др.): cap_add: NET_ADMIN, ulimits nofile ≥ 1048576.",
        "Xray под нагрузкой потребляет заметно CPU/RAM — закладывайте запас под пиковый трафик.",
    ]
    report.add(CheckResult("Требования Remnawave", "ok", "Справка", details))


def build_verdict(report: ServerReport) -> tuple[str, list[str]]:
    notes: list[str] = []
    fails = [r for r in report.results if r.status == "fail"]
    warns = [r for r in report.results if r.status == "warn"]

    if fails:
        verdict = "Не рекомендуется"
        notes.append("Есть критические проблемы: " + ", ".join(r.name for r in fails))
    elif warns:
        verdict = "Условно подходит"
        notes.append("Есть предупреждения: " + ", ".join(r.name for r in warns))
    else:
        verdict = "Подходит для тестовой интеграции"
        notes.append("Базовые сетевые проверки пройдены.")

    node_port_result = next((r for r in report.results if r.name == "TCP-порты"), None)
    if node_port_result and node_port_result.status != "ok":
        notes.append(
            "Перед добавлением в панель установите remnawave/node и откройте NODE_PORT для IP панели."
        )

    ping_result = next((r for r in report.results if r.name == "ICMP Ping"), None)
    if ping_result and ping_result.status == "fail":
        notes.append("Высокие потери или недоступность ICMP — проверьте маршрут и firewall.")

    bw_result = next((r for r in report.results if r.name == "Пропускная способность"), None)
    if bw_result and bw_result.status == "skip":
        notes.append(
            "Пропускную способность не измерили — для production-ноды запустите iperf3 между панелью и нодой."
        )

    return verdict, notes


def print_report(report: ServerReport) -> None:
    status_style = {"ok": "green", "warn": "yellow", "fail": "red", "skip": "dim"}

    console.print()
    console.print(
        Panel.fit(
            f"[bold]Проверка сервера[/bold]\n{report.target} -> {report.resolved_ip}",
            border_style="cyan",
        )
    )

    table = Table(show_header=True, header_style="bold")
    table.add_column("Проверка", style="cyan", no_wrap=True)
    table.add_column("Статус", no_wrap=True)
    table.add_column("Итог")

    for result in report.results:
        style = status_style.get(result.status, "white")
        label = {"ok": "OK", "warn": "WARN", "fail": "FAIL", "skip": "SKIP"}[result.status]
        table.add_row(result.name, Text(label, style=style), result.summary)

    console.print(table)

    for result in report.results:
        if not result.details:
            continue
        console.print(f"\n[bold]{result.name}[/bold]")
        for line in result.details:
            console.print(f"  • {line}")

    verdict, notes = build_verdict(report)
    console.print()
    verdict_style = "green" if "Подходит" in verdict and "Условно" not in verdict else (
        "yellow" if "Условно" in verdict else "red"
    )
    body = "\n".join(f"• {n}" for n in notes)
    console.print(Panel(body, title=f"[{verdict_style}]Вердикт: {verdict}[/{verdict_style}]", border_style=verdict_style))


def parse_ports(raw: str | None) -> list[int]:
    if not raw:
        return []
    ports: list[int] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        value = int(chunk)
        if not 1 <= value <= 65535:
            raise argparse.ArgumentTypeError(f"Некорректный порт: {value}")
        ports.append(value)
    return ports


def prompt_target() -> str:
    console.print("[bold]Проверка сервера для ноды Remnawave[/bold]")
    console.print("Введите IP-адрес или доменное имя сервера.\n")
    while True:
        value = console.input("[cyan]Адрес сервера[/cyan]: ").strip()
        if value:
            return value
        console.print("[red]Адрес не может быть пустым.[/red]")


def main(argv: list[str] | None = None) -> int:
    if is_windows():
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if callable(reconfigure):
                try:
                    reconfigure(encoding="utf-8")
                except Exception:
                    pass

    parser = argparse.ArgumentParser(description="Комплексная проверка сервера для Remnawave Node")
    parser.add_argument("host", nargs="?", help="IP или домен сервера")
    parser.add_argument("--node-port", type=int, default=REMNANODE_DEFAULT_PORT, help="NODE_PORT Remnawave")
    parser.add_argument("--panel-ip", help="IP панели (для справки в отчёте)")
    parser.add_argument("--extra-ports", type=parse_ports, help="Доп. порты через запятую")
    parser.add_argument("--ping-count", type=int, default=20, help="Число ICMP-запросов")
    parser.add_argument("--bandwidth-seconds", type=int, default=8, help="Длительность HTTP/iperf замера")
    parser.add_argument("--test-url", help="URL для замера скорости (например http://IP/file.bin)")
    parser.add_argument("--skip-trace", action="store_true", help="Пропустить traceroute")
    parser.add_argument("--json", action="store_true", help="Вывести JSON вместо таблицы")
    args = parser.parse_args(argv)

    host = args.host or prompt_target()
    ip = resolve_target(host)

    if args.panel_ip and not validate_ip(args.panel_ip):
        console.print("[yellow]panel-ip не похож на IP — значение будет только в справке.[/yellow]")

    try:
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except ImportError:
        pass

    report = ServerReport(target=host, resolved_ip=ip)

    with console.status("[bold green]Выполняю проверки…"):
        check_dns(report, host, ip)
        check_geo(report, ip)
        check_remnawave_requirements(report)
        rtts = check_ping(report, ip, args.ping_count)
        check_mtu(report, ip)
        port_scan = check_ports(report, ip, args.node_port, args.extra_ports or [], args.panel_ip)

        latency_port = args.node_port
        open_for_latency = [p for p, (ok, _, _) in port_scan.items() if ok]
        if latency_port not in open_for_latency and open_for_latency:
            latency_port = open_for_latency[0]
        check_tcp_latency(report, ip, latency_port)

        if port_scan.get(443, (False,))[0]:
            check_tls(report, ip, 443)
        check_bandwidth(report, ip, port_scan, args.test_url, args.bandwidth_seconds)

        if not args.skip_trace:
            check_traceroute(report, ip)

    if args.json:
        payload = {
            "target": report.target,
            "ip": report.resolved_ip,
            "verdict": build_verdict(report)[0],
            "checks": [
                {
                    "name": r.name,
                    "status": r.status,
                    "summary": r.summary,
                    "details": r.details,
                }
                for r in report.results
            ],
            "ping_samples_ms": rtts,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_report(report)

    has_fail = any(r.status == "fail" for r in report.results)
    return 1 if has_fail else 0


if __name__ == "__main__":
    sys.exit(main())
