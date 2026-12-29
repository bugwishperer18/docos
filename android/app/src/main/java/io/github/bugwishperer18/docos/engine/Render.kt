package io.github.bugwishperer18.docos.engine

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.ParcelFileDescriptor
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDPage
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle
import com.tom_roush.pdfbox.pdmodel.graphics.color.PDDeviceRGB
import com.tom_roush.pdfbox.pdmodel.graphics.image.PDImageXObject
import io.legere.pdfiumandroid.PdfiumCore
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.io.File
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** Large enough for A3 at 200 dots per inch, and safe on a phone with little memory. */
const val MAX_PIXELS = 12_000_000

/** Draws pages and reads their text with PDFium. Use it from one thread at a time. */
class PageReader(file: File) : Closeable {
    private val descriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    private val document = try {
        PdfiumCore().newDocument(descriptor)
    } catch (error: Exception) {
        descriptor.close()
        throw UserError("DocOS cannot draw the pages of this PDF. Try opening and saving it in another app, then use that copy.")
    }
    val pageCount: Int = document.getPageCount()

    /** The visible size in points. */
    fun size(index: Int): Pair<Float, Float> = document.getPageSize(index, 7200).let { it.width / 100f to it.height / 100f }

    /** The page on white, with form values and comments. [scale] 1 is 72 dots per inch. */
    fun draw(index: Int, scale: Float, maxPixels: Int = MAX_PIXELS): Bitmap {
        val (width, height) = size(index)
        val fitted = minOf(scale, sqrt(maxPixels / max(1f, width * height)))
        val pixelsWide = max(1, (width * fitted).roundToInt())
        val pixelsHigh = max(1, (height * fitted).roundToInt())
        val bitmap = Bitmap.createBitmap(pixelsWide, pixelsHigh, Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(Color.WHITE)
        document.openPage(index)?.use { page ->
            page.renderPageBitmap(bitmap, 0, 0, pixelsWide, pixelsHigh, renderAnnot = true, textMask = false)
        } ?: throw UserError("Page ${index + 1} of this PDF is damaged.")
        return bitmap
    }

    fun text(index: Int): String = document.openPage(index)?.use { page ->
        page.openTextPage().use { text ->
            val count = text.textPageCountChars()
            if (count <= 0) "" else text.textPageGetText(0, count).orEmpty().replace("\r\n", "\n").replace("\u0000", "").trim()
        }
    }.orEmpty()

    override fun close() {
        document.close()
        descriptor.close()
    }
}

internal fun jpeg(bitmap: Bitmap, quality: Int): ByteArray =
    ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.JPEG, quality, it) }.toByteArray()

/** Adds a page that shows only this JPEG. */
internal fun addPicturePage(document: PDDocument, jpeg: ByteArray, pixelsWide: Int, pixelsHigh: Int, width: Float, height: Float) {
    val page = PDPage(PDRectangle(width, height))
    document.addPage(page)
    drawJpeg(document, page, jpeg, pixelsWide, pixelsHigh, RectF(0f, 0f, width, height))
}

internal fun drawJpeg(document: PDDocument, page: PDPage, jpeg: ByteArray, pixelsWide: Int, pixelsHigh: Int, area: RectF) {
    val image = PDImageXObject(document, jpeg.inputStream(), COSName.DCT_DECODE, pixelsWide, pixelsHigh, 8, PDDeviceRGB.INSTANCE)
    PDPageContentStream(document, page).use { it.drawImage(image, area.left, area.top, area.width(), area.height()) }
}

/** A dark box, as shares of the visible page from its top left corner. */
data class Box(val page: Int, val left: Float, val top: Float, val right: Float, val bottom: Float)

/**
 * Turns every page into a picture in a new file, so that nothing else of the source is left in it.
 * [boxes] are painted into the pictures, which is what makes a redaction safe.
 */
fun Workspace.rasterize(
    file: File,
    scale: Float,
    quality: Int,
    boxes: List<Box> = emptyList(),
    progress: Progress = Progress.None,
): File = PageReader(file).use { reader ->
    newDocument().use { output ->
        val black = Paint().apply { color = Color.BLACK }
        for (index in 0 until reader.pageCount) {
            progress.step(index, reader.pageCount)
            val (width, height) = reader.size(index)
            val bitmap = reader.draw(index, scale)
            val canvas = Canvas(bitmap)
            for (box in boxes) if (box.page == index) {
                // Whole pixels, so no edge is half covered.
                canvas.drawRect(
                    kotlin.math.floor(box.left * bitmap.width),
                    kotlin.math.floor(box.top * bitmap.height),
                    kotlin.math.ceil(box.right * bitmap.width),
                    kotlin.math.ceil(box.bottom * bitmap.height),
                    black,
                )
            }
            addPicturePage(output, jpeg(bitmap, quality), bitmap.width, bitmap.height, width, height)
            bitmap.recycle()
        }
        save(output)
    }
}

fun Workspace.redact(file: File, boxes: List<Box>, scale: Float = 2f, quality: Int = 88, progress: Progress = Progress.None): File {
    val usable = boxes.filter { it.right > it.left && it.bottom > it.top }
    if (usable.isEmpty()) throw UserError("Draw at least one box over what you want to remove.")
    return rasterize(file, scale, quality, usable, progress)
}

/** Every page as a JPG, named after its number. */
fun Workspace.pagesToJpg(file: File, scale: Float, quality: Int, progress: Progress = Progress.None): List<Pair<String, File>> =
    PageReader(file).use { reader ->
        (0 until reader.pageCount).map { index ->
            progress.step(index, reader.pageCount)
            val bitmap = reader.draw(index, scale, MAX_PIXELS * 2)
            val output = newFile("jpg")
            output.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, quality, it) }
            bitmap.recycle()
            "page-${index + 1}.jpg" to output
        }
    }

/** The selectable text of a PDF. */
fun Workspace.extractText(file: File, markPages: Boolean, progress: Progress = Progress.None): File {
    val chunks = mutableListOf<String>()
    var found = false
    PageReader(file).use { reader ->
        for (index in 0 until reader.pageCount) {
            progress.step(index, reader.pageCount)
            val text = reader.text(index)
            found = found || text.isNotEmpty()
            if (markPages) chunks += "--- Page ${index + 1} ---\n$text".trim() else if (text.isNotEmpty()) chunks += text
        }
    }
    if (!found) throw UserError("This PDF has no selectable text. If it is a scan, use OCR first.")
    return newFile("txt").apply { writeText(chunks.joinToString("\n\n") + "\n") }
}
