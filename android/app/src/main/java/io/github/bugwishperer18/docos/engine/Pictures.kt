package io.github.bugwishperer18.docos.engine

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.RectF
import androidx.exifinterface.media.ExifInterface
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDPage
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle
import java.io.File
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** A point on a picture, as shares of its width and height. */
data class Spot(val x: Float, val y: Float)

/** The corners of the part to keep, clockwise from the top left. */
data class Corners(val topLeft: Spot, val topRight: Spot, val bottomRight: Spot, val bottomLeft: Spot) {
    val list get() = listOf(topLeft, topRight, bottomRight, bottomLeft)

    /** The same corners after the picture is turned a quarter to the right. */
    fun turned(): Corners {
        fun turn(spot: Spot) = Spot(1 - spot.y, spot.x)
        return Corners(turn(bottomLeft), turn(topLeft), turn(topRight), turn(bottomRight))
    }

    /** Whether the corners go round without crossing, so that the part can be straightened. */
    fun isUsable(): Boolean {
        val points = list
        return points.indices.all { index ->
            val (a, b, c) = Triple(points[index], points[(index + 1) % 4], points[(index + 2) % 4])
            (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x) > 0.002f
        }
    }

    companion object {
        val Whole = Corners(Spot(0f, 0f), Spot(1f, 0f), Spot(1f, 1f), Spot(0f, 1f))
    }
}

enum class Look(val label: String) {
    Original("Photo"),
    Paper("Clean paper"),
    Gray("Gray"),
    BlackWhite("Black and white"),
}

data class Picture(val file: File, val turns: Int = 0, val corners: Corners = Corners.Whole, val look: Look = Look.Original)

/** Opens a picture upright, small enough to work with on a phone. */
fun loadPicture(file: File, maxPixels: Int = MAX_PIXELS): Bitmap {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(file.path, bounds)
    val decoded = if (bounds.outWidth <= 0) {
        // Android does not read TIFF, and the OCR engine's picture library does.
        Recognizer.readTiff(file)
    } else {
        var sample = 1
        while (bounds.outWidth.toLong() * bounds.outHeight / (sample * sample) > maxPixels * 2L) sample *= 2
        BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample })
    } ?: throw UserError("This file could not be read as a picture. Use a JPG, PNG, WebP, HEIC, BMP or TIFF.")
    val shrink = min(1f, sqrt(maxPixels.toFloat() / (decoded.width.toFloat() * decoded.height)))
    val matrix = Matrix().apply { postScale(shrink, shrink) }
    try {
        val exif = ExifInterface(file)
        if (exif.isFlipped) matrix.postScale(-1f, 1f)
        matrix.postRotate(exif.rotationDegrees.toFloat())
    } catch (_: Exception) {
        // The picture has no notes about its orientation.
    }
    val turned = if (matrix.isIdentity) decoded else Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, matrix, true)
    val opaque = Bitmap.createBitmap(turned.width, turned.height, Bitmap.Config.ARGB_8888)
    Canvas(opaque).apply {
        drawColor(Color.WHITE)
        drawBitmap(turned, 0f, 0f, null)
    }
    if (turned !== decoded) turned.recycle()
    decoded.recycle()
    return opaque
}

fun turn(bitmap: Bitmap, quarters: Int): Bitmap = if (quarters % 4 == 0) bitmap else {
    Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, Matrix().apply { postRotate(90f * quarters) }, true)
}

/** The picture as it will look on its page. */
fun prepare(picture: Picture, maxPixels: Int = MAX_PIXELS): Bitmap {
    val upright = turn(loadPicture(picture.file, maxPixels), picture.turns)
    val straight = if (picture.corners == Corners.Whole) upright else straighten(upright, picture.corners)
    return if (picture.look == Look.Original) straight else cleanUp(straight, picture.look)
}

/** Cuts out the part between [corners] and removes the slant of the camera. */
fun straighten(bitmap: Bitmap, corners: Corners): Bitmap {
    if (!corners.isUsable()) throw UserError("Move the corners so that they do not cross.")
    val points = corners.list.map { it.x * bitmap.width to it.y * bitmap.height }

    fun side(first: Int, second: Int) = hypot(points[first].first - points[second].first, points[first].second - points[second].second)
    val width = max(side(0, 1), side(3, 2)).roundToInt().coerceAtLeast(8)
    val height = max(side(0, 3), side(1, 2)).roundToInt().coerceAtLeast(8)
    val matrix = Matrix()
    val from = points.flatMap { listOf(it.first, it.second) }.toFloatArray()
    val to = floatArrayOf(0f, 0f, width.toFloat(), 0f, width.toFloat(), height.toFloat(), 0f, height.toFloat())
    matrix.setPolyToPoly(from, 0, to, 0, 4)
    val output = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    Canvas(output).apply {
        drawColor(Color.WHITE)
        drawBitmap(bitmap, matrix, Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG))
    }
    return output
}

private fun gray(color: Int) = (Color.red(color) * 77 + Color.green(color) * 150 + Color.blue(color) * 29) shr 8

/** Evens out shadows by comparing each spot with the paper around it. */
private fun cleanUp(bitmap: Bitmap, look: Look): Bitmap {
    val width = bitmap.width
    val height = bitmap.height
    val smallWidth = max(2, width / 32)
    val smallHeight = max(2, height / 32)
    val small = Bitmap.createScaledBitmap(bitmap, smallWidth, smallHeight, true)
    val cells = IntArray(smallWidth * smallHeight)
    small.getPixels(cells, 0, smallWidth, 0, 0, smallWidth, smallHeight)
    // The lightest cell nearby is paper, not ink.
    val paper = IntArray(cells.size) { index ->
        val x = index % smallWidth
        val y = index / smallWidth
        var best = cells[index]
        for (nearY in max(0, y - 1)..min(smallHeight - 1, y + 1)) for (nearX in max(0, x - 1)..min(smallWidth - 1, x + 1)) {
            val near = cells[nearY * smallWidth + nearX]
            if (gray(near) > gray(best)) best = near
        }
        best
    }
    small.recycle()
    val paperSmall = Bitmap.createBitmap(paper, smallWidth, smallHeight, Bitmap.Config.ARGB_8888)
    val paperFull = Bitmap.createScaledBitmap(paperSmall, width, height, true)
    paperSmall.recycle()

    val output = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    val row = IntArray(width)
    val paperRow = IntArray(width)
    fun even(value: Int, around: Int): Int {
        // Slightly past white, so that paper grain disappears.
        return min(255, value * 268 / max(40, around))
    }
    for (y in 0 until height) {
        bitmap.getPixels(row, 0, width, 0, y, width, 1)
        paperFull.getPixels(paperRow, 0, width, 0, y, width, 1)
        for (x in 0 until width) {
            val color = row[x]
            val around = paperRow[x]
            row[x] = if (look == Look.Paper) {
                Color.rgb(
                    even(Color.red(color), Color.red(around)),
                    even(Color.green(color), Color.green(around)),
                    even(Color.blue(color), Color.blue(around)),
                )
            } else {
                val value = even(gray(color), gray(around))
                if (look == Look.Gray) Color.rgb(value, value, value) else if (value < 185) Color.BLACK else Color.WHITE
            }
        }
        output.setPixels(row, 0, width, 0, y, width, 1)
    }
    paperFull.recycle()
    return output
}

/** Finds a light sheet of paper on a darker background. Returns null when there is no clear one. */
fun findPaper(bitmap: Bitmap): Corners? {
    val scale = 160f / max(bitmap.width, bitmap.height)
    val width = max(8, (bitmap.width * scale).roundToInt())
    val height = max(8, (bitmap.height * scale).roundToInt())
    val small = Bitmap.createScaledBitmap(bitmap, width, height, true)
    val pixels = IntArray(width * height)
    small.getPixels(pixels, 0, width, 0, 0, width, height)
    if (small !== bitmap) small.recycle()
    val tones = IntArray(pixels.size) { gray(pixels[it]) }
    val threshold = splitTone(tones) ?: return null
    // The largest connected light area.
    val group = IntArray(tones.size)
    var best = 0
    var bestSize = 0
    var next = 0
    val queue = IntArray(tones.size)
    for (start in tones.indices) {
        if (group[start] != 0 || tones[start] < threshold) continue
        next++
        var head = 0
        var tail = 0
        queue[tail++] = start
        group[start] = next
        while (head < tail) {
            val at = queue[head++]
            val x = at % width
            for (near in intArrayOf(at - width, at + width, if (x > 0) at - 1 else -1, if (x < width - 1) at + 1 else -1)) {
                if (near in tones.indices && group[near] == 0 && tones[near] >= threshold) {
                    group[near] = next
                    queue[tail++] = near
                }
            }
        }
        if (tail > bestSize) {
            bestSize = tail
            best = next
        }
    }
    val inside = tones.indices.filter { group[it] == best }
    if (inside.size < tones.size * 0.15) return null
    fun corner(score: (Int, Int) -> Int): Spot {
        val at = inside.maxBy { score(it % width, it / width) }
        return Spot((at % width + 0.5f) / width, (at / width + 0.5f) / height)
    }
    val corners = Corners(
        corner { x, y -> -x - y },
        corner { x, y -> x - y },
        corner { x, y -> x + y },
        corner { x, y -> y - x },
    )
    if (!corners.isUsable()) return null
    val area = corners.list.let { points ->
        abs(points.indices.sumOf { index ->
            val (a, b) = points[index] to points[(index + 1) % 4]
            (a.x * b.y - b.x * a.y).toDouble()
        }) / 2
    }
    // A sheet fills its own outline. Anything else is a patch of light.
    val filled = inside.size.toDouble() / tones.size / area
    return corners.takeIf { area in 0.15..0.97 && filled > 0.8 }
}

/** The tone that best separates light from dark (Otsu), or null when the picture has only one tone. */
private fun splitTone(tones: IntArray): Int? {
    val counts = IntArray(256)
    tones.forEach { counts[it]++ }
    val total = tones.size.toDouble()
    val sum = counts.indices.sumOf { it.toDouble() * counts[it] }
    var below = 0.0
    var belowSum = 0.0
    var best = 0.0
    var threshold = 0
    var difference = 0.0
    for (tone in 0 until 255) {
        below += counts[tone]
        belowSum += tone.toDouble() * counts[tone]
        if (below == 0.0 || below == total) continue
        val gap = (sum - belowSum) / (total - below) - belowSum / below
        val score = below * (total - below) * gap * gap
        if (score > best) {
            best = score
            threshold = tone + 1
            difference = gap
        }
    }
    return threshold.takeIf { difference > 35 }
}

enum class PaperSize(val label: String) { A4("A4"), Picture("Same shape as the picture") }

/** One page for each picture, close to [target] bytes if one is given. */
fun Workspace.picturesToPdf(pictures: List<Picture>, paper: PaperSize, target: Long?, progress: Progress = Progress.None): File {
    if (pictures.isEmpty()) throw UserError("Add at least one picture.")
    if (target != null && target < MIN_TARGET_BYTES) throw UserError("The target size must be at least 40 KB.")
    val steps = listOf(1f to 86, 1f to 72, 0.82f to 68, 0.7f to 60, 0.57f to 54, 0.46f to 48, 0.36f to 42, 0.27f to 36, 0.2f to 30)
    var best: File? = null
    for ((scale, quality) in steps) {
        val candidate = newDocument().use { document ->
            pictures.forEachIndexed { index, picture ->
                progress.step(index, pictures.size)
                addPicture(document, prepare(picture), scale, quality, paper)
            }
            save(document)
        }
        if (best == null || candidate.length() < best.length()) best = candidate
        if (target == null || best.length() <= target) break
    }
    return best!!
}

private fun addPicture(document: PDDocument, picture: Bitmap, scale: Float, quality: Int, paper: PaperSize) {
    val bitmap = if (scale >= 1f) picture else {
        Bitmap.createScaledBitmap(picture, max(1, (picture.width * scale).toInt()), max(1, (picture.height * scale).toInt()), true)
    }
    val wide = picture.width > picture.height
    val ratio = picture.width.toFloat() / picture.height
    val (width, height) = when {
        paper == PaperSize.A4 && wide -> A4_LONG to A4_SHORT
        paper == PaperSize.A4 -> A4_SHORT to A4_LONG
        wide -> A4_LONG to max(3f, A4_LONG / ratio)
        else -> max(3f, A4_LONG * ratio) to A4_LONG
    }
    val fit = min(width / picture.width, height / picture.height)
    val drawnWidth = picture.width * fit
    val drawnHeight = picture.height * fit
    val left = (width - drawnWidth) / 2
    val bottom = (height - drawnHeight) / 2
    val page = PDPage(PDRectangle(width, height))
    document.addPage(page)
    drawJpeg(document, page, jpeg(bitmap, quality), bitmap.width, bitmap.height, RectF(left, bottom, left + drawnWidth, bottom + drawnHeight))
    if (bitmap !== picture) bitmap.recycle()
    picture.recycle()
}

private const val A4_SHORT = 595.28f
private const val A4_LONG = 841.89f
