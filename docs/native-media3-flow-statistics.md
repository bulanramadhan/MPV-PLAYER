# Native Media3 Frame Interpolation Statistics

## Scope

Add a dedicated in-app diagnostics page for the Native Media3 interpolation route only. The page is observational: it must not own, start, stop, reconfigure, or recreate the player, decoder, sink, EGL context, or Vulkan context.

The page is available only when the active engine is Native Media3. MPV playback and the existing generic statistics page remain unchanged.

## Existing telemetry discovered in source

`Media3FlowDiagnostics` in `Media3FlowVideoSink.kt` already exposes:

- Cadence: captured source FPS, successful EGL swap/output FPS, generated FPS, target FPS, generated frame count.
- Frame health: dropped frames, skipped output ticks, skipped frames, output submission failures and failure reasons.
- GPU/CPU timing: motion-estimate CPU submit time, Vulkan timestamp-query timing, GLES timings, CPU stage timings.
- Workload: motion grid, processing dimensions, stored frame dimensions, pixel coverage, confidence when available.
- Queue health: pending input, source-frame, motion-pair and presentation queue depths; in-flight work; coalescing and backpressure counters.
- Pacing: selected-source PTS age, source-pair PTS gap, capture ages, callback lateness and tick-gap reasons.
- Runtime state: enabled, state, bypass reason, target FPS.

`NativePlaybackSnapshot.media3Flow` already carries this diagnostics object through the Native Media3 playback snapshot.

The native JNI layer already exposes `nativeGetVulkanTimingStats` and emits structured Android log entries with tag `MpvInfinityFlowVk`. The Kotlin sink uses log tag `Mpv∞-Media3Flow`.

## Accuracy labels

Never label successful `eglSwapBuffers` cadence as confirmed display/scanout FPS. Display it as **Output submitted FPS**. SurfaceFlinger/physical scanout cadence is not currently measured by this sink.

Never label skipped output ticks as confirmed dropped display frames. Keep these separate:
- Sink dropped frames
- Skipped output ticks (inferred)
- Output submission failures

Vulkan timing values must state whether they are GPU timestamp-query durations or CPU submission durations. In particular, `motionEstimateSubmitMs` is CPU command-submission time, not GPU completion time.

Unavailable values must display as N/A, not zero. A zero is a measured value only when the underlying counter is available and measured.

## Proposed page sections

1. **Overview** — interpolation state, source FPS, target FPS, output-submitted FPS, generated FPS, generated frame total.
2. **Frame health** — sink drops, skipped ticks, submission failures, skipped frames, last bypass/failure reason.
3. **GPU / CPU** — Vulkan per-stage timings and timestamp capability, GLES stage timings, CPU stage timings, motion submit time.
4. **Queues & pacing** — queue depths, in-flight counts, backpressure, source PTS age, pair gap, callback lateness.
5. **Video / GPU context** — codec/decoder, source and processing dimensions, GPU/compute backend, Vulkan API/device and relevant extension probe results when available.
6. **Live diagnostic events** — bounded in-memory event list with severity filters, clear, copy and export.

## Live log capture architecture

Do not implement an in-app reader for global Android logcat. Third-party apps on modern Android generally cannot read arbitrary system log buffers; relying on `READ_LOGS` would be incorrect and may require privileged installation.

Instead, add a bounded in-process diagnostic event channel:
- Kotlin sink events append structured events to a bounded ring buffer.
- Native C++ diagnostic events are mirrored to an explicit JNI event callback/queue (or polled native event queue), while continuing to write Android logcat for external debugging.
- The UI observes a read-only StateFlow of snapshots/events.
- UI collection is lifecycle-aware and does not poll at frame rate.
- Event collection must be bounded and rate-limited; repeated identical failures should be aggregated.

## Isolation and safety requirements

- The page must not initialize Media3Flow or load the native library just by being opened.
- Opening/closing the page must not change playback state or renderer selection.
- Sampling must reuse existing diagnostics snapshots; no extra GPU readback, blocking fence wait, or per-frame synchronous JNI call.
- The page is hidden or marked unavailable when MPV is the active engine.
- The feature remains compatible with interpolation OFF; statistics can report the normal/bypassed state without changing the renderer.
- Export/copy must run off the playback/render thread.
- If diagnostic collection fails, playback continues normally.

## Implementation sequence

1. Expose the existing `NativePlaybackSnapshot.media3Flow` stream to a dedicated statistics destination.
2. Add the in-process bounded event buffer for Kotlin and native diagnostic events.
3. Add the UI page and navigation entry for Native Media3 only.
4. Add copy/export and severity filters.
5. Add tests for unavailable metrics, counter labeling, bounded event retention, and navigation isolation.
6. Verify that opening/closing the page does not alter playback, sink lifecycle, renderer choice, or frame cadence.

## Non-goals

- No changes to MPV statistics or MPV renderer.
- No claim of physical display FPS without scanout instrumentation.
- No CPU/GPU temperature claim unless a supported sensor source is added.
- No changes to interpolation algorithm, target FPS, queue policy, HDR policy, or decoder selection as part of the statistics page.
