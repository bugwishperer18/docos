package io.github.bugwishperer18.docos.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.CacheDrawScope
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.LocalFontFamilyResolver
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import io.github.bugwishperer18.docos.Tool

/** Everything about the sheet that can move. Places are shares of its width or height. [slow] ones are drawn by hand, like ink. */
private enum class Part(val rest: Float = 0f, val slow: Boolean = false) {
    Turn, Scale(1f), Tilt,
    FrontX, FrontY, FrontTurn, FrontScale(1f), Front(1f),
    MiddleX, MiddleY, MiddleTurn, Middle,
    BackX, BackY, BackTurn, Back,
    Halves, Torn,
    Outline, OutlineTurn, Marks, Trim,
    Ink(slow = true), Blackout, Answer(slow = true), Number, Bare, Gray, Photo,
    Stamp, Tag, TagX(-0.25f), TagY, TagTurn,
    Cover, CoverX, CoverY, CoverTurn, Open,
}

private typealias Pose = FloatArray

private operator fun Pose.get(part: Part) = this[part.ordinal]

private fun pose(vararg parts: Pair<Part, Float>): Pose =
    FloatArray(Part.entries.size) { Part.entries[it].rest }.apply { for ((part, value) in parts) this[part.ordinal] = value }

private val Rest = pose()

private val stack = arrayOf(Part.Scale to 0.88f, Part.FrontX to -0.05f, Part.FrontY to 0.05f, Part.Middle to 1f, Part.Back to 1f, Part.BackX to 0.05f, Part.BackY to -0.05f)
private val tag = arrayOf(Part.Tag to 1f, Part.TagX to 0f)

/** The scenes of static/app.css, by its numbers for phones. Each shows truthfully what the tool does. */
private val Scenes: Map<Tool, Pose> = Tool.entries.associateWith {
    when (it) {
        Tool.Join -> pose(Part.Scale to 0.8f, Part.FrontX to -0.26f, Part.FrontTurn to -2f, Part.Middle to 1f, Part.MiddleX to 0.26f, Part.MiddleTurn to 2f)
        Tool.Split -> pose(Part.Front to 0f, Part.Halves to 1f, Part.Torn to 1f)
        Tool.Organize -> pose(
            Part.Scale to 0.68f, Part.FrontX to -0.46f, Part.FrontTurn to -7f,
            Part.Middle to 1f, Part.MiddleY to -0.04f, Part.Back to 1f, Part.BackX to 0.46f, Part.BackTurn to 7f,
        )
        Tool.Rotate -> pose(Part.Turn to 90f, Part.Scale to 0.9f)
        Tool.Crop -> pose(Part.Trim to 1f, Part.Outline to 1f)
        Tool.Number -> pose(Part.Number to 1f)
        Tool.Orderly -> pose(*stack, Part.Number to 1f)
        Tool.Batch -> pose(*stack)
        // The site has no camera. The dashes are the crooked photo, and the marks are the frame of a camera.
        Tool.Scan -> pose(Part.FrontScale to 0.8f, Part.Outline to 1f, Part.OutlineTurn to -9f, Part.Marks to 1f)
        Tool.Images -> pose(Part.Photo to 1f)
        Tool.Compress -> pose(Part.FrontScale to 0.66f, Part.Outline to 1f)
        Tool.Convert -> pose(Part.Tag to 1f, Part.TagX to -0.24f)
        Tool.Text -> pose(Part.Bare to 1f)
        Tool.Ocr -> pose(*tag, Part.Gray to 1f, Part.FrontTurn to -2.5f)
        Tool.Sign -> pose(Part.Ink to 1f)
        Tool.Stamp -> pose(Part.Stamp to 1f)
        Tool.Forms -> pose(Part.Answer to 1f)
        Tool.Redact -> pose(Part.Blackout to 1f)
        Tool.Lock -> pose(Part.Cover to 1f)
        Tool.Unlock -> pose(Part.Cover to 1f, Part.CoverX to 0.15f, Part.CoverY to 0.04f, Part.CoverTurn to 6f, Part.Open to 1f, Part.FrontX to -0.2f)
        Tool.Clean -> pose(Part.Tag to 1f, Part.TagX to -0.06f, Part.TagY to 4.2f, Part.TagTurn to 24f)
        Tool.Flatten -> pose(Part.Tilt to 1f, Part.Scale to 0.8f)
        Tool.Metadata -> pose(*tag)
    }
}

private val Settle = CubicBezierEasing(0.3f, 1.25f, 0.5f, 1f)
private const val MILLIS = 900
private const val QUICK = MILLIS / 500f

/** Where the sheet is while it moves from one scene to the next. A new scene can start before the last one is done. */
private class Motion {
    private var from = Rest
    private var to = Rest
    private val time = Animatable(1f)
    var scene by mutableStateOf<Tool?>(null)
        private set

    val now: Pose
        get() {
            val at = time.value
            val settled = Settle.transform((at * QUICK).coerceAtMost(1f))
            return FloatArray(from.size) { index -> from[index] + (to[index] - from[index]) * if (Part.entries[index].slow) at else settled }
        }

    suspend fun play(tool: Tool) {
        val start = now
        from = start
        to = Scenes.getValue(tool)
        time.snapTo(0f)
        scene = tool
        // Ends at once when the person has turned animations off.
        time.animateTo(1f, tween(MILLIS, easing = LinearEasing))
    }
}

/**
 * The site's one illustration, a lost umbrella notice from templates/_sheet.html, that every tool acts on.
 * It is decoration, so screen readers never hear of it.
 */
@Composable
fun Sheet(tool: Tool, width: Dp, modifier: Modifier = Modifier) {
    val motion = remember { Motion() }
    LaunchedEffect(tool) { motion.play(tool) }
    val fonts = LocalFontFamilyResolver.current
    Canvas(
        modifier.size(width, width / RATIO)
            .graphicsLayer {
                val now = motion.now
                rotationZ = now[Part.Turn] - 32 * now[Part.Tilt]
                rotationX = 52 * now[Part.Tilt]
                scaleX = now[Part.Scale]
                scaleY = now[Part.Scale]
                cameraDistance = size.width * 2.93f / 72
            }
            .drawWithCache {
                val art = SheetArt(this, TextMeasurer(fonts, Density(1f), LayoutDirection.Ltr))
                onDrawBehind { with(art) { draw(motion.now, motion.scene ?: tool) } }
            },
    ) {}
}

private const val RATIO = 0.72f
private val Ink = Color(0xFF1B2333)
private val Quiet = Color(0xFF5A6479)
private val Blue = Color(0xFF2857B8)
private val Navy = Color(0xFF1B3F8D)
private val CoverBlue = Color(0xFF173A83)
private val Shadow = Color(0xFF0A1A45)

private fun path(data: String) = PathParser().parsePathString(data).toPath()
private val UmbrellaLight = path("M62 14C33 15 13 36 10 63C16 55 27 55 35 63C41 55 54 55 62 63C70 55 83 55 89 63C96 54 106 52 116 57C109 33 90 15 62 14Z")
private val UmbrellaDark = path("M62 14C45 24 36 42 35 63C41 55 54 55 62 63ZM62 14C80 24 88 42 89 63C96 54 106 52 116 57C109 33 90 15 62 14Z")
private val UmbrellaLine = path("M62 14V7M62 63v37c0 11 16 11 16 0v-3M116 57l5-6")
private val Signature = path("M6 30C14 6 22 2 22 14S14 38 22 30S34 8 38 10S34 32 40 28S48 16 52 18S50 30 58 26S66 18 70 20S68 30 78 25S96 20 114 22")
private val Padlock = path("M9 15h14v11H9zM16 19.5v2.5")
private val Shackle = path("M12 15v-4a4 4 0 0 1 8 0v4")

/** Every size is a share of the width, as on the site, so the words never overflow and ignore the phone's text size. */
private class SheetArt(scope: CacheDrawScope, private val measurer: TextMeasurer) {
    private val w = scope.size.width
    private val h = w / RATIO
    private val em = w / 20.5f
    private val hair = maxOf(1f, scope.density * 0.75f)
    private val dp = scope.density

    private fun words(text: String, size: Float, line: Float, weight: FontWeight = FontWeight.Normal, spacing: Float = 0f, family: FontFamily = InstrumentSans, wrap: Boolean = true) =
        measurer.measure(
            text,
            TextStyle(
                fontFamily = family, fontSize = (size * em).sp, lineHeight = (size * em * line).sp, fontWeight = weight, letterSpacing = spacing.em,
                lineHeightStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None),
            ),
            softWrap = wrap,
            constraints = if (wrap) Constraints(maxWidth = (0.8f * w).toInt()) else Constraints(),
        )

    private inner class Notice(size: Float, family: FontFamily) {
        val title = words("Found: one umbrella", 1.75f * size, 1.08f, FontWeight.SemiBold, -0.02f, family, wrap = false)
        val text = words("Left on the number 4 bus on Tuesday. Slightly bent, still keen.", size, 1.45f, family = family)
        val contact = words("Ask for $NAME on $PHONE, weekdays 9 to 5.", size, 1.45f, family = family)
        val fill = words("Collected by ", size, 1.45f, family = family)
        val secrets = listOf(NAME, PHONE).map { secret ->
            val start = contact.layoutInput.text.indexOf(secret)
            contact.getPathForRange(start, start + secret.length).getBounds()
        }
    }

    private val notice = Notice(1f, InstrumentSans)
    private val plain by lazy { Notice(0.88f, FontFamily.Monospace) }
    private val signed = words("Signed", 0.82f, 1.45f)
    private val answer = words("Tara", 1f, 1.2f, FontWeight.SemiBold)
    private val number = words("1", 1f, 1.45f, FontWeight.Medium)
    private val stamp = words("Copy", 3f, 1.2f, FontWeight.SemiBold)
    private val tags = mapOf(Tool.Convert to "notice.jpg", Tool.Ocr to "Search: umbrella").mapValues { label(it.value) }
    private val author = label("Author: Maya")

    private fun label(text: String) = words(text, 0.95f, 1.45f, FontWeight.Medium, wrap = false)

    fun DrawScope.draw(now: Pose, scene: Tool) {
        val behind = now[Part.Open] > 0.01f
        if (now[Part.Outline] > 0) outline(now)
        if (behind) cover(now)
        leaf(now, now[Part.Back], now[Part.BackX], now[Part.BackY], now[Part.BackTurn])
        leaf(now, now[Part.Middle], now[Part.MiddleX], now[Part.MiddleY], now[Part.MiddleTurn])
        if (now[Part.Halves] > 0) {
            val torn = now[Part.Torn]
            half(now, -0.05f * torn, -0.05f * torn, -2f * torn, top = true)
            half(now, 0.05f * torn, 0.05f * torn, 1.5f * torn, top = false)
        } else leaf(now, now[Part.Front], now[Part.FrontX], now[Part.FrontY], now[Part.FrontTurn], now[Part.FrontScale], front = true)
        if (now[Part.Trim] > 0) frame(now[Part.Trim])
        if (now[Part.Marks] > 0) marks(now[Part.Marks])
        if (now[Part.Stamp] > 0) stamp(now[Part.Stamp])
        if (now[Part.Tag] > 0) tag(now, tags[scene] ?: author)
        if (!behind && now[Part.Cover] > 0) cover(now)
    }

    private fun DrawScope.leaf(now: Pose, shown: Float, x: Float, y: Float, turn: Float, size: Float = 1f, front: Boolean = false) {
        if (shown <= 0.01f) return
        placed(x, y, turn, size) { notice(now, shown.coerceAtMost(1f), front) }
    }

    private fun DrawScope.half(now: Pose, x: Float, y: Float, turn: Float, top: Boolean) = placed(x, y, turn, 1f) {
        val reach = 0.1f * h
        clipRect(-reach, if (top) -reach else h / 2, w + reach, if (top) h / 2 else h + reach) { notice(now, 1f, true) }
    }

    private inline fun DrawScope.placed(x: Float, y: Float, turn: Float, size: Float, content: DrawScope.() -> Unit) = withTransform({
        translate(x * w, y * h)
        rotate(turn, Offset(w / 2, h / 2))
        scale(size, size, Offset(w / 2, h / 2))
    }) { content() }

    private fun DrawScope.notice(now: Pose, shown: Float, front: Boolean) {
        val trim = if (front) now[Part.Trim].coerceIn(0f, 1f) else 0f
        val bare = if (front) now[Part.Bare].coerceIn(0f, 1f) else 0f
        val gray = if (front) now[Part.Gray].coerceIn(0f, 1f) else 0f
        val photo = if (front) now[Part.Photo].coerceIn(0f, 1f) else 0f
        val paper = Rect(0.08f * w * trim, 0.09f * h * trim, w - 0.08f * w * trim, h - 0.26f * h * trim)
        shadow(paper, shown * (1 - bare))
        drawRect(lerp(Color.White, Color(0xFFE9E9E6), gray), paper.topLeft, paper.size, alpha = shown * (1 - bare))

        val reach = if (trim > 0) 0f else w
        clipRect(paper.left - reach, paper.top - reach, paper.right + reach, paper.bottom + reach) {
            val set = if (bare > 0.5f) plain else notice
            val ink = lerp(Ink, Color.White, bare)
            val words = shown * (1 - photo)
            val left = 0.1f * w
            var y = 0.095f * w
            drawText(set.title, ink, Offset(left, y), words)
            y += set.title.size.height + 0.9f * em
            umbrella(Offset(left - 0.024f * w, y), 0.448f * w, shown * (1 - bare), gray, photo)
            y += 0.448f * w + 0.85f * em
            drawText(set.text, ink, Offset(left, y), words)
            y += set.text.size.height + 0.85f * em
            drawText(set.contact, ink, Offset(left, y), words)
            val covered = now[Part.Blackout].coerceIn(0f, 1f)
            if (covered > 0) for (secret in set.secrets) {
                val size = Size((secret.width + 0.24f * em) * covered, secret.height * 0.94f)
                drawRect(Color(0xFF12182A), Offset(left + secret.left - 0.12f * em, y + secret.top + secret.height * 0.03f), size, alpha = shown)
            }
            y += set.contact.size.height + 0.85f * em
            val filled = now[Part.Answer].coerceIn(0f, 1f)
            if (filled > 0) {
                drawText(set.fill, ink, Offset(left, y), words)
                val start = left + set.fill.size.width
                clipRect(start, y - em, start + 8 * em * filled, y + 3 * em) {
                    drawText(answer, Blue, Offset(start, y + 0.1f * em), words)
                    drawLine(Color(0xFF7C879E), Offset(start, y + 1.4f * em), Offset(start + 8 * em, y + 1.4f * em), hair, alpha = words)
                }
            }
            signature(now[Part.Ink].coerceIn(0f, 1f), words * (1 - bare) * (1 - filled))
            val numbered = now[Part.Number].coerceIn(0f, 1f)
            if (numbered > 0) drawText(number, ink, Offset(0.9f * w - number.size.width, h - 0.065f * h - number.size.height), words * numbered)
        }
    }

    private fun DrawScope.umbrella(at: Offset, width: Float, shown: Float, gray: Float, photo: Float) {
        if (shown <= 0) return
        val grow = 1 + 0.75f * photo
        translate(at.x + 0.01f * width * photo, at.y + 0.06f * width * photo) {
            withTransform({
                scale(grow, grow, Offset(0.2f * width, 0.4f * width))
                scale(width / 124, width / 124, Offset.Zero)
                rotate(-11f, Offset(62f, 62f))
            }) {
                drawPath(UmbrellaLight, lerp(Blue, Color(0xFF5A5A5A), gray), shown)
                drawPath(UmbrellaDark, lerp(Navy, Color(0xFF424242), gray), shown)
                drawPath(UmbrellaLine, Ink, shown, Stroke(3f, cap = StrokeCap.Round))
            }
        }
    }

    private fun DrawScope.signature(inked: Float, shown: Float) {
        if (shown <= 0) return
        val top = h - 0.07f * h - signed.size.height
        drawLine(Color(0xFFAEB7C9), Offset(0.1f * w, top - 0.25f * em), Offset(0.66f * w, top - 0.25f * em), hair, alpha = shown)
        drawText(signed, Quiet, Offset(0.1f * w, top), shown)
        if (inked <= 0) return
        val measure = PathMeasure().apply { setPath(Signature, false) }
        val line = Path().also { measure.getSegment(0f, measure.length * inked, it) }
        val scale = 0.56f * w / 120
        translate(0.1f * w, top + 0.3f * em - 40 * scale) {
            scale(scale, Offset.Zero) { drawPath(line, Blue, shown, Stroke(2.6f, cap = StrokeCap.Round)) }
        }
    }

    /** Soft edges without a blur, which Android 8 cannot draw. */
    private fun DrawScope.shadow(paper: Rect, shown: Float) {
        if (shown <= 0.01f) return
        repeat(SHADES) {
            val inset = em * (1.5f - 2f * it / SHADES)
            drawRoundRect(
                Shadow, Offset(paper.left + inset, paper.top + inset + 0.9f * em), Size(paper.width - 2 * inset, paper.height - 2 * inset),
                CornerRadius(maxOf(0f, 1.6f * em - inset)), alpha = 0.34f / SHADES * shown,
            )
        }
        drawRect(Shadow, Offset(paper.left - hair / 2, paper.top + hair / 2), Size(paper.width + hair, paper.height + hair / 2), alpha = 0.12f * shown)
    }

    private fun DrawScope.outline(now: Pose) = placed(0f, 0f, now[Part.OutlineTurn], 1f) {
        drawRect(
            Color.White, Offset.Zero, Size(w, h), 0.62f * now[Part.Outline].coerceIn(0f, 1f),
            Stroke(1.5f * dp, pathEffect = PathEffect.dashPathEffect(floatArrayOf(4 * dp, 3 * dp))),
        )
    }

    private fun DrawScope.frame(shown: Float) {
        val gap = 4 * dp
        drawRect(Color.White, Offset(0.08f * w - gap, 0.09f * h - gap), Size(0.84f * w + 2 * gap, 0.65f * h + 2 * gap), shown.coerceIn(0f, 1f), Stroke(1.5f * dp))
    }

    private fun DrawScope.marks(shown: Float) {
        val arm = 0.16f * w
        val out = 0.03f * w
        for (right in listOf(false, true)) for (bottom in listOf(false, true)) {
            val x = if (right) w + out else -out
            val y = if (bottom) h + out else -out
            val mark = Path().apply {
                moveTo(if (right) x - arm else x + arm, y)
                lineTo(x, y)
                lineTo(x, if (bottom) y - arm else y + arm)
            }
            drawPath(mark, Color.White, shown.coerceIn(0f, 1f), Stroke(2.2f * dp, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
    }

    private fun DrawScope.stamp(shown: Float) {
        val size = 3 * em
        val box = Size(stamp.size.width + 0.78f * size, stamp.size.height + 0.22f * size)
        withTransform({
            translate(w / 2, 0.58f * h)
            rotate(-14f, Offset.Zero)
            val grow = 1.7f - 0.7f * shown
            scale(grow, grow, Offset.Zero)
            translate(-box.width / 2, -box.height / 2)
        }) {
            val border = 0.09f * size
            drawRoundRect(Blue, Offset(border / 2, border / 2), Size(box.width - border, box.height - border), CornerRadius(0.12f * size), Stroke(border), shown.coerceIn(0f, 1f))
            drawText(stamp, Blue, Offset(0.39f * size, 0.11f * size), shown.coerceIn(0f, 1f))
        }
    }

    private fun DrawScope.tag(now: Pose, words: TextLayoutResult) {
        val pad = 0.95f * em
        val size = Size(words.size.width + 1.6f * pad, words.size.height + 0.7f * pad)
        val shown = now[Part.Tag].coerceIn(0f, 1f)
        withTransform({
            translate(1.13f * w - size.width + now[Part.TagX] * size.width, 0.21f * h + now[Part.TagY] * size.height)
            rotate(now[Part.TagTurn], Offset(size.width / 2, size.height / 2))
        }) {
            drawRect(Sun, Offset.Zero, size, shown)
            drawText(words, Color(0xFF141C2E), Offset(0.8f * pad, 0.35f * pad), shown)
        }
    }

    private fun DrawScope.cover(now: Pose) = placed(now[Part.CoverX], now[Part.CoverY], now[Part.CoverTurn], 1f) {
        val shown = now[Part.Cover].coerceIn(0f, 1f)
        val open = now[Part.Open]
        shadow(Rect(0f, 0f, w, h), shown)
        drawRect(CoverBlue, Offset.Zero, Size(w, h), shown)
        val width = (0.46f - 0.12f * open) * w
        translate((w - width) / 2 + 0.88f * width * open, (h - width) / 2) {
            scale(width / 32, Offset.Zero) {
                val line = Stroke(1.2f, cap = StrokeCap.Round, join = StrokeJoin.Round)
                drawPath(Padlock, Color.White, shown, line)
                withTransform({ rotate(28 * open, Offset(20f, 11f)) }) { drawPath(Shackle, Color.White, shown, line) }
            }
        }
    }

    private companion object {
        const val NAME = "Maya\u00A0Rai"
        const val PHONE = "555\u00A00142"
        const val SHADES = 10
    }
}
