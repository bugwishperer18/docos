package io.github.bugwishperer18.docos.engine

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.text.TextPaint
import android.text.TextUtils
import java.io.File
import kotlin.math.min

// The header and the contents pages of a bundle. The sizes follow orderly_bundle.py.

private fun textPaint(typeface: Typeface, size: Float) = TextPaint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG or Paint.LINEAR_TEXT_FLAG).apply {
    this.typeface = typeface
    textSize = size
    color = Color.rgb(20, 26, 33)
}

private fun shortened(text: String, paint: TextPaint, room: Float) =
    TextUtils.ellipsize(text, paint, room, TextUtils.TruncateAt.END).toString()

/** The name of the document in the top right corner, and which of its pages this is. */
fun bundleHeader(header: String, number: Int, total: Int, size: Float, fonts: Fonts) = PageDrawing { canvas, width, height ->
    val paint = textPaint(fonts.regular, size)
    val insetX = min(18f, width * 0.05f)
    val insetY = min(12f, height * 0.05f)
    val padding = 3f
    // Every page of a document gets the same wording, so leave room for the longest count.
    val longest = if (total > 1) paint.measureText(" (Page $total of $total)") else 0f
    val label = shortened(header, paint, width - 2 * insetX - 2 * padding - longest)
    val text = if (total > 1) "$label (Page $number of $total)" else label
    val boxWidth = paint.measureText(text) + 2 * padding
    val boxHeight = size * 1.5f
    val left = width - insetX - boxWidth
    canvas.drawRect(left, insetY, left + boxWidth, insetY + boxHeight, Paint().apply { color = Color.WHITE })
    canvas.drawText(text, left + padding, insetY + size * 1.08f, paint)
}

private const val A4_WIDTH = 595
private const val A4_HEIGHT = 842
private const val MARGIN = 60f
private const val TITLE_SPACE = 52f
private const val LINE_HEIGHT = 21f

/** Lists each header and page count pair with the page where it starts in the bundle. */
internal fun Workspace.contentsPages(documents: List<Pair<String, Int>>, fonts: Fonts): File {
    val space = A4_HEIGHT - 2 * MARGIN
    val first = ((space - TITLE_SPACE) / LINE_HEIGHT).toInt()
    val pages = listOf(documents.take(first)) + documents.drop(first).chunked((space / LINE_HEIGHT).toInt())
    val pdf = PdfDocument()
    val output = newFile("pdf")
    try {
        var start = pages.size + 1
        pages.forEachIndexed { index, lines ->
            val page = pdf.startPage(PdfDocument.PageInfo.Builder(A4_WIDTH, A4_HEIGHT, index + 1).create())
            var y = MARGIN
            if (index == 0) {
                page.canvas.drawText("Table of Contents", MARGIN, y + 20f, textPaint(fonts.bold, 20f))
                y += TITLE_SPACE
            }
            for ((header, count) in lines) {
                y += LINE_HEIGHT
                drawLine(page.canvas, y, header, start.toString(), textPaint(fonts.regular, 11f))
                start += count
            }
            pdf.finishPage(page)
        }
        output.outputStream().use(pdf::writeTo)
    } finally {
        pdf.close()
    }
    return output
}

private fun drawLine(canvas: Canvas, y: Float, header: String, number: String, paint: TextPaint) {
    val right = A4_WIDTH - MARGIN
    val numberWidth = paint.measureText(number)
    // Four digits of space keep the ends of long headers in line.
    val numberSpace = maxOf(numberWidth, paint.measureText("0000")) + paint.textSize
    val label = shortened(header, paint, right - numberSpace - MARGIN)
    canvas.drawText(label, MARGIN, y, paint)
    canvas.drawText(number, right - numberWidth, y, paint)
    val from = MARGIN + paint.measureText(label) + paint.textSize / 2
    val to = right - numberSpace + paint.textSize / 2
    val dots = textPaint(paint.typeface, paint.textSize).apply { color = Color.rgb(158, 166, 178) }
    // The dots are text, because Chrome copies a page with wide gaps in its lines one letter at a time.
    val dot = dots.measureText(".")
    val count = ((to - from) / dot).toInt()
    // Starting from the right lines the dots up from row to row.
    if (count > 2) canvas.drawText(".".repeat(count), to - count * dot, y, dots)
}
