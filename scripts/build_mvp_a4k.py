#!/usr/bin/env python3
"""Verbose, resumable-friendly Colab builder for MVP-Infinity Anime4K Custom.

Run:
  colab exec -s anime4k-build -f ~/build_mvp_a4k.py --timeout 0

The script intentionally follows app/build.gradle.kts for SDK/NDK versions.
It streams every subprocess line to the notebook and to a persistent log.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_URL = "https://github.com/bulanramadhan/MPV-PLAYER.git"
BRANCH = "fix/anime4k-custom-v226"
WORKDIR = Path("/content/MPV-PLAYER")
SDK_ROOT = Path("/content/android-sdk")
APK_OUT = Path("/content/apk-out")
DRIVE_DIR = Path("/content/drive/MyDrive/colab-projects/MVP-Infinity-Anime4K")
APK_NAME = "MVP-Infinity-Anime4K-debug-arm64-v8a.apk"

# Keep these synchronized with app/build.gradle.kts.
NDK_VERSION = "27.3.13750724"
CMAKE_VERSION = "3.22.1"
ANDROID_PLATFORM = "platforms;android-37.0"
BUILD_TOOLS = "build-tools;37.0.0"

LOG_PATH = Path("/content/mvp-anime4k-build.log")
CURRENT_LOG = None
STEP_NUMBER = 0


def log(message: str = "") -> None:
    print(message, flush=True)
    if CURRENT_LOG:
        CURRENT_LOG.write(message + "\n")
        CURRENT_LOG.flush()


def section(title: str) -> float:
    global STEP_NUMBER
    STEP_NUMBER += 1
    log("")
    log("=" * 76)
    log(f"[{STEP_NUMBER:02d}] {title}")
    log("=" * 76)
    return time.monotonic()


def done(start: float, title: str) -> None:
    log(f"[OK] {title} — selesai dalam {time.monotonic() - start:.1f} detik")


def run(command: list[str], *, cwd: Path | None = None,
        env: dict[str, str] | None = None, input_text: str | None = None) -> str:
    """Run command, stream combined output live, and retain complete output."""
    shown = " ".join(str(x) for x in command)
    log(f"$ {shown}")
    if cwd:
        log(f"  cwd: {cwd}")
    started = time.monotonic()
    proc = subprocess.Popen(
        command, cwd=cwd, env=env, text=True,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1,
    )
    if input_text is not None:
        assert proc.stdin is not None
        proc.stdin.write(input_text)
        proc.stdin.close()

    captured: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        captured.append(line)
        # Avoid blank-line spam while preserving Gradle/compiler diagnostics.
        sys.stdout.write(line)
        sys.stdout.flush()
        if CURRENT_LOG:
            CURRENT_LOG.write(line)
            CURRENT_LOG.flush()

    code = proc.wait()
    elapsed = time.monotonic() - started
    output = "".join(captured)
    if code:
        log(f"\n[FAILED] exit code={code}, durasi={elapsed:.1f} detik")
        log_diagnostics(output)
        raise subprocess.CalledProcessError(code, command, output=output)
    log(f"[COMMAND OK] {elapsed:.1f} detik")
    return output


def log_diagnostics(output: str) -> None:
    lines = output.splitlines()
    markers = (
        "What went wrong:", "Execution failed for task", "A problem occurred",
        "Could not", "Caused by:", "error:", "fatal error:", "FAILURE:",
        "NDK", "CMake Error", "ninja: build stopped",
    )
    selected = set()
    for i, line in enumerate(lines):
        if any(marker.lower() in line.lower() for marker in markers):
            for j in range(max(0, i - 2), min(len(lines), i + 7)):
                selected.add(j)
    if selected:
        log("\n--- RINGKASAN DIAGNOSTIK (baris terkait) ---")
        last = -2
        for i in sorted(selected):
            if i > last + 1:
                log("...")
            log(f"{i + 1}: {lines[i]}")
            last = i
    log("\n--- 100 BARIS TERAKHIR OUTPUT PERINTAH ---")
    for i, line in enumerate(lines[-100:], start=max(1, len(lines) - 99)):
        log(f"{i}: {line}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_system_packages() -> None:
    start = section("Persiapan paket Linux dan Java")
    run(["apt-get", "update"])
    run([
        "apt-get", "install", "-y",
        "git", "wget", "unzip", "zip", "gperf", "cmake", "ninja-build",
        "pkg-config", "openjdk-17-jdk", "file",
    ])
    done(start, "Paket Linux dan Java siap")


def install_android_sdk(env: dict[str, str]) -> None:
    start = section("Persiapan Android SDK / NDK / CMake")
    SDK_ROOT.mkdir(parents=True, exist_ok=True)
    tools_dir = SDK_ROOT / "cmdline-tools" / "latest"
    sdkmanager = tools_dir / "bin" / "sdkmanager"

    if not sdkmanager.is_file():
        log("[INFO] Android command-line tools belum ada; mengunduh...")
        archive = Path("/content/commandlinetools-linux.zip")
        run([
            "wget", "--show-progress",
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
    else:
        log("[INFO] Command-line tools sudah tersedia; gunakan cache.")

    packages = [
        "platform-tools", ANDROID_PLATFORM, BUILD_TOOLS,
        f"ndk;{NDK_VERSION}", f"cmake;{CMAKE_VERSION}",
    ]
    log("[INFO] Versi yang diminta project:")
    log(f"       compileSdk = 37 ({ANDROID_PLATFORM})")
    log(f"       buildTools = {BUILD_TOOLS}")
    log(f"       ndkVersion = {NDK_VERSION}")
    log(f"       cmake = {CMAKE_VERSION}")
    log("[INFO] Menerima lisensi Android SDK...")
    run(
        ["bash", str(sdkmanager), "--sdk_root=" + str(SDK_ROOT), "--licenses"],
        env=env, input_text="y\n" * 100,
    )
    log("[INFO] Memastikan paket SDK terpasang...")
    run(["bash", str(sdkmanager), "--sdk_root=" + str(SDK_ROOT), *packages], env=env)
    for item in [
        SDK_ROOT / "platforms" / "android-37.0",
        SDK_ROOT / "build-tools" / "37.0.0",
        SDK_ROOT / "ndk" / NDK_VERSION,
        SDK_ROOT / "cmake" / CMAKE_VERSION,
    ]:
        if not item.exists():
            raise RuntimeError(f"Paket SDK tidak ditemukan setelah instalasi: {item}")
        log(f"[CHECK OK] {item}")
    done(start, "Android SDK / NDK / CMake siap")


def prepare_repository() -> str:
    start = section("Sinkronisasi source code GitHub")
    if WORKDIR.exists():
        log("[INFO] Folder repository sudah ada; sinkronkan branch terbaru.")
        run(["git", "fetch", "--prune", "origin"], cwd=WORKDIR)
        run(["git", "checkout", BRANCH], cwd=WORKDIR)
        run(["git", "pull", "--ff-only", "origin", BRANCH], cwd=WORKDIR)
    else:
        run([
            "git", "clone", "--progress", "--branch", BRANCH,
            "--single-branch", REPO_URL, str(WORKDIR),
        ])
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=WORKDIR, text=True
    ).strip()
    log(f"[CHECK OK] Branch: {BRANCH}")
    log(f"[CHECK OK] Commit: {head}")
    done(start, "Source code tersinkron")
    return head


def build(env: dict[str, str]) -> Path:
    start = section("Build APK Standard Debug arm64-v8a")
    gradlew = WORKDIR / "gradlew"
    if not gradlew.is_file():
        raise FileNotFoundError(f"Gradle wrapper tidak ditemukan: {gradlew}")
    gradlew.chmod(gradlew.stat().st_mode | 0o111)

    log("[INFO] Memeriksa versi Gradle dan Java...")
    run([str(gradlew), "--version"], cwd=WORKDIR, env=env)

    log("[INFO] Menjalankan task :app:assembleStandardDebug")
    log("[INFO] Tahap ini dapat memakan waktu lama; output Gradle ditampilkan live.")
    run([
        str(gradlew), ":app:assembleStandardDebug",
        "--no-daemon", "--stacktrace", "--console=plain",
        "--info",
        "-PtargetAbi=arm64-v8a", "-PenableX86=false",
    ], cwd=WORKDIR, env=env)

    candidates = list((WORKDIR / "app" / "build" / "outputs" / "apk").rglob("*.apk"))
    candidates = [p for p in candidates if "arm64" in p.name.lower()]
    if not candidates:
        raise FileNotFoundError("Gradle selesai tetapi APK arm64 tidak ditemukan.")
    apk = max(candidates, key=lambda p: p.stat().st_mtime)
    APK_OUT.mkdir(parents=True, exist_ok=True)
    destination = APK_OUT / "app-standard-arm64-v8a-debug.apk"
    shutil.copy2(apk, destination)

    if destination.stat().st_size < 10 * 1024 * 1024:
        raise RuntimeError(f"Ukuran APK tidak wajar: {destination.stat().st_size} bytes")
    log(f"[CHECK OK] APK: {destination}")
    log(f"[CHECK OK] Ukuran: {destination.stat().st_size / (1024 * 1024):.1f} MB")
    log(f"[CHECK OK] SHA256: {sha256(destination)}")
    done(start, "APK berhasil dibangun dan diverifikasi")
    return destination


def mount_drive() -> bool:
    """Mount Drive before building so log persistence is ready even on failure."""
    start = section("Hubungkan Google Drive sebelum build")
    try:
        from google.colab import drive  # type: ignore
        drive.mount("/content/drive", force_remount=False)
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        log(f"[CHECK OK] Folder artefak Drive: {DRIVE_DIR}")
        done(start, "Google Drive siap")
        return True
    except Exception as exc:
        log(f"[WARN] Google Drive belum tersedia: {type(exc).__name__}: {exc}")
        log("[WARN] Build akan tetap berjalan; log lokal tetap disimpan.")
        return False


def sync_artifacts_to_drive(apk: Path | None = None, drive_ready: bool = False) -> None:
    """Persist the complete final log on success and failure."""
    start = section("Sinkronisasi log dan artefak ke Google Drive")
    drive_log = DRIVE_DIR / "mvp-anime4k-build.log"
    # Do not use Path.is_mount(): Colab's Drive FUSE mount is not consistently
    # reported as a conventional mount point. Verify the mounted MyDrive path.
    my_drive = Path("/content/drive/MyDrive")
    if not drive_ready or not my_drive.is_dir():
        log("[WARN] Google Drive tidak terdeteksi siap; log tetap ada di runtime.")
        return

    try:
        DRIVE_DIR.mkdir(parents=True, exist_ok=True)
        if apk is not None and apk.is_file():
            target = DRIVE_DIR / APK_NAME
            shutil.copy2(apk, target)
            if target.stat().st_size != apk.stat().st_size:
                raise IOError("Ukuran APK hasil salin tidak sama dengan APK sumber.")
            metadata = DRIVE_DIR / "build-metadata.txt"
            metadata.write_text(
                f"Repository: {REPO_URL}\n"
                f"Branch: {BRANCH}\n"
                f"APK: {target}\n"
                f"Size: {target.stat().st_size}\n"
                f"SHA256: {sha256(target)}\n"
                f"Build time: {datetime.now().isoformat()}\n",
                encoding="utf-8",
            )
            log(f"[CHECK OK] APK tersimpan dan diverifikasi: {target}")
        else:
            log("[INFO] Build gagal/belum menghasilkan APK; hanya log yang disimpan.")

        # Copy last, after all sync messages have been written to the local log.
        if CURRENT_LOG:
            CURRENT_LOG.flush()
        if not LOG_PATH.is_file():
            raise FileNotFoundError(f"Log build tidak ditemukan: {LOG_PATH}")
        shutil.copy2(LOG_PATH, drive_log)
        if drive_log.stat().st_size != LOG_PATH.stat().st_size:
            raise IOError("Ukuran log hasil salin tidak sama dengan log sumber.")
        log(f"[CHECK OK] Log tersimpan dan diverifikasi: {drive_log}")
        if CURRENT_LOG:
            CURRENT_LOG.flush()
        # Include the confirmation above in the Drive copy as well.
        shutil.copy2(LOG_PATH, drive_log)
        done(start, "Sinkronisasi Drive selesai")
    except Exception as exc:
        log(f"[WARN] Sinkronisasi Drive gagal: {type(exc).__name__}: {exc}")
        log(f"[WARN] Log lokal masih tersedia: {LOG_PATH}")


def main() -> int:
    global CURRENT_LOG
    apk: Path | None = None
    drive_ready = False
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("w", encoding="utf-8", buffering=1) as stream:
        CURRENT_LOG = stream
        log("MVP-INFINITY ANIME4K CUSTOM — BUILD REPORT")
        log(f"Started: {datetime.now().isoformat()}")
        log(f"Python: {sys.version.split()[0]}")
        log(f"Platform: {sys.platform}")
        log(f"Log file: {LOG_PATH}")
        total_start = time.monotonic()
        try:
            if os.environ.get("MVP_NO_DRIVE") != "1":
                drive_ready = mount_drive()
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
                "GRADLE_OPTS": "-Dorg.gradle.daemon=false -Dfile.encoding=UTF-8",
            })
            install_android_sdk(env)
            prepare_repository()
            apk = build(env)
            log("")
            log("=" * 76)
            log(f"BUILD PIPELINE COMPLETED in {time.monotonic() - total_start:.1f} seconds")
            log(f"APK: {apk}")
            log(f"LOG: {LOG_PATH}")
            log("=" * 76)
            return 0
        except subprocess.CalledProcessError as exc:
            log("")
            log("[BUILD STOPPED] Salah satu perintah gagal.")
            log(f"Command: {exc.cmd}")
            log(f"Exit code: {exc.returncode}")
            log(f"Log lengkap: {LOG_PATH}")
            log("Kirim bagian 'RINGKASAN DIAGNOSTIK' dan 'What went wrong' untuk analisis.")
            raise
        except Exception as exc:
            log(f"\n[ERROR] {type(exc).__name__}: {exc}")
            log(f"Log lengkap: {LOG_PATH}")
            raise
        finally:
            # Always sync final log after success or failure.
            if os.environ.get("MVP_NO_DRIVE") != "1" and drive_ready:
                sync_artifacts_to_drive(apk, drive_ready)
            elif os.environ.get("MVP_NO_DRIVE") != "1":
                log("[WARN] Drive tidak berhasil di-mount; log hanya ada di runtime.")
            CURRENT_LOG = None


if __name__ == "__main__":
    raise SystemExit(main())
