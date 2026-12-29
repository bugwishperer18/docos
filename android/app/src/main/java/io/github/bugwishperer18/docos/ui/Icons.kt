package io.github.bugwishperer18.docos.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** The site's icons, from templates/_icons.html: one 32 point grid and one stroke. The accent marks what the tool changes. */
enum class Glyph(line: String, accent: String = "", filled: String = "") {
    Join("M4.5 7.5h13v17h-13z M17.5 7.5h10v17h-10", accent = "M14.5 16h6M17.5 13v6"),
    Split("M12.5 5.5h-7v21h7M19.5 5.5h7v21h-7", accent = "M16 4v3M16 10.5v3M16 17v3M16 23.5v4"),
    Organize("M5.5 5.5h9v9h-9zM5.5 17.5h9v9h-9zM17.5 17.5h9v9h-9z", accent = "M19 3.8l8.7 2.3l-2.3 8.7l-8.7-2.3z"),
    Rotate("M5.5 13.5h17v13h-17z", accent = "M12 5.5h9.5a5 5 0 0 1 5 5v1M23.7 9l2.8 2.8L29.3 9"),
    Crop("M9.5 3.5v19h19", accent = "M3.5 9.5h19v19"),
    Number("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5", accent = "M13.5 22.5h5M16 22.5v-8l-2.3 1.7"),
    Orderly("M9.5 4.5h15v19h-15z M6.5 8.5v19h15", accent = "M13 10h8M13 14h8M13 18h4.5"),
    Compress("M7.5 11.5h17v9h-17z", accent = "M16 3v5M13.3 5.7L16 8.4l2.7-2.7M16 29v-5M13.3 26.3L16 23.6l2.7 2.7"),
    Convert("M23.5 15V9.5l-5-5h-10v23H15 M18.5 4.5v5h5", accent = "M18 20h9.5M25 17.3l2.7 2.7M27.5 25H18M20.5 27.7L17.8 25"),
    Images("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5", accent = "M8.5 24l4.5-5.5l3.5 4l2-2.2l5 5.2 M11.7 13a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0 -3.2 0z"),
    Text("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5", accent = "M12 15.5v-1.5h8v1.5M16 14v9M14.3 23h3.4"),
    Sign("M23.5 15V9.5l-5-5h-10v23h3 M18.5 4.5v5h5", accent = "M12.5 24c2.5-1 4.5-8.5 6.5-8.5s-.5 7 1.3 7s2-3.5 3.3-3.5s.5 3 4.4 2.3"),
    Stamp("M12.8 16.5c.6-2.5-1.8-4-1.8-7a5 5 0 0 1 10 0c0 3-2.4 4.5-1.8 7 M7.5 16.5h17v5.5h-17z", accent = "M7.5 27h17"),
    Forms("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5 M18.8 16h1.7", accent = "M12 14h4v4h-4zM12 22.5h8"),
    Redact("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5 M12 13.5h5M12 23h6", filled = "M12 16.5h8.5v3.3H12z"),
    Lock("M23.5 15V9.5l-5-5h-10v23H15 M18.5 4.5v5h5", accent = "M18.5 21.5h9v6.5h-9zM20.5 21.5v-2a2.5 2.5 0 0 1 5 0v2"),
    Unlock("M23.5 15V9.5l-5-5h-10v23H15 M18.5 4.5v5h5", accent = "M18.5 21.5h9v6.5h-9zM20.5 21.5v-3a2.5 2.5 0 0 1 4.7-1.2"),
    Clean("M23.5 15V9.5l-5-5h-10v23H15 M18.5 4.5v5h5", accent = "M17.2 23.2l5.5-5.5l5 5l-5 5h-3zM20 20.5l5 5M22.7 27.7h5.3"),
    Flatten("M4.5 21l11.5 5.5L27.5 21 M4.5 16.5L16 22l11.5-5.5L16 11z", accent = "M16 3v8.5M13 8.7l3 3l3-3"),
    Metadata("M23.5 15V9.5l-5-5h-10v23H15 M18.5 4.5v5h5", accent = "M18 18h5.5l5 5l-5 5l-5.5-5.5z", filled = "M20.1 20.8a0.7 0.7 0 1 0 1.4 0a0.7 0.7 0 1 0 -1.4 0z"),
    Batch("M8.5 11.5h15v16h-15z M8.5 7.5h15", accent = "M8.5 3.5h15M13 19.5l2.3 2.3l4-4.3"),
    Ocr("M8.5 4.5h10l5 5v18h-15z M18.5 4.5v5h5 M12 12h6M12 20h8M12 23.5h5", accent = "M4 16h24"),
    Scan("M8.5 6.5h15v19h-15z", accent = "M4 11V4.5h6.5M21.5 4.5H28V11M28 21v6.5h-6.5M10.5 27.5H4V21"),

    // Controls
    Back("M19.5 7L10.5 16l9 9"),
    Close("M8.5 8.5l15 15M23.5 8.5l-15 15"),
    Search("M21.5 14a7.5 7.5 0 1 1 -15 0a7.5 7.5 0 1 1 15 0zM19.5 19.5l6.5 6.5"),
    Up("M16 25V8M9 15l7-7l7 7"),
    Down("M16 7v17M9 17l7 7l7-7"),
    Turn("M24.5 16a8.5 8.5 0 1 1 -2.7 -6.2L25 13M25 7v6h-6"),
    Remove("M7 9.5h18M12.5 9.5V6.5h7v3M9 9.5l1 16h12l1-16M13.5 14v7.5M18.5 14v7.5"),
    Edit("M7 25l1.5-5.5L21 7l4 4L12.5 23.5z"),
    Plus("M16 7v18M7 16h18"),
    Check("M7 17l6 6L25.5 10"),
    Camera("M5.5 10.5h5l2-3.5h7l2 3.5h5v14.5h-21zM20.5 17.5a4.5 4.5 0 1 1 -9 0a4.5 4.5 0 1 1 9 0z"),
    Right("M12.5 7l9 9l-9 9"),
    Fold("M9.5 13l6.5 6.5l6.5-6.5");

    val line: Path by lazy { PathParser().parsePathString(line).toPath() }
    val accent: Path by lazy { PathParser().parsePathString(accent).toPath() }
    val filled: Path by lazy { PathParser().parsePathString(filled).toPath() }
}

private val MarkPage = PathParser().parsePathString("M18 13h14c11 0 18 7.5 18 19s-7 19-18 19H18V13Z").toPath()
private val MarkLines = PathParser().parsePathString("M27 24h10M27 32h12M27 40h8").toPath()

/** static/docos-mark.svg */
@Composable
fun DocosMark(size: Dp) {
    Canvas(Modifier.size(size)) {
        scale(this.size.width / 64f, pivot = androidx.compose.ui.geometry.Offset.Zero) {
            drawRoundRect(PanelBlue, size = Size(64f, 64f), cornerRadius = CornerRadius(14f))
            drawPath(MarkPage, Color.White, style = Stroke(5f, join = StrokeJoin.Round))
            drawPath(MarkLines, Color(0xFF69DED2), style = Stroke(4f, cap = StrokeCap.Round))
        }
    }
}

/** Decoration only. The control around it carries the name. */
@Composable
fun GlyphIcon(glyph: Glyph, modifier: Modifier = Modifier, size: Dp = 28.dp, color: Color = LocalContentColor.current, accent: Color = MaterialTheme.colorScheme.primary) {
    Canvas(modifier.size(size)) {
        val stroke = Stroke(width = 1.7f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        scale(this.size.width / 32f, pivot = androidx.compose.ui.geometry.Offset.Zero) {
            drawPath(glyph.line, color, style = stroke)
            drawPath(glyph.accent, accent, style = stroke)
            drawPath(glyph.filled, accent)
        }
    }
}
