/*
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 *
 * Copyright (c) 2026 ZHINFINITY. Mpv∞ Covered Code.
 * See LICENSE for terms.
 */

package app.infinity.mpvz.domain.anime4k

import android.content.Context
import android.net.Uri
import android.util.Log
import androidx.documentfile.provider.DocumentFile
import java.io.File
import java.io.FileOutputStream

/**
 * Reads the user's Anime4K replacement set from the selected MPV Custom Path.
 *
 * The SAF source is expected at <selected tree>/shaders/anime4k. Only files
 * required by the active mode/quality/post-filter selection are staged. The
 * original files are copied byte-for-byte and are never optimized or rewritten.
 */
object ExternalAnime4KShaderResolver {
  private const val TAG = "ExternalAnime4K"
  private const val STAGING_DIRECTORY = "external-anime4k"

  // Mode/quality changes can arrive rapidly from the player UI. Serialize staging
  // so concurrent requests cannot delete or rename each other's temporary folders.
  @Synchronized
  fun stage(
    context: Context,
    treeUri: String?,
    requiredFileNames: List<String>,
  ): File? {
    val temporary = File(context.filesDir, "$STAGING_DIRECTORY.tmp")
    val destination = File(context.filesDir, STAGING_DIRECTORY)
    val backup = File(context.filesDir, "$STAGING_DIRECTORY.previous")
    temporary.deleteRecursively()
    if (treeUri.isNullOrBlank() || requiredFileNames.isEmpty()) return null

    return try {
      val tree = DocumentFile.fromTreeUri(context, Uri.parse(treeUri)) ?: return null
      val shaderRoot = findChild(tree, "shaders") ?: return null
      val anime4kFolder = findChild(shaderRoot, "anime4k")?.takeIf { it.isDirectory } ?: return null

      if (!temporary.mkdirs()) return null

      for (fileName in requiredFileNames.distinct()) {
        val source = findChild(anime4kFolder, fileName)?.takeIf { it.isFile } ?: run {
          temporary.deleteRecursively()
          return null
        }
        val target = File(temporary, fileName)
        val copied = context.contentResolver.openInputStream(source.uri)?.use { input ->
          FileOutputStream(target).use { output -> input.copyTo(output) }
          target.isFile && target.length() > 0L
        } ?: false
        if (!copied) {
          temporary.deleteRecursively()
          return null
        }
      }

      backup.deleteRecursively()
      if (destination.exists() && !destination.renameTo(backup)) {
        temporary.deleteRecursively()
        return null
      }
      if (!temporary.renameTo(destination)) {
        backup.renameTo(destination)
        temporary.deleteRecursively()
        return null
      }
      backup.deleteRecursively()
      destination
    } catch (error: SecurityException) {
      temporary.deleteRecursively()
      Log.w(TAG, "Custom Path permission is unavailable; using built-in Anime4K", error)
      null
    } catch (error: Exception) {
      temporary.deleteRecursively()
      Log.w(TAG, "Unable to stage external Anime4K shaders; using built-in Anime4K", error)
      null
    }
  }

  private fun findChild(parent: DocumentFile, name: String): DocumentFile? =
    parent.listFiles().firstOrNull { it.name.equals(name, ignoreCase = true) }
}
