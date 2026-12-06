/*
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Copyright (c) 2026 ZHINFINITY. Mpv∞ Covered Code.
 * See LICENSE for terms.
 */

package app.infinity.mpvz.domain.anime4k

import android.content.Context
import java.io.File

/**
 * Resolves the user's bundled Anime4K Custom presets independently from Anime4KManager.
 * Shader sources are copied unchanged from app assets into private app storage.
 */
class Anime4KCustomManager(
  context: Context,
) {
  private val assetManager = context.applicationContext.assets
  private val outputDirectory = File(context.applicationContext.filesDir, "anime4k-custom")

  enum class Preset(val titleRes: Int, val descriptionRes: Int) {
    OFF(app.infinity.mpvz.R.string.anime4k_custom_preset_off, app.infinity.mpvz.R.string.anime4k_custom_preset_off_description),
    AUTO(app.infinity.mpvz.R.string.anime4k_custom_preset_auto, app.infinity.mpvz.R.string.anime4k_custom_preset_auto_description),
    A(app.infinity.mpvz.R.string.anime4k_custom_preset_enhance, app.infinity.mpvz.R.string.anime4k_custom_preset_enhance_description),
    B(app.infinity.mpvz.R.string.anime4k_custom_preset_smooth, app.infinity.mpvz.R.string.anime4k_custom_preset_smooth_description),
    C(app.infinity.mpvz.R.string.anime4k_custom_preset_clean, app.infinity.mpvz.R.string.anime4k_custom_preset_clean_description),
    A_PLUS_A(app.infinity.mpvz.R.string.anime4k_custom_preset_max_detail, app.infinity.mpvz.R.string.anime4k_custom_preset_max_detail_description),
    B_PLUS_B(app.infinity.mpvz.R.string.anime4k_custom_preset_max_smooth, app.infinity.mpvz.R.string.anime4k_custom_preset_max_smooth_description),
    C_PLUS_A(app.infinity.mpvz.R.string.anime4k_custom_preset_clean_detail, app.infinity.mpvz.R.string.anime4k_custom_preset_clean_detail_description),
  }

  enum class Quality(val titleRes: Int, val descriptionRes: Int) {
    SUPER_FAST(app.infinity.mpvz.R.string.anime4k_custom_quality_super_fast, app.infinity.mpvz.R.string.anime4k_custom_quality_super_fast_description),
    FAST(app.infinity.mpvz.R.string.anime4k_custom_quality_fast, app.infinity.mpvz.R.string.anime4k_custom_quality_fast_description),
    BALANCED(app.infinity.mpvz.R.string.anime4k_custom_quality_balanced, app.infinity.mpvz.R.string.anime4k_custom_quality_balanced_description),
    HIGH(app.infinity.mpvz.R.string.anime4k_custom_quality_high, app.infinity.mpvz.R.string.anime4k_custom_quality_high_description),
  }

  fun effectivePreset(preset: Preset, sourceHeight: Int): Preset =
    if (preset != Preset.AUTO) {
      preset
    } else {
      when {
        sourceHeight <= 0 -> Preset.OFF
        sourceHeight <= 480 -> Preset.C
        sourceHeight <= 720 -> Preset.B
        sourceHeight <= 1080 -> Preset.A
        else -> Preset.OFF
      }
    }

  /**
   * Returns a complete shader chain or null. Never returns a partial chain.
   * Quality controls CNN model size for each selected preset stage. Preset structure stays
   * independent from quality so users can trade detail for GPU cost without changing the effect.
   */
  @Synchronized
  fun shaderPaths(preset: Preset, quality: Quality, sourceHeight: Int): List<String>? {
    val effective = effectivePreset(preset, sourceHeight)
    if (effective == Preset.OFF) return emptyList()
    if (!stageAssets()) return null

    // Auto chooses a conservative preset and model size from source resolution.
    // Manual presets continue using the user's saved quality selection.
    val effectiveQuality =
      if (preset == Preset.AUTO) {
        when {
          sourceHeight <= 720 -> Quality.BALANCED
          else -> Quality.FAST
        }
      } else {
        quality
      }

    val (stageA, stageB) =
      when (effectiveQuality) {
        Quality.SUPER_FAST -> "S" to "S"
        Quality.FAST -> "M" to "S"
        Quality.BALANCED -> "L" to "M"
        Quality.HIGH -> "VL" to "M"
      }

    // Resolve only toward smaller models when an optional large model is absent.
    // This keeps the requested GPU budget as an upper bound instead of silently
    // selecting a heavier shader.
    val sizeOrder = listOf("VL", "L", "M", "S")
    fun resolve(prefix: String, preferred: String): File? {
      val start = sizeOrder.indexOf(preferred).takeIf { it >= 0 } ?: return null
      return sizeOrder
        .drop(start)
        .asSequence()
        .map { suffix -> File(outputDirectory, "$prefix$suffix.glsl") }
        .firstOrNull { it.isFile && it.length() > 0L }
    }

    fun fixed(name: String): File? =
      File(outputDirectory, "$name.glsl").takeIf { it.isFile && it.length() > 0L }

    fun model(prefix: String, suffix: String): File? = resolve(prefix, suffix)

    val chain = mutableListOf<File>()
    fun add(file: File?): Boolean {
      if (file == null) return false
      chain += file
      return true
    }

    if (!add(fixed("Anime4K_Clamp_Highlights"))) return null

    val valid =
      when (effective) {
        Preset.A ->
          add(model("Anime4K_Restore_CNN_", stageA)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageA)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        Preset.B ->
          add(model("Anime4K_Restore_CNN_Soft_", stageA)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageA)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        Preset.C ->
          add(model("Anime4K_Upscale_Denoise_CNN_x2_", stageA)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        Preset.A_PLUS_A ->
          add(model("Anime4K_Restore_CNN_", stageA)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageA)) &&
            add(model("Anime4K_Restore_CNN_", stageB)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        Preset.B_PLUS_B ->
          add(model("Anime4K_Restore_CNN_Soft_", stageA)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageA)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Restore_CNN_Soft_", stageB)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        Preset.C_PLUS_A ->
          add(model("Anime4K_Upscale_Denoise_CNN_x2_", stageA)) &&
            add(fixed("Anime4K_AutoDownscalePre_x2")) &&
            add(fixed("Anime4K_AutoDownscalePre_x4")) &&
            add(model("Anime4K_Restore_CNN_", stageB)) &&
            add(model("Anime4K_Upscale_CNN_x2_", stageB))
        else -> false
      }

    if (!valid || chain.isEmpty()) return null
    return chain.map { it.absolutePath }
  }

  private fun stageAssets(): Boolean {
    return runCatching {
      if (!outputDirectory.exists() && !outputDirectory.mkdirs()) return false
      val names = assetManager.list(ASSET_DIRECTORY)?.filter { it.endsWith(".glsl") }.orEmpty()
      if (names.isEmpty()) return false
      val versionFile = File(outputDirectory, ASSET_VERSION_FILE)
      // Refresh the private cache when the bundled shader set changes between app releases.
      // Increment ASSET_BUNDLE_VERSION whenever any bundled Custom shader is replaced.
      val refreshAll = !versionFile.isFile || versionFile.readText().trim() != ASSET_BUNDLE_VERSION
      names.forEach { name ->
        val destination = File(outputDirectory, name)
        if (refreshAll || !destination.isFile || destination.length() == 0L) {
          assetManager.open("$ASSET_DIRECTORY/$name").use { input ->
            destination.outputStream().use { output -> input.copyTo(output) }
          }
        }
      }
      if (refreshAll) versionFile.writeText(ASSET_BUNDLE_VERSION)
      REQUIRED_ASSETS.all { name ->
        val file = File(outputDirectory, name)
        file.isFile && file.length() > 0L
      }
    }.getOrDefault(false)
  }

  companion object {
    const val ASSET_DIRECTORY = "shaders/anime4k-custom"
    private const val ASSET_BUNDLE_VERSION = "1"
    private const val ASSET_VERSION_FILE = ".assets-version"
    private val REQUIRED_ASSETS =
      setOf(
        "Anime4K_Clamp_Highlights.glsl",
        "Anime4K_AutoDownscalePre_x2.glsl",
        "Anime4K_AutoDownscalePre_x4.glsl",
        "Anime4K_Restore_CNN_Soft_S.glsl",
        "Anime4K_Restore_CNN_Soft_M.glsl",
        "Anime4K_Restore_CNN_Soft_L.glsl",
        "Anime4K_Upscale_CNN_x2_S.glsl",
        "Anime4K_Upscale_CNN_x2_M.glsl",
        "Anime4K_Upscale_CNN_x2_L.glsl",
        "Anime4K_Upscale_Denoise_CNN_x2_UL.glsl",
      )
  }
}
