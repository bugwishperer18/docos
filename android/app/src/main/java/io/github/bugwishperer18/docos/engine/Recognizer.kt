package io.github.bugwishperer18.docos.engine

import android.content.res.AssetManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Process
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.multipdf.LayerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDPage
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream
import com.tom_roush.pdfbox.pdmodel.PDResources
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle
import com.tom_roush.pdfbox.util.Matrix
import org.bytedeco.javacpp.BytePointer
import org.bytedeco.javacpp.SizeTPointer
import org.bytedeco.leptonica.PIX
import org.bytedeco.leptonica.global.leptonica
import org.bytedeco.tesseract.TessBaseAPI
import org.bytedeco.tesseract.TessPDFRenderer
import java.io.File
import kotlin.math.abs
import kotlin.math.roundToInt

enum class Language(val label: String, internal val code: String) {
    English("English", "eng"),
    Nepali("Nepali", "nep"),
    Both("Nepali and English", "nep+eng"),
}

data class OcrOptions(
    val language: Language = Language.English,
    /** Judge each area against its surroundings. This rescues shadowed photos but loses faint text. */
    val photo: Boolean = false,
    val straighten: Boolean = false,
    /** Read pages that already have text again. They become pictures, so the old text does not stay behind. */
    val everyPage: Boolean = false,
)

/** What OCR did, so the screen can say so. Pages are counted from 0. */
class OcrResult(val file: File, val read: List<Int>, val skipped: List<Int>, val empty: List<Int>)

/** Finds text in scans with Tesseract, on the phone. */
class Recognizer(private val assets: AssetManager, private val dataFolder: File) {

    /** Puts the text behind each scanned page, so it can be searched and copied. */
    fun recognize(workspace: Workspace, file: File, options: OcrOptions, progress: Progress = Progress.None): OcrResult {
        requireEngine()
        copyData()
        val read = mutableListOf<Int>()
        val skipped = mutableListOf<Int>()
        val empty = mutableListOf<Int>()
        // The pages in the engine's own file, which leaves out blank ones.
        val written = mutableListOf<Int>()
        val base = File(workspace.folder, "ocr-${System.nanoTime()}")
        val tesseract = TessBaseAPI()
        return workspace.load(file).use { document ->
            try {
                if (tesseract.Init(dataFolder.path, options.language.code) != 0) throw UserError("The text recognition engine did not start. Close other apps and try again.")
                if (options.photo) tesseract.SetVariable("thresholding_method", "2")
                val renderer = TessPDFRenderer(base.path, dataFolder.path, true)
                try {
                    renderer.BeginDocument("")
                    PageReader(file).use { reader ->
                        for (index in 0 until reader.pageCount) {
                            progress.step(index, reader.pageCount)
                            if (!options.everyPage && reader.text(index).isNotBlank()) {
                                skipped += index
                                continue
                            }
                            val text = readPage(tesseract, renderer, reader, document, index, options)
                            read += index
                            if (text != null) written += index
                            if (text == null || text.none(Char::isLetterOrDigit)) empty += index
                        }
                    }
                    renderer.EndDocument()
                } finally {
                    // Closing the renderer writes the rest of its file.
                    renderer.deallocate()
                }
            } finally {
                tesseract.End()
                tesseract.deallocate()
            }
            if (read.isEmpty()) return OcrResult(file, read, skipped, empty)
            if (written.isNotEmpty()) addText(document, File("${base.path}.pdf"), written)
            OcrResult(workspace.save(document), read, skipped, empty)
        }
    }

    /** The text of the page, or null when the engine finds nothing to read. */
    private fun readPage(
        tesseract: TessBaseAPI,
        renderer: TessPDFRenderer,
        reader: PageReader,
        document: PDDocument,
        index: Int,
        options: OcrOptions,
    ): String? {
        val (width, height) = reader.size(index)
        var bitmap = reader.draw(index, 300f / 72f)
        val dotsPerInch = (bitmap.width * 72f / width).roundToInt()
        var picture = toPix(bitmap, dotsPerInch)
        try {
            var replace = options.everyPage
            if (options.straighten) {
                val angle = skew(picture)
                if (abs(angle) >= 0.3f) {
                    bitmap = rotated(bitmap, angle)
                    leptonica.pixDestroy(picture)
                    picture = toPix(bitmap, dotsPerInch)
                    replace = true
                }
            }
            if (replace) replaceWithPicture(document, document.getPage(index), bitmap, width, height)
            bitmap.recycle()
            if (!tesseract.ProcessPage(picture, index, "page", null as String?, 0, renderer)) return null
            return tesseract.GetUTF8Text()?.use { String(it.stringBytes, Charsets.UTF_8) }.orEmpty()
        } finally {
            leptonica.pixDestroy(picture)
        }
    }

    /** Lays the invisible text pages over the pages they were read from. */
    private fun addText(document: PDDocument, textPages: File, pages: List<Int>) {
        PDDocument.load(textPages).use { source ->
            val importer = LayerUtility(document)
            pages.forEachIndexed { position, index ->
                val page = document.getPage(index)
                val visible = visiblePage(page)
                val drawn = source.getPage(position).mediaBox
                val form = importer.importPageAsForm(source, position)
                PDPageContentStream(document, page, PDPageContentStream.AppendMode.APPEND, true, true).use {
                    it.saveGraphicsState()
                    it.transform(visible.matrix)
                    it.transform(Matrix.getScaleInstance(visible.width / drawn.width, visible.height / drawn.height))
                    it.drawForm(form)
                    it.restoreGraphicsState()
                }
            }
        }
        textPages.delete()
    }

    private fun copyData() {
        dataFolder.mkdirs()
        for (name in assets.list("tessdata").orEmpty()) {
            val target = File(dataFolder, name)
            val size = assets.open("tessdata/$name").use { it.available().toLong() }
            if (target.length() == size) continue
            assets.open("tessdata/$name").use { input -> target.outputStream().use(input::copyTo) }
        }
    }

    companion object {
        /** The engine has no 32-bit build. */
        val isAvailable: Boolean get() = Process.is64Bit()

        private fun requireEngine() {
            if (!isAvailable) throw UserError("Text recognition needs a 64-bit phone, and this one runs apps in 32 bits.")
        }

        /** Reads the first page of a TIFF, or returns null if the file is something else. */
        fun readTiff(file: File): Bitmap? {
            if (!isAvailable) return null
            val start = ByteArray(4)
            if (file.inputStream().use { it.read(start) } < 4) return null
            val mark = String(start, Charsets.ISO_8859_1)
            if (!mark.startsWith("II*") && !mark.startsWith("MM\u0000*")) return null
            val picture = leptonica.pixRead(file.path) ?: return null
            try {
                val data = BytePointer(null as BytePointer?)
                val size = SizeTPointer(1)
                if (leptonica.pixWriteMemPng(data, size, picture, 0f) != 0) return null
                val bytes = ByteArray(size.get().toInt())
                data.get(bytes)
                leptonica.lept_free(data)
                return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
            } finally {
                leptonica.pixDestroy(picture)
            }
        }

        private fun toPix(bitmap: Bitmap, dotsPerInch: Int): PIX {
            val width = bitmap.width
            val height = bitmap.height
            val picture = leptonica.pixCreate(width, height, 8) ?: throw OutOfMemoryError()
            leptonica.pixSetResolution(picture, dotsPerInch, dotsPerInch)
            val wordsPerRow = leptonica.pixGetWpl(picture)
            val data = leptonica.pixGetData(picture).capacity(wordsPerRow.toLong() * height)
            val row = IntArray(width)
            val words = IntArray(wordsPerRow)
            for (y in 0 until height) {
                bitmap.getPixels(row, 0, width, 0, y, width, 1)
                words.fill(0)
                for (x in 0 until width) {
                    val color = row[x]
                    val tone = (Color.red(color) * 77 + Color.green(color) * 150 + Color.blue(color) * 29) shr 8
                    // The first pixel is the highest byte of its word.
                    words[x shr 2] = words[x shr 2] or (tone shl (24 - 8 * (x and 3)))
                }
                data.position(y.toLong() * wordsPerRow).put(words, 0, wordsPerRow)
            }
            return picture
        }

        /** How many degrees to turn the page clockwise to make its lines level. */
        private fun skew(picture: PIX): Float {
            val angle = FloatArray(1)
            val confidence = FloatArray(1)
            val result = leptonica.pixFindSkewAndDeskew(picture, 0, angle, confidence)
            if (result != null) leptonica.pixDestroy(result)
            return if (confidence[0] >= 3f) angle[0] else 0f
        }

        private fun rotated(bitmap: Bitmap, degrees: Float): Bitmap {
            val output = Bitmap.createBitmap(bitmap.width, bitmap.height, Bitmap.Config.ARGB_8888)
            Canvas(output).apply {
                drawColor(Color.WHITE)
                rotate(degrees, bitmap.width / 2f, bitmap.height / 2f)
                drawBitmap(bitmap, 0f, 0f, Paint(Paint.FILTER_BITMAP_FLAG))
            }
            bitmap.recycle()
            return output
        }

        private fun replaceWithPicture(document: PDDocument, page: PDPage, bitmap: Bitmap, width: Float, height: Float) {
            for (key in listOf(COSName.CONTENTS, COSName.ANNOTS, COSName.CROP_BOX)) page.cosObject.removeItem(key)
            page.resources = PDResources()
            page.rotation = 0
            page.mediaBox = PDRectangle(width, height)
            page.cropBox = page.mediaBox
            drawJpeg(document, page, jpeg(bitmap, 85), bitmap.width, bitmap.height, RectF(0f, 0f, width, height))
        }
    }
}
