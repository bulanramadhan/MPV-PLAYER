# Native Media3 Flow — Build Readiness Audit

Date: 2026-12-08
Branch: experimental/native-media3-flow-60fps

## Decision

**NOT BUILD-READY for a user-facing APK or device test.** The current implementation has architectural and correctness risks that cannot be responsibly cleared by a documentation-only change. Do not merge into the stable branch and do not replace the existing player APK.

This audit is based on source inspection. No Gradle build, native compilation, emulator run, or Galaxy S9+ device test was performed.

## Confirmed source findings

### 1. Flow sink is constructed even when the feature preference is OFF

In `NativeMedia3Engine.kt`, `media3FlowSink` is created whenever `deviceSupportsVulkanFlow()` returns true. Its constructor starts GL, presentation, and vsync threads and synchronously performs EGL/Vulkan/HardwareBuffer preflight. The constructor receives `enableMedia3Flow`, but that flag only sets the runtime interpolation state; it does not prevent the preflight work.

The renderer factory then selects `Media3FlowRenderersFactory` whenever the sink exists and preflight is available. This means the OFF preference does not guarantee use of the unmodified stock renderer. A dormant Flow renderer may still be installed and receive decoder output.

**Required correction:** separate capability probing from active renderer ownership. OFF must select the stock `DefaultRenderersFactory`, must not instantiate the Flow sink, and must not create EGL/Vulkan contexts or Flow threads. ON must use a controlled player/renderer reconfiguration path that first proves the stock renderer has released its output surface. If that cannot be guaranteed, keep the stock renderer and report Flow unavailable. Do not simply make the sink lazy without redesigning the renderer lifecycle.

### 2. Video-effects callback can throw

`Media3FlowVideoSink.setVideoEffects()` currently calls:

```kotlin
check(videoEffects.isEmpty()) {
  "Media3FlowVideoSink does not accept additional video effects"
}
```

A non-empty effect list therefore throws from the sink callback. This is not a safe compatibility policy and may fail renderer setup or playback.

**Required correction:** Flow renderer eligibility must explicitly exclude configurations requiring unsupported effects, before the Flow sink is selected. Preserve standard Media3 renderer behavior for those configurations. Do not silently ignore effects and do not catch-and-continue after a partially configured renderer.

### 3. Surface ownership is safety-critical

The code has an explicit `clearOutputSurfaceInfoAndAwait()` fence before renderer reselection, and cancels reselection if release cannot be confirmed. Keep this guard. Audit all transitions (OFF→ON, ON→OFF, HDR/SDR eligibility changes, player release, surface recreation, and Activity exit/re-entry) against this ownership rule.

No renderer switch may proceed if the old EGL window surface / BufferQueue producer is not confirmed released.

### 4. Build configuration needs artifact verification

The `standard` flavor enables the Vulkan CMake backend and declares `MPV_SUPPORTS_VULKAN=true`; the `noVulkan` flavor disables it. `MPV_HAS_MPVFLOW=false` is a separate build flag and must not be mistaken for Native Media3 Flow availability.

Before calling the APK ready, verify the exact ARM64 APK contains the expected native library and symbols, and that the noVulkan variant cannot instantiate the Vulkan Flow route.

## Mandatory implementation gates

1. Feature OFF is the default and selects the original stock Media3 renderer.
2. OFF performs no Flow EGL/Vulkan initialization, starts no Flow worker threads, and never attaches a Flow input/output surface.
3. Flow ON is opt-in and only enabled after preflight, format/effect eligibility, and surface ownership checks pass.
4. Unsupported effects, HDR/DRM, unsupported formats, decoder changes, or failed preflight retain the standard renderer.
5. Any runtime failure disables Flow without blacking out the stock playback path. If Surface release is uncertain, abort renderer reselection rather than forcing it.
6. MPV engine, Anime4K, HDR path, subtitle renderers, audio routing, track selection, seeking, playback speed, queue handling, and player lifecycle remain unchanged.
7. Diagnostics are observational only; no synchronous per-frame JNI polling, global logcat dependency, GPU readback, or unbounded log buffer.

## Required test matrix before build promotion

- Unit/policy tests for OFF, ON eligibility, effects exclusion, and fallback decisions.
- Kotlin compile and native CMake build for standard ARM64.
- Package inspection of APK native libraries and manifest/build config.
- noVulkan build/inspection to prove Flow is unreachable.
- Runtime tests on device: OFF playback, ON 1080p→60 target, failure fallback, surface recreation, player exit/re-entry, queue switch, seek, pause/resume, orientation, background/foreground.
- Regression tests: SDR/HDR/Dolby Vision, DRM if supported, H.264/HEVC/VP9, HW/SW decoder, ASS/SSA subtitles, audio route, sync, playback speed, MPV engine and Anime4K.

## Acceptance criteria

- Do not call target FPS “achieved FPS” unless generated and submitted output measurements support it; do not equate EGL swap cadence with physical panel scanout.
- On the Galaxy S9+ benchmark, compare 1080p source against the SVPlayer reference, but measure output submission, generated frames, dropped frames, and sustained thermal behavior independently.
- No black screen, fatal exception, stuck Surface, audio-only playback, or regression when Flow is OFF.
- A successful build is necessary but not sufficient for release readiness.

## Current status

- Source audit: partial, with confirmed blockers above.
- Source changes: none in this audit step.
- Build: not run.
- Device test: not run.
- Release recommendation: hold until all gates are implemented and verified.
