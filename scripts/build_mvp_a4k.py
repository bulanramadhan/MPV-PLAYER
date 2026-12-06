#!/usr/bin/env python3
"""Build MVP-Infinity Anime4K Custom (standard, arm64-v8a) in Google Colab.

Run from the Colab CLI:
  colab exec -s anime4k-build -f scripts/build_mvp_a4k.py --timeout 0

The script checks out the project's pinned working branch, installs the Android
build prerequisites, builds :app:assembleStandardDebug, verifies the APK, and
copies it to Google Drive when the Colab Drive integration is available.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_URL = "https://github.com/bulanramadhan/MPV-PLAYER.git"
BRANCH = "fix/anime4k-custom-v226"
WORKDIR = Path("/content/MPV-PLAYER")
SDK_ROOT = Path("/content/android-sdk")
APK_OUT = Path("/content/apk-out")
DRIVE_DIR = Path("/content/drive/MyDrive/colab-projects/MVP-Infinity-Anime4K")
APK_NAME = "MVP-Infinity-Anime4K-debug-arm64-v8a.apk"
NDK_VERSION = "27.3.13750724"
CMAKE_VERSION = "3.22.1"
ANDROID_PLATFORM = "platforms;android-37.0"
BUILD_TOOLS = "build-tools;37.0.0"


def run(command: list[str], *, cwd: Path | None = None, env: dict | None = None) -> None:
    print("\n>>>", " ".join(command), flush=True)
    # Capture child output explicitly: some persistent Colab kernels do not
    # forward Gradle's inherited file descriptors into the notebook cell.
    result = subprocess.run(
        command, cwd=cwd, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    output = result.stdout or ""
    if output:
        print(output, end="" if output.endswith("\n") else "\n", flush=True)
    if result.returncode:
        raise subprocess.CalledProcessError(
            result.returncode, command, output=output
        )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_system_packages() -> None:
    run(["apt-get", "update"])
    run([
        "apt-get", "install", "-y",
        "git", "wget", "unzip", "zip", "gperf", "cmake", "ninja-build",
        "pkg-config", "openjdk-17-jdk", "file",
    ])


def install_android_sdk(env: dict[str, str]) -> None:
    SDK_ROOT.mkdir(parents=True, exist_ok=True)
    tools_dir = SDK_ROOT / "cmdline-tools" / "latest"
    sdkmanager = tools_dir / "bin" / "sdkmanager"

    if not sdkmanager.is_file():
        archive = Path("/content/commandlinetools-linux.zip")
        run([
            "wget", "-q",
            "https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip",
            "-O", str(archive),
        ])
        unpack = Path("/content/android-cmdline-tools")
        shutil.rmtree(unpack, ignore_errors=True)
        unpack.mkdir(parents=True)
        run(["unzip", "-q", str(archive), "-d", str(unpack)])
        tools_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(tools_dir, ignore_errors=True)
        shutil.move(str(unpack / "cmdline-tools"), str(tools_dir))
        archive.unlink(missing_ok=True)

    packages = [
        "platform-tools",
        ANDROID_PLATFORM,
        BUILD_TOOLS,
        f"ndk;{NDK_VERSION}",
        f"cmake;{CMAKE_VERSION}",
    ]
    # sdkmanager is a shell launcher; invoking it through bash avoids executable
    # permission issues on mounted or freshly unpacked Colab filesystems.
    # Accept SDK licenses non-interactively before installing packages.
    subprocess.run(
        ["bash", str(sdkmanager), "--sdk_root=" + str(SDK_ROOT), "--licenses"],
        input=("y\n" * 100), text=True, env=env, check=True,
    )
    run(["bash", str(sdkmanager), "--sdk_root=" + str(SDK_ROOT), *packages],
        env=env)


def prepare_repository() -> None:
    if WORKDIR.exists():
        run(["git", "fetch", "--prune", "origin"], cwd=WORKDIR)
        run(["git", "checkout", BRANCH], cwd=WORKDIR)
        run(["git", "pull", "--ff-only", "origin", BRANCH], cwd=WORKDIR)
    else:
        run(["git", "clone", "--branch", BRANCH, "--single-branch", REPO_URL, str(WORKDIR)])
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=WORKDIR, text=True
    ).strip()
    print(f"Checked out {BRANCH} at {head}", flush=True)


def build(env: dict[str, str]) -> Path:
    gradlew = WORKDIR / "gradlew"
    if not gradlew.is_file():
        raise FileNotFoundError(f"Gradle wrapper not found: {gradlew}")
    gradlew.chmod(gradlew.stat().st_mode | 0o111)
    run([str(gradlew), "--version"], cwd=WORKDIR, env=env)
    run([
        str(gradlew),
        ":app:assembleStandardDebug",
        "--no-daemon",
        "--stacktrace",
        "--console=plain",
    ], cwd=WORKDIR, env=env)

    candidates = list((WORKDIR / "app" / "build" / "outputs" / "apk").rglob("*.apk"))
    candidates = [p for p in candidates if "arm64" in p.name.lower()]
    if not candidates:
        raise FileNotFoundError("Build finished but no arm64 APK was found.")
    apk = max(candidates, key=lambda p: p.stat().st_mtime)
    APK_OUT.mkdir(parents=True, exist_ok=True)
    destination = APK_OUT / "app-standard-arm64-v8a-debug.apk"
    shutil.copy2(apk, destination)

    if destination.stat().st_size < 10 * 1024 * 1024:
        raise RuntimeError(f"APK is unexpectedly small: {destination.stat().st_size} bytes")
    run(["file", str(destination)])
    print(f"APK: {destination}", flush=True)
    print(f"Size: {destination.stat().st_size / (1024 * 1024):.1f} MB", flush=True)
    print(f"SHA256: {sha256(destination)}", flush=True)
    return destination


def copy_to_drive(apk: Path) -> None:
    try:
        from google.colab import drive  # type: ignore
    except Exception as exc:
        print(f"Google Colab Drive integration unavailable; APK remains at {apk}: {exc}")
        return
    drive.mount("/content/drive", force_remount=False)
    DRIVE_DIR.mkdir(parents=True, exist_ok=True)
    target = DRIVE_DIR / APK_NAME
    shutil.copy2(apk, target)
    log_target = DRIVE_DIR / f"build-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    log_target.write_text(
        f"Repository: {REPO_URL}\nBranch: {BRANCH}\n"
        f"APK: {target}\nSize: {target.stat().st_size}\nSHA256: {sha256(target)}\n",
        encoding="utf-8",
    )
    print(f"Drive APK: {target}", flush=True)
    print(f"Build metadata: {log_target}", flush=True)


def main() -> int:
    # This script is executed inside a persistent Jupyter kernel by colab exec.
    # Do not parse sys.argv: it belongs to colab_kernel_launcher, not this script.

    log_path = Path("/content/mvp-anime4k-build.log")
    with log_path.open("w", encoding="utf-8") as log:
        original_stdout, original_stderr = sys.stdout, sys.stderr
        class Tee:
            def __init__(self, *streams): self.streams = streams
            def write(self, value):
                for stream in self.streams: stream.write(value)
                return len(value)
            def flush(self):
                for stream in self.streams: stream.flush()
        sys.stdout = Tee(original_stdout, log)
        sys.stderr = Tee(original_stderr, log)
        try:
            install_system_packages()
            env = os.environ.copy()
            env.update({
                "JAVA_HOME": "/usr/lib/jvm/java-17-openjdk-amd64",
                "ANDROID_HOME": str(SDK_ROOT),
                "ANDROID_SDK_ROOT": str(SDK_ROOT),
                "ANDROID_NDK_HOME": str(SDK_ROOT / "ndk" / NDK_VERSION),
                "ANDROID_NDK_ROOT": str(SDK_ROOT / "ndk" / NDK_VERSION),
                "PATH": "/usr/lib/jvm/java-17-openjdk-amd64/bin:"
                        + str(SDK_ROOT / "platform-tools") + ":"
                        + str(SDK_ROOT / "cmdline-tools" / "latest" / "bin")
                        + ":" + os.environ.get("PATH", ""),
            })
            install_android_sdk(env)
            prepare_repository()
            apk = build(env)
            if os.environ.get("MVP_NO_DRIVE") != "1":
                copy_to_drive(apk)
            print("\nBUILD PIPELINE COMPLETED", flush=True)
            return 0
        finally:
            sys.stdout, sys.stderr = original_stdout, original_stderr


if __name__ == "__main__":
    raise SystemExit(main())
