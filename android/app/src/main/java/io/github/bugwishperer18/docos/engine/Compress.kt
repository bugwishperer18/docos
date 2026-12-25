package io.github.bugwishperer18.docos.engine

import android.graphics.Bitmap
import com.tom_roush.pdfbox.cos.COSArray
import com.tom_roush.pdfbox.cos.COSDictionary
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.cos.COSStream
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.common.PDStream
import com.tom_roush.pdfbox.pdmodel.graphics.color.PDDeviceRGB
import com.tom_roush.pdfbox.pdmodel.graphics.image.PDImageXObject
import java.io.File
import kotlin.math.max
import kotlin.math.roundToInt

enum class Compression(val label: String, val note: String, internal val passes: List<Pair<Float, Int>>) {
    KeepText("Keep text sharp", "Text stays selectable. Only pictures get lighter", emptyList()),
    Balanced("Balanced", "Good for email. Pages may become images", listOf(1.6f to 72, 1.4f to 66, 1.25f to 60)),
    Small("Small", "Every page may become a lighter image", listOf(1.3f to 58, 1.15f to 52, 1f to 46)),
    Smallest("Smallest", "For strict limits. Fine print may blur", listOf(1.05f to 46, 0.9f to 40, 0.75f to 34)),
}

const val MIN_TARGET_BYTES = 40L * 1024

/** The smallest copy that [level] allows, or the original when nothing is smaller. */
fun Workspace.compress(file: File, level: Compression, target: Long? = null, progress: Progress = Progress.None): File {
    if (target != null && target < MIN_TARGET_BYTES) throw UserError("The target size must be at least 40 KB.")
    if (target != null && file.length() <= target) return file
    val lighter = edit(file) { lightenPictures(it, progress) }
    var best = if (lighter.length() < file.length()) lighter else file
    if (level == Compression.KeepText || (target != null && best.length() <= target)) return best
    for ((scale, quality) in level.passes) {
        val candidate = rasterize(file, scale, quality, progress = progress)
        if (candidate.length() < best.length()) best = candidate
        if (target == null || best.length() <= target) break
    }
    return best
}

private const val LONGEST_PICTURE_SIDE = 1800
private const val PICTURE_QUALITY = 72

/** Stores photos again as lighter JPEGs. Text, drawings, masks and black and white scans stay as they are. */
private fun lightenPictures(document: PDDocument, progress: Progress) {
    val pictures = reachableDictionaries(document.documentCatalog.cosObject)
        .filterIsInstance<COSStream>()
        .filter { it.getCOSName(COSName.SUBTYPE) == COSName.IMAGE }
    // A soft mask is a picture too, and must keep its exact shape.
    val masks = identitySet<Any>().apply {
        pictures.forEach { picture -> listOf(COSName.SMASK, COSName.MASK).forEach { key -> picture.getDictionaryObject(key)?.let(::add) } }
    }
    pictures.forEachIndexed { index, stream ->
        progress.step(index, pictures.size)
        if (stream !in masks) lighten(document, stream)
    }
}

private fun lighten(document: PDDocument, stream: COSStream) {
    val width = stream.getInt(COSName.WIDTH)
    val height = stream.getInt(COSName.HEIGHT)
    val before = stream.length
    if (stream.getBoolean(COSName.IMAGE_MASK, false) || stream.getInt(COSName.BITS_PER_COMPONENT, 8) < 8) return
    if (stream.getDictionaryObject(COSName.MASK) is COSArray) return
    if (before < 20_000 || width <= 0 || height <= 0 || width.toLong() * height > 40_000_000) return
    if (stream.containsKey(COSName.DECODE)) return
    val filters = PDStream(stream).filters?.map { it.name }.orEmpty()
    if (filters.any { it in setOf("JPXDecode", "JBIG2Decode", "CCITTFaxDecode") }) return
    try {
        val source = PDImageXObject(PDStream(stream), null).opaqueImage ?: return
        val shrink = minOf(1f, LONGEST_PICTURE_SIDE.toFloat() / max(source.width, source.height))
        val scaled = if (shrink < 1f) {
            Bitmap.createScaledBitmap(source, max(1, (width * shrink).roundToInt()), max(1, (height * shrink).roundToInt()), true)
        } else {
            source
        }
        val data = jpeg(scaled, PICTURE_QUALITY)
        if (data.size < before * 0.9) {
            stream.createRawOutputStream().use { it.write(data) }
            stream.setItem(COSName.FILTER, COSName.DCT_DECODE)
            stream.removeItem(COSName.DECODE_PARMS)
            stream.setInt(COSName.WIDTH, scaled.width)
            stream.setInt(COSName.HEIGHT, scaled.height)
            stream.setInt(COSName.BITS_PER_COMPONENT, 8)
            stream.setItem(COSName.COLORSPACE, PDDeviceRGB.INSTANCE.cosObject)
        }
        if (scaled !== source) scaled.recycle()
        source.recycle()
    } catch (_: Exception) {
        // A picture that cannot be decoded stays as it is.
    } catch (_: OutOfMemoryError) {
        // So does one that is too large for this phone.
    }
}

/** [files] have a name each. DocOS could not read the [skipped] ones. */
class EmbeddedPictures(val files: List<Pair<String, File>>, val skipped: Int)

/** The photos and logos stored inside a PDF. */
fun Workspace.embeddedPictures(file: File, progress: Progress = Progress.None): EmbeddedPictures = open(file) { document ->
    val results = mutableListOf<Pair<String, File>>()
    var skipped = 0
    val pages = document.pages.toList()
    pages.forEachIndexed { index, page ->
        progress.step(index, pages.size)
        val resources = page.resources ?: return@forEachIndexed
        val pictures = reachableDictionaries(resources.cosObject)
            .filterIsInstance<COSStream>()
            .filter { it.getCOSName(COSName.SUBTYPE) == COSName.IMAGE && !it.getBoolean(COSName.IMAGE_MASK, false) }
        val masks = identitySet<Any>().apply { pictures.forEach { it.getDictionaryObject(COSName.SMASK)?.let(::add) } }
        var number = 0
        for (picture in pictures) if (picture !in masks) {
            val stored = storePicture(picture)
            if (stored == null) skipped++ else results += "page-${index + 1}-image-${++number}.${stored.extension}" to stored
        }
    }
    if (results.isEmpty()) {
        val reason = if (skipped > 0) "The pictures in this PDF are stored in a way that DocOS cannot read." else "This PDF does not store any pictures separately."
        throw UserError("$reason Save every page as a JPG instead.")
    }
    EmbeddedPictures(results, skipped)
}

private fun Workspace.storePicture(stream: COSStream): File? {
    val filters = PDStream(stream).filters?.map { it.name }.orEmpty()
    val raw = when (filters.singleOrNull()) {
        "DCTDecode" -> "jpg"
        "JPXDecode" -> "jp2"
        else -> null
    }
    // Photos in print colours, and photos with a mask, need decoding to look right.
    if (raw != null && hasScreenColors(stream) && !stream.containsKey(COSName.SMASK)) {
        return newFile(raw).apply { outputStream().use { output -> stream.createRawInputStream().use { it.copyTo(output) } } }
    }
    return try {
        val bitmap = PDImageXObject(PDStream(stream), null).image ?: return null
        newFile("png").apply { outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) } }.also { bitmap.recycle() }
    } catch (_: Exception) {
        null
    }
}

private fun hasScreenColors(picture: COSStream): Boolean {
    val space = picture.getDictionaryObject(COSName.COLORSPACE)
    if (space is COSArray && space.size() > 1 && (space.getObject(0) as? COSName)?.name == "ICCBased") {
        return ((space.getObject(1) as? COSDictionary)?.getInt(COSName.N, 3) ?: 3) < 4
    }
    // A JPEG 2000 picture may leave its colours to the picture itself.
    return space == null || (space as? COSName ?: (space as? COSArray)?.getObject(0) as? COSName)?.name in setOf("DeviceRGB", "DeviceGray", "CalRGB", "CalGray")
}
