/*
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Copyright (c) 2026 ZHINFINITY. Mpv∞ Covered Code.
 * See LICENSE for terms.
 */

package app.infinity.mpvz.utils.device

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.util.Log
import app.infinity.mpvz.BuildConfig

/**
 * Vulkan version required by the current MPV renderer integration.
 *
 * VK_MAKE_VERSION(1, 1, 0) = 0x00401000. Do not raise this to 1.3 unless
 * the bundled libmpv/native Vulkan backend explicitly requires Vulkan 1.3.
 */
internal const val MIN_VULKAN_HARDWARE_VERSION = 0x00401000

internal fun meetsMinimumVulkanHardwareVersion(deviceVersion: Int): Boolean =
  deviceVersion >= MIN_VULKAN_HARDWARE_VERSION

object VulkanCapabilities {
  private const val TAG = "VulkanCapabilities"

  val isBackendIncluded: Boolean
    get() = BuildConfig.MPV_SUPPORTS_VULKAN

  /** Returns whether this APK and the device can both use mpv's Vulkan renderer. */
  fun isAvailable(context: Context): Boolean = isBackendIncluded && isDeviceSupported(context)

  /** Returns whether the device advertises at least Vulkan 1.1 hardware support. */
  fun isDeviceSupported(context: Context): Boolean {
    try {
      // FEATURE_VULKAN_HARDWARE_VERSION is available from Android 7.0 (API 24).
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) {
        Log.d(TAG, "Vulkan unavailable: Android API ${Build.VERSION.SDK_INT} is below 24")
        return false
      }

      val supported =
        context.packageManager.hasSystemFeature(
          PackageManager.FEATURE_VULKAN_HARDWARE_VERSION,
          MIN_VULKAN_HARDWARE_VERSION,
        )
      Log.d(
        TAG,
        "Device Vulkan 1.1-or-newer support: $supported " +
          "(minimum=0x${MIN_VULKAN_HARDWARE_VERSION.toString(16)})",
      )
      return supported
    } catch (error: Exception) {
      Log.e(TAG, "Failed to check device Vulkan support", error)
      return false
    }
  }
}
