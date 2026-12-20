#!/usr/bin/env python3
"""Run a Blender test profile in isolated processes and retain the evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "scripts/test_profiles.json"
MANIFEST = "blenderskp/blender_manifest.toml"
REQUIRED_BLENDER_VERSION = "5.3"
USER_DIRS = (
    "BLENDER_USER_RESOURCES",
    "BLENDER_USER_CONFIG",
    "BLENDER_USER_SCRIPTS",
    "BLENDER_USER_EXTENSIONS",
    "BLENDER_USER_DATAFILES",
)


def blender_argv(value):
    try:
        argv = json.loads(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use um vetor JSON de argumentos") from exc
    if not isinstance(argv, list) or not argv or not all(
        isinstance(arg, str) and arg and "\0" not in arg for arg in argv
    ):
        raise argparse.ArgumentTypeError("use um vetor JSON de strings não vazias")
    if "/" in argv[0]:
        argv[0] = str(Path(argv[0]).expanduser().absolute())
    if is_flatpak(argv) and (len(argv) < 3 or argv[-1].startswith("-")):
        raise argparse.ArgumentTypeError("termine o comando flatpak run com o ID do aplicativo")
    return argv


def is_flatpak(argv):
    return Path(argv[0]).name == "flatpak" and argv[1:2] == ["run"]


def isolated_command(argv, args, temp, user_dir):
    env = os.environ.copy()
    for name in USER_DIRS:
        env.pop(name, None)
    env["BLENDER_USER_RESOURCES"] = str(user_dir)
    env["BLENDER_USER_CONFIG"] = str(user_dir / "config")
    if is_flatpak(argv):
        options = ["--die-with-parent", f"--filesystem={temp}"]
        options.extend(f"--unset-env={name}" for name in USER_DIRS[2:])
        options.extend(f"--env={name}={env[name]}" for name in USER_DIRS[:2])
        argv = [*argv[:-1], *options, argv[-1]]
    return [*argv, *args], env


def test_args(profile, test, source):
    mode = "--background" if profile["background"] else "--enable-event-simulate"
    return [
        mode, "--factory-startup", "--python-exit-code", "1",
        "--python", str(source / test["script"]),
    ]


def source_snapshot(source, profile):
    for name in ("blenderskp", "app_template"):
        shutil.copytree(
            ROOT / name, source / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.blend[0-9]*", "*.blend@"),
        )
    inputs = ["scripts/run_batch.py", "scripts/test_profiles.json"]
    inputs.extend(test["script"] for test in profile["tests"])
    for name in inputs:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, path)

    hashes = {}
    for path in sorted(source.rglob("*")):
        if path.is_file():
            with path.open("rb") as handle:
                hashes[path.relative_to(source).as_posix()] = hashlib.file_digest(handle, "sha256").hexdigest()
    return hashes


def stop_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def run_process(command, env, cwd, log_path, timeout):
    started = time.monotonic()
    result = {"argv": command, "log": log_path.name, "exit_code": None, "error": None}
    with log_path.open("wb") as log:
        try:
            with subprocess.Popen(
                command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            ) as process:
                try:
                    result["exit_code"] = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    stop_group(process)
                    result.update(exit_code=process.returncode, error=f"timeout ({timeout:g} s)")
                except BaseException:
                    stop_group(process)
                    raise
        except OSError as exc:
            message = f"{type(exc).__name__}: {exc}"
            result["error"] = message
            log.write(f"{message}\n".encode("utf-8"))

    if result["error"] is None and result["exit_code"] != 0:
        result["error"] = f"código de saída {result['exit_code']}"
    result["duration_seconds"] = round(time.monotonic() - started, 3)
    return result


def execute(argv, profile, temp, run_dir, timeout):
    source = temp / "source"
    hashes = source_snapshot(source, profile)
    with (source / MANIFEST).open("rb") as manifest:
        extension_version = tomllib.load(manifest)["version"]

    def launch(args, name):
        user_dir = temp / name
        (user_dir / "config").mkdir(parents=True)
        command, env = isolated_command(argv, args, temp, user_dir)
        return run_process(command, env, source, run_dir / f"{name}.log", timeout)

    probe = launch(["--version"], "blender-version")
    version_log = (run_dir / probe["log"]).read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^Blender ([0-9][^\r\n]*)\r?$", version_log, re.MULTILINE)
    blender_version = match[1].strip() if match else None
    if probe["error"] is None:
        if blender_version is None:
            probe["error"] = "versão do Blender ausente"
        elif not re.match(rf"{re.escape(REQUIRED_BLENDER_VERSION)}(?=\.|\s|$)", blender_version):
            probe["error"] = f"Blender {REQUIRED_BLENDER_VERSION} exigido, encontrado {blender_version}"

    results = []
    selected = profile["tests"]
    runnable = selected if probe["error"] is None else []
    for number, test in enumerate(runnable, start=1):
        name = f"{number:02}-{Path(test['script']).stem}"
        result = launch(test_args(profile, test, source), name)
        with (run_dir / result["log"]).open("r", encoding="utf-8", errors="replace") as log:
            marker_found = any(line.strip() == test["marker"] for line in log)
        if result["error"] is None and not marker_found:
            result["error"] = "marcador final ausente"
        result.update(test, marker_found=marker_found, passed=result["error"] is None)
        results.append(result)

    return {
        "blender_version": blender_version,
        "version_probe": probe,
        "extension_version": extension_version,
        "sha256": hashes,
        "selected_tests": [test["script"] for test in selected],
        "tests": results,
        "passed": probe["error"] is None and all(result["passed"] for result in results),
    }


def write_reports(run_dir, summary):
    (run_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    probe = summary["version_probe"]
    result = "Aprovado" if summary["passed"] else "Falhou"
    lines = [
        f"# {summary['profile']} · {result}",
        "",
        f"- BlenderSKP {summary['extension_version']}",
        f"- Blender {summary['blender_version'] or '(versão indisponível)'} ([log]({probe['log']}))",
        f"- Duração do lote {summary['duration_seconds']:g} s",
        "- [Comandos, resultados e SHA-256](summary.json)",
    ]
    if probe["error"]:
        lines.append(f"- Consulta de versão falhou ({probe['error']})")
        lines.append(f"- Foram executados 0 de {len(summary['selected_tests'])} testes selecionados")
    lines.append("")
    for test in summary["tests"]:
        status = "PASS" if test["passed"] else f"FALHA ({test['error']})"
        lines.append(f"- {status} · [{test['script']}]({test['log']}) · {test['duration_seconds']:g} s")
    (run_dir / "resumo.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    profiles = json.loads(PROFILES.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=profiles)
    parser.add_argument(
        "--test", action="append", default=[], metavar="NOME",
        help="execute apenas o script indicado, com ou sem .py (repetível)",
    )
    parser.add_argument(
        "--blender-json", type=blender_argv, default='["flatpak", "run", "org.blender.Blender"]',
        metavar="ARGV",
    )
    parser.add_argument("--output", type=Path, default=Path(tempfile.gettempdir()) / "blenderskp-batches")
    parser.add_argument("--timeout", type=float, default=120, metavar="SEGUNDOS")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        if args.test:
            parser.error("--test exige --profile para planejar ou executar testes")
        for name, profile in profiles.items():
            mode = "headless" if profile["background"] else "GUI"
            print(f"{name} ({mode})")
            for test in profile["tests"]:
                print(f"  {test['script']}")
        return 0
    if args.profile is None:
        parser.error("informe --profile ou --list")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout deve ser positivo e finito")

    profile = profiles[args.profile]
    if args.test:
        aliases = {}
        for test in profile["tests"]:
            script = Path(test["script"])
            aliases[script.name] = aliases[script.stem] = test["script"]
        unknown = sorted(set(args.test) - aliases.keys())
        if unknown:
            parser.error(f"testes desconhecidos no perfil {args.profile}: {', '.join(unknown)}")
        selected = {aliases[name] for name in args.test}
        profile = {**profile, "tests": [test for test in profile["tests"] if test["script"] in selected]}
    if args.dry_run:
        temp = Path("<temporário>")
        planned = [["--version"]]
        planned.extend(test_args(profile, test, temp / "source") for test in profile["tests"])
        for number, arguments in enumerate(planned):
            command, _ = isolated_command(args.blender_json, arguments, temp, temp / f"<config-{number}>")
            print(json.dumps(command, ensure_ascii=False))
        return 0
    if os.name != "posix":
        parser.error("a execução dos testes exige POSIX para encerrar o grupo em caso de timeout")

    started = time.monotonic()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.output.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix=f"{timestamp}-{args.profile}-", dir=args.output.resolve()))
    # O Flatpak tem seu próprio /tmp. A pasta no home pode ser exposta pelo host.
    temp_base = Path.home() / ".cache" / "blenderskp-batch"
    temp_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=temp_base) as temp:
        summary = execute(args.blender_json, profile, Path(temp), run_dir, args.timeout)
    summary.update(
        profile=args.profile, started_utc=timestamp, timeout_seconds=args.timeout,
        duration_seconds=round(time.monotonic() - started, 3),
    )
    write_reports(run_dir, summary)
    passed = sum(test["passed"] for test in summary["tests"])
    status = "PASS" if summary["passed"] else "FALHA"
    print(f"{status} · {args.profile} · {passed}/{len(summary['selected_tests'])} · {run_dir / 'resumo.md'}")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
