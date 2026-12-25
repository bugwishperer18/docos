package io.github.bugwishperer18.docos.engine

import android.content.res.AssetManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import com.tom_roush.pdfbox.multipdf.LayerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDPage
import com.tom_roush.pdfbox.pdmodel.PDPageContentStream
import com.tom_roush.pdfbox.util.Matrix
import java.io.File
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min

/** Draws on a page as a reader sees it: points from its top left corner. The preview on screen uses the same code. */
fun interface PageDrawing {
    fun draw(canvas: Canvas, width: Float, height: Float)
}

/** Fonts that cover English and Nepali. Android draws other scripts with its own fonts. */
class Fonts(assets: AssetManager) {
    val regular: Typeface = Typeface.createFromAsset(assets, "Mukta-Regular.ttf")
    val bold: Typeface = Typeface.createFromAsset(assets, "Mukta-Bold.ttf")
    val handwriting: Typeface = Typeface.createFromAsset(assets, "Kalam-Regular.ttf")
}

/** The visible size of a page, and the matrix from its visible bottom left corner to page coordinates. */
class VisiblePage(val width: Float, val height: Float, val matrix: Matrix)

fun visiblePage(page: PDPage): VisiblePage {
    val media = page.mediaBox
    val crop = page.cropBox
    var left = max(media.lowerLeftX, crop.lowerLeftX)
    var bottom = max(media.lowerLeftY, crop.lowerLeftY)
    var right = min(media.upperRightX, crop.upperRightX)
    var top = min(media.upperRightY, crop.upperRightY)
    if (right <= left || top <= bottom) {
        left = media.lowerLeftX
        bottom = media.lowerLeftY
        right = media.upperRightX
        top = media.upperRightY
    }
    val width = right - left
    val height = top - bottom
    return when (Math.floorMod(page.rotation, 360)) {
        90 -> VisiblePage(height, width, Matrix(0f, 1f, -1f, 0f, right, bottom))
        180 -> VisiblePage(width, height, Matrix(-1f, 0f, 0f, -1f, right, top))
        270 -> VisiblePage(height, width, Matrix(0f, -1f, 1f, 0f, left, top))
        else -> VisiblePage(width, height, Matrix(1f, 0f, 0f, 1f, left, bottom))
    }
}

/** What to draw on a page. Pages of one size with the same [key] share one drawing in the file. */
class PageOverlay(val page: Int, val key: Any, val drawing: PageDrawing)

/** Adds drawings on top of pages. Text stays text, with its font inside the file. */
fun Workspace.drawOnPages(document: PDDocument, overlays: List<PageOverlay>) {
    if (overlays.isEmpty()) return
    val drawn = LinkedHashMap<Any, Int>()
    val pdf = PdfDocument()
    val drawings = newFile("pdf")
    try {
        for (overlay in overlays) {
            val size = visiblePage(document.getPage(overlay.page))
            drawn.getOrPut(Triple(overlay.key, size.width, size.height)) {
                val info = PdfDocument.PageInfo.Builder(ceil(size.width).toInt(), ceil(size.height).toInt(), drawn.size + 1).create()
                val page = pdf.startPage(info)
                overlay.drawing.draw(page.canvas, size.width, size.height)
                pdf.finishPage(page)
                // The drawing's place in the file, counted from 0.
                drawn.size
            }
        }
        drawings.outputStream().use(pdf::writeTo)
    } finally {
        pdf.close()
    }
    val importer = LayerUtility(document)
    val forms = PDDocument.load(drawings).use { source -> drawn.values.associateWith { importer.importPageAsForm(source, it) } }
    drawings.delete()
    for (overlay in overlays) {
        val page = document.getPage(overlay.page)
        val size = visiblePage(page)
        val form = forms.getValue(drawn.getValue(Triple(overlay.key, size.width, size.height)))
        PDPageContentStream(document, page, PDPageContentStream.AppendMode.APPEND, true, true).use {
            it.saveGraphicsState()
            it.transform(size.matrix)
            // The drawing's page is rounded up to whole points, and its origin is at the bottom.
            it.transform(Matrix.getTranslateInstance(0f, size.height - ceil(size.height)))
            it.drawForm(form)
            it.restoreGraphicsState()
        }
    }
}

enum class Place(val label: String) {
    TopLeft("Top left"),
    TopCenter("Top center"),
    TopRight("Top right"),
    Center("Center"),
    BottomLeft("Bottom left"),
    BottomCenter("Bottom center"),
    BottomRight("Bottom right"),
}

/** Where a drawing goes: a named place, or a spot as shares of the page once the person has dragged it. */
data class Position(val place: Place, val margin: Float = 36f, val x: Float? = null, val y: Float? = null) {
    fun topLeft(pageWidth: Float, pageHeight: Float, width: Float, height: Float): Pair<Float, Float> {
        if (x != null && y != null) {
            return (x * pageWidth).coerceIn(0f, max(0f, pageWidth - width)) to (y * pageHeight).coerceIn(0f, max(0f, pageHeight - height))
        }
        val left = when (place) {
            Place.TopLeft, Place.BottomLeft -> margin
            Place.TopRight, Place.BottomRight -> pageWidth - width - margin
            else -> (pageWidth - width) / 2
        }
        val top = when (place) {
            Place.TopLeft, Place.TopCenter, Place.TopRight -> margin
            Place.Center -> (pageHeight - height) / 2
            else -> pageHeight - height - margin
        }
        return left to top
    }
}

private fun ink(typeface: Typeface, size: Float, opacity: Float) = Paint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG or Paint.LINEAR_TEXT_FLAG).apply {
    this.typeface = typeface
    textSize = size
    color = Color.rgb(20, 26, 33)
    alpha = (opacity * 255).toInt().coerceIn(0, 255)
}

/** A stamp or signature that has a box on the page, so the person can drag it. */
abstract class PlacedDrawing : PageDrawing {
    abstract fun box(width: Float, height: Float): RectF
}

class TextStamp(
    private val text: String,
    private val fonts: Fonts,
    private val size: Float,
    private val opacity: Float,
    private val rotation: Float,
    private val position: Position,
) : PlacedDrawing() {
    init {
        if (text.isBlank()) throw UserError("Enter the words for the stamp.")
    }

    override fun box(width: Float, height: Float): RectF {
        val textWidth = ink(fonts.bold, size, opacity).measureText(text)
        val (left, top) = position.topLeft(width, height, textWidth, size)
        return RectF(left, top, left + textWidth, top + size)
    }

    override fun draw(canvas: Canvas, width: Float, height: Float) {
        val box = box(width, height)
        canvas.save()
        canvas.rotate(-rotation, box.centerX(), box.centerY())
        canvas.drawText(text, box.left, box.centerY() + size / 3, ink(fonts.bold, size, opacity))
        canvas.restore()
    }
}

/** Something with a fixed shape that takes [widthShare] of the page. */
abstract class ShapedDrawing(private val ratio: Float, private val widthShare: Float, private val position: Position) : PlacedDrawing() {
    override fun box(width: Float, height: Float): RectF {
        val boxWidth = width * widthShare
        val boxHeight = boxWidth * ratio
        val (left, top) = position.topLeft(width, height, boxWidth, boxHeight)
        return RectF(left, top, left + boxWidth, top + boxHeight)
    }
}

class PictureDrawing(private val picture: Bitmap, widthShare: Float, private val opacity: Float, position: Position) :
    ShapedDrawing(picture.height.toFloat() / picture.width, widthShare, position) {
    override fun draw(canvas: Canvas, width: Float, height: Float) {
        val paint = Paint(Paint.FILTER_BITMAP_FLAG).apply { alpha = (opacity * 255).toInt() }
        canvas.drawBitmap(picture, null, box(width, height), paint)
    }
}

/** A drawn signature. Points are shares of the pad's width, and the pad is [PAD_RATIO] times as high as it is wide. */
class DrawnSignature(private val strokes: List<List<Pair<Float, Float>>>, widthShare: Float, private val opacity: Float, position: Position) :
    ShapedDrawing(PAD_RATIO, widthShare, position) {
    init {
        if (strokes.none { it.isNotEmpty() }) throw UserError("Draw your signature first.")
    }

    override fun draw(canvas: Canvas, width: Float, height: Float) {
        val box = box(width, height)
        val paint = ink(Typeface.DEFAULT, 1f, opacity).apply {
            style = Paint.Style.STROKE
            strokeWidth = box.width() * STROKE_SHARE
            strokeCap = Paint.Cap.ROUND
            strokeJoin = Paint.Join.ROUND
        }
        canvas.save()
        canvas.translate(box.left, box.top)
        // One path, so that crossing strokes do not show through each other.
        canvas.drawPath(strokePath(strokes, box.width()), paint)
        canvas.restore()
    }

    companion object {
        const val PAD_RATIO = 0.42f
        const val STROKE_SHARE = 0.012f

        fun strokePath(strokes: List<List<Pair<Float, Float>>>, scale: Float) = Path().apply {
            for (stroke in strokes) {
                if (stroke.isEmpty()) continue
                val points = stroke.map { (x, y) -> x * scale to y * scale }
                moveTo(points[0].first, points[0].second)
                if (points.size == 1) lineTo(points[0].first + 0.01f, points[0].second)
                for (index in 1 until points.size) {
                    val (x, y) = points[index - 1]
                    val (nextX, nextY) = points[index]
                    quadTo(x, y, (x + nextX) / 2, (y + nextY) / 2)
                }
                lineTo(points.last().first, points.last().second)
            }
        }
    }
}

class TypedSignature(private val text: String, private val fonts: Fonts, widthShare: Float, private val opacity: Float, position: Position) :
    ShapedDrawing(260f / 900f, widthShare, position) {
    private val bounds = Rect()

    init {
        ink(fonts.handwriting, SIZE, 1f).getTextBounds(text, 0, text.length, bounds)
        if (text.isBlank() || bounds.isEmpty) throw UserError("Type your name first.")
    }

    override fun draw(canvas: Canvas, width: Float, height: Float) {
        val box = box(width, height)
        // A short name keeps a natural size, and a long one shrinks to fit the box.
        val scale = minOf(box.height() * 0.55f / SIZE, box.width() * 0.95f / bounds.width(), box.height() * 0.95f / bounds.height())
        canvas.save()
        canvas.translate(box.centerX(), box.centerY())
        canvas.scale(scale, scale)
        canvas.drawText(text, -bounds.exactCenterX(), -bounds.exactCenterY(), ink(fonts.handwriting, SIZE, opacity))
        canvas.restore()
    }

    private companion object {
        const val SIZE = 200f
    }
}

data class NumberStyle(
    val place: Place = Place.BottomCenter,
    val start: Int = 1,
    val size: Float = 11f,
    val opacity: Float = 0.9f,
    val margin: Float = 36f,
    val prefix: String = "Page ",
    val suffix: String = "",
    val includeTotal: Boolean = false,
)

fun pageNumber(style: NumberStyle, index: Int, total: Int, fonts: Fonts) = PageDrawing { canvas, width, height ->
    val last = if (style.includeTotal) " of ${style.start + total - 1}" else ""
    val text = "${style.prefix}${style.start + index}$last${style.suffix}"
    val paint = ink(fonts.regular, style.size, style.opacity)
    val (left, top) = Position(style.place, style.margin).topLeft(width, height, paint.measureText(text), style.size)
    canvas.drawText(text, left, top + style.size, paint)
}

fun Workspace.numberPages(file: File, style: NumberStyle, fonts: Fonts): File = edit(file) { document ->
    val total = document.numberOfPages
    drawOnPages(document, (0 until total).map { PageOverlay(it, it, pageNumber(style, it, total, fonts)) })
}

/** Puts one drawing on every page, or only on [page], counted from 0. */
fun Workspace.stamp(file: File, drawing: PageDrawing, page: Int?): File = edit(file) { document ->
    val pages = if (page == null) (0 until document.numberOfPages) else listOf(page.coerceIn(0, document.numberOfPages - 1))
    drawOnPages(document, pages.map { PageOverlay(it, "stamp", drawing) })
}
