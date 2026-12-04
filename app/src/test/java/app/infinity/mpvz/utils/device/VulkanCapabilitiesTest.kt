/*
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 * Copyright (c) 2026 ZHINFINITY. Mpv∞ Covered Code.
 */
package app.infinity.mpvz.utils.device

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VulkanCapabilitiesTest {
  @Test
  fun acceptsVulkan11AndNewer() {
    assertTrue(meetsMinimumVulkanHardwareVersion(0x00401000))
    assertTrue(meetsMinimumVulkanHardwareVersion(0x00402000))
    assertTrue(meetsMinimumVulkanHardwareVersion(0x00403000))
  }

  @Test
  fun rejectsVulkan10() {
    assertFalse(meetsMinimumVulkanHardwareVersion(0x00400000))
  }
}
