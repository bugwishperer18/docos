package io.github.bugwishperer18.docos.ui

import android.graphics.Bitmap
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asComposePath
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import io.github.bugwishperer18.docos.Doc
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.engine.Box as RedactionBox
import io.github.bugwishperer18.docos.engine.Corners
import io.github.bugwishperer18.docos.engine.DrawnSignature
import io.github.bugwishperer18.docos.engine.Margins
import io.github.bugwishperer18.docos.engine.PageDrawing
import io.github.bugwishperer18.docos.engine.PlacedDrawing
import io.github.bugwishperer18.docos.engine.Spot

@Composable
fun pageImage(model: DocosModel, doc: Doc, index: Int, width: Int): Bitmap? =
    produceState<Bitmap?>(null, doc.id, index, width) { value = model.pageImage(doc, index, width) }.value

/** One page in its own shape, small enough to leave room to scroll past it. */
@Composable
fun PageStage(model: DocosModel, doc: Doc, index: Int, modifier: Modifier = Modifier, content: @Composable BoxScope.(Size) -> Unit) {
    val points by produceState<Pair<Float, Float>?>(null, doc.id, index) { value = model.pageSize(doc, index) }
    val size = points ?: (595f to 842f)
    val tallest = with(LocalDensity.current) { LocalWindowInfo.current.containerSize.height.toDp() } * 0.58f
    BoxWithConstraints(Modifier.fillMaxWidth(), Alignment.Center) {
        val ratio = size.first / size.second
        val width = minOf(maxWidth - 24.dp, tallest * ratio).coerceAtLeast(48.dp)
        val pixels = with(LocalDensity.current) { (width * 2).roundToPx() }.coerceAtMost(2000)
        Box(modifier.size(width, width / ratio).border(1.dp, MaterialTheme.colorScheme.outlineVariant).background(Color.White).clipToBounds()) {
            val zoom = remember(doc.id, index) { Zoom() }
            pageImage(model, doc, index, pixels)?.let {
                Image(it.asImageBitmap(), "Page ${index + 1}", Modifier.fillMaxSize().zoomed(zoom), contentScale = ContentScale.FillBounds)
            }
            ZoomHolder(zoom) { content(Size(size.first, size.second)) }
        }
    }
}

/** How far a page is magnified. Two fingers change it, and one finger edits. */
class Zoom {
    var scale by mutableFloatStateOf(1f)
    var offset by mutableStateOf(Offset.Zero)

    fun change(size: Size, center: Offset, pan: Offset, by: Float) {
        val next = (scale * by).coerceIn(1f, 6f)
        val moved = (offset - center) * (next / scale) + center + pan
        scale = next
        offset = Offset(moved.x.coerceIn(size.width * (1 - next), 0f), moved.y.coerceIn(size.height * (1 - next), 0f))
    }

    /** A point on the glass as shares of the page. */
    fun share(point: Offset, size: Size) = Offset(
        ((point.x - offset.x) / scale / size.width).coerceIn(0f, 1f),
        ((point.y - offset.y) / scale / size.height).coerceIn(0f, 1f),
    )
}

fun Modifier.zoomed(zoom: Zoom) = graphicsLayer {
    transformOrigin = androidx.compose.ui.graphics.TransformOrigin(0f, 0f)
    scaleX = zoom.scale
    scaleY = zoom.scale
    translationX = zoom.offset.x
    translationY = zoom.offset.y
}

private val LocalZoom = androidx.compose.runtime.compositionLocalOf { Zoom() }

@Composable
private fun ZoomHolder(zoom: Zoom, content: @Composable () -> Unit) = androidx.compose.runtime.CompositionLocalProvider(LocalZoom provides zoom, content = content)

@Composable
fun PageSwitcher(shown: Int, total: Int, onChange: (Int) -> Unit) {
    if (total < 2) return
    Row(Modifier.fillMaxWidth(), Arrangement.Center, Alignment.CenterVertically) {
        IconAction(Glyph.Back, "Previous page", enabled = shown > 0) { onChange(shown - 1) }
        Text("Page ${shown + 1} of $total", style = MaterialTheme.typography.bodyMedium)
        IconAction(Glyph.Right, "Next page", enabled = shown < total - 1) { onChange(shown + 1) }
    }
}

/** Shows what will be drawn, with the same code that draws it into the file. */
@Composable
fun DrawingLayer(drawing: PageDrawing?, points: Size) {
    if (drawing == null) return
    Canvas(Modifier.fillMaxSize()) {
        drawIntoCanvas {
            val canvas = it.nativeCanvas
            canvas.save()
            canvas.scale(size.width / points.width, size.height / points.height)
            drawing.draw(canvas, points.width, points.height)
            canvas.restore()
        }
    }
}

/** Drag a stamp or signature to its place, or tap where it should go. */
@Composable
fun PlacementLayer(drawing: PlacedDrawing?, points: Size, onMove: (Float, Float) -> Unit) {
    val current by rememberUpdatedState(drawing)
    val move by rememberUpdatedState(onMove)
    DrawingLayer(drawing, points)
    val outline = MaterialTheme.colorScheme.primary
    Canvas(
        Modifier.fillMaxSize()
            .semantics { contentDescription = "Drag to place it, or tap the page" }
            .pointerInput(points) {
                fun moveTo(left: Float, top: Float, box: android.graphics.RectF) = move(
                    (left / points.width).coerceIn(0f, maxOf(0f, 1 - box.width() / points.width)),
                    (top / points.height).coerceIn(0f, maxOf(0f, 1 - box.height() / points.height)),
                )
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val box = current?.box(points.width, points.height) ?: return@awaitEachGesture
                    val perPoint = size.width / points.width
                    val start = down.position / perPoint
                    down.consume()
                    // A touch away from the drawing brings it there.
                    val inside = start.x in box.left - 12..box.right + 12 && start.y in box.top - 12..box.bottom + 12
                    val origin = if (inside) Offset(box.left, box.top) else Offset(start.x - box.width() / 2, start.y - box.height() / 2)
                    if (!inside) moveTo(origin.x, origin.y, box)
                    while (true) {
                        val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                        if (!change.pressed) break
                        if (change.positionChanged()) {
                            val at = change.position / perPoint
                            moveTo(origin.x + at.x - start.x, origin.y + at.y - start.y, box)
                            change.consume()
                        }
                    }
                }
            },
    ) {
        val box = drawing?.box(points.width, points.height) ?: return@Canvas
        val scale = size.width / points.width
        drawRect(outline, Offset(box.left, box.top) * scale, Size(box.width(), box.height()) * scale, style = Stroke(1.dp.toPx()))
    }
}

/** Draw boxes with one finger. Two fingers zoom, for small print. Tap a box to choose it. */
@Composable
fun RedactionLayer(page: Int, boxes: MutableList<RedactionBox>, chosen: RedactionBox?, onChoose: (RedactionBox?) -> Unit) {
    val zoom = LocalZoom.current
    val choose by rememberUpdatedState(onChoose)
    var draft by remember(page) { mutableStateOf<Rect?>(null) }
    Canvas(
        Modifier.fillMaxSize()
            .semantics { contentDescription = "Drag over what you want to remove" }
            .pointerInput(page, zoom) {
                awaitEachGesture {
                    val area = Size(size.width.toFloat(), size.height.toFloat())
                    val down = awaitFirstDown()
                    down.consume()
                    val start = zoom.share(down.position, area)
                    var end = start
                    var twoFingers = false
                    while (true) {
                        val event = awaitPointerEvent()
                        val pressed = event.changes.filter { it.pressed }
                        if (pressed.size > 1) {
                            twoFingers = true
                            draft = null
                            zoom.change(area, event.calculateCentroid(), event.calculatePan(), event.calculateZoom())
                        } else if (!twoFingers && pressed.size == 1) {
                            end = zoom.share(pressed[0].position, area)
                            draft = Rect(minOf(start.x, end.x), minOf(start.y, end.y), maxOf(start.x, end.x), maxOf(start.y, end.y))
                        }
                        event.changes.forEach { it.consume() }
                        if (pressed.isEmpty()) break
                    }
                    draft = null
                    if (twoFingers) return@awaitEachGesture
                    val wide = kotlin.math.abs(end.x - start.x) * area.width * zoom.scale
                    val high = kotlin.math.abs(end.y - start.y) * area.height * zoom.scale
                    if (wide > 8.dp.toPx() && high > 4.dp.toPx() || high > 8.dp.toPx() && wide > 4.dp.toPx()) {
                        val box = RedactionBox(page, minOf(start.x, end.x), minOf(start.y, end.y), maxOf(start.x, end.x), maxOf(start.y, end.y))
                        boxes += box
                        choose(null)
                    } else {
                        choose(boxes.lastOrNull { it.page == page && start.x in it.left..it.right && start.y in it.top..it.bottom })
                    }
                }
            }
            .zoomed(zoom),
    ) {
        for (box in boxes) if (box.page == page) {
            val at = Offset(box.left * size.width, box.top * size.height)
            val extent = Size((box.right - box.left) * size.width, (box.bottom - box.top) * size.height)
            drawRect(Color.Black, at, extent)
            if (box == chosen) drawRect(Sun, at, extent, style = Stroke(3.dp.toPx() / zoom.scale))
        }
        draft?.let { drawRect(Color.Black.copy(alpha = 0.6f), Offset(it.left * size.width, it.top * size.height), Size(it.width * size.width, it.height * size.height)) }
    }
}

/** Drag an edge or a corner of the frame. Margins are in points. */
@Composable
fun CropLayer(margins: Margins, points: Size, onChange: (Margins) -> Unit) {
    val current by rememberUpdatedState(margins)
    val change by rememberUpdatedState(onChange)
    Canvas(
        Modifier.fillMaxSize()
            .semantics { contentDescription = "Drag the edges of the frame to crop" }
            .pointerInput(points) {
                var moved = setOf<Char>()
                var from = Margins(0f, 0f, 0f, 0f)
                var total = Offset.Zero
                // Turning the phone changes the size while this runs.
                fun perPoint() = size.width / points.width
                detectDragGestures(onDragStart = { at ->
                    from = current
                    total = Offset.Zero
                    val reach = 32.dp.toPx() / perPoint()
                    val x = at.x / perPoint()
                    val y = at.y / perPoint()
                    val left = kotlin.math.abs(x - from.left)
                    val right = kotlin.math.abs(points.width - from.right - x)
                    val top = kotlin.math.abs(y - from.top)
                    val bottom = kotlin.math.abs(points.height - from.bottom - y)
                    moved = buildSet {
                        if (minOf(left, right) < reach) add(if (left <= right) 'l' else 'r')
                        if (minOf(top, bottom) < reach) add(if (top <= bottom) 't' else 'b')
                    }
                }) { event, by ->
                    event.consume()
                    total += by / perPoint()
                    fun side(key: Char, value: Float, delta: Float, opposite: Float, length: Float) =
                        if (key in moved) (value + delta).coerceIn(0f, maxOf(0f, length - opposite - 36)) else value
                    change(
                        Margins(
                            side('l', from.left, total.x, from.right, points.width),
                            side('t', from.top, total.y, from.bottom, points.height),
                            side('r', from.right, -total.x, from.left, points.width),
                            side('b', from.bottom, -total.y, from.top, points.height),
                        ),
                    )
                }
            },
    ) {
        val scale = size.width / points.width
        val kept = Rect(margins.left * scale, margins.top * scale, size.width - margins.right * scale, size.height - margins.bottom * scale)
        val shade = Color(0x992857B8)
        drawRect(shade, Offset.Zero, Size(size.width, maxOf(0f, kept.top)))
        drawRect(shade, Offset(0f, kept.bottom), Size(size.width, maxOf(0f, size.height - kept.bottom)))
        drawRect(shade, Offset(0f, kept.top), Size(maxOf(0f, kept.left), maxOf(0f, kept.height)))
        drawRect(shade, Offset(kept.right, kept.top), Size(maxOf(0f, size.width - kept.right), maxOf(0f, kept.height)))
        drawRect(PanelBlue, kept.topLeft, kept.size, style = Stroke(2.dp.toPx()))
        for (corner in listOf(kept.topLeft, kept.topRight, kept.bottomLeft, kept.bottomRight, kept.topCenter, kept.bottomCenter, kept.centerLeft, kept.centerRight)) {
            drawCircle(Color.White, 6.dp.toPx(), corner)
            drawCircle(PanelBlue, 6.dp.toPx(), corner, style = Stroke(2.dp.toPx()))
        }
    }
}

@Composable
fun SignaturePad(strokes: MutableList<List<Pair<Float, Float>>>) {
    val live = remember { mutableStateListOf<Pair<Float, Float>>() }
    Column {
        Canvas(
            Modifier.fillMaxWidth().aspectRatio(1 / DrawnSignature.PAD_RATIO)
                .background(Color.White, MaterialTheme.shapes.small)
                .border(1.dp, MaterialTheme.colorScheme.outline, MaterialTheme.shapes.small)
                .clipToBounds()
                .semantics { contentDescription = "Draw your signature here" }
                .pointerInput(Unit) {
                    awaitEachGesture {
                        val down = awaitFirstDown()
                        fun add(at: Offset) = live.add((at.x / size.width).coerceIn(0f, 1f) to (at.y / size.width).coerceIn(0f, DrawnSignature.PAD_RATIO))
                        live.clear()
                        add(down.position)
                        down.consume()
                        while (true) {
                            val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                            change.historical.forEach { add(it.position) }
                            add(change.position)
                            change.consume()
                            if (!change.pressed) break
                        }
                        strokes += live.toList()
                        live.clear()
                    }
                },
        ) {
            val ink = Stroke(size.width * DrawnSignature.STROKE_SHARE, cap = StrokeCap.Round, join = StrokeJoin.Round)
            val all = strokes.toList() + listOf(live.toList())
            drawPath(DrawnSignature.strokePath(all, size.width).asComposePath(), Color(0xFF141A21), style = ink)
        }
        TextButton({ strokes.clear() }, enabled = strokes.isNotEmpty()) { Text("Clear") }
    }
}

/** Move the four corners onto the edges of a paper. */
@Composable
fun CornerEditor(bitmap: Bitmap, corners: Corners, modifier: Modifier = Modifier, onChange: (Corners) -> Unit) {
    val current by rememberUpdatedState(corners)
    val change by rememberUpdatedState(onChange)
    val ratio = bitmap.width.toFloat() / bitmap.height
    BoxWithConstraints(modifier, Alignment.Center) {
        // Room around the picture, so a finger can reach a corner at its edge.
        val width = minOf(maxWidth - 48.dp, (maxHeight - 48.dp) * ratio)
        Box(Modifier.size(width, width / ratio)) {
            Image(bitmap.asImageBitmap(), "The whole photo", Modifier.fillMaxSize(), contentScale = ContentScale.FillBounds)
        }
        Canvas(
            Modifier.size(width + 48.dp, width / ratio + 48.dp)
                .semantics { contentDescription = "Drag the corners to the edges of the paper" }
                .pointerInput(bitmap) {
                    val edge = 24.dp.toPx()
                    var held = -1
                    fun area() = Size(size.width - 2 * edge, size.height - 2 * edge)
                    detectDragGestures(onDragStart = { at ->
                        val area = area()
                        val points = current.list
                        held = points.indices.minBy { index -> (Offset(points[index].x * area.width + edge, points[index].y * area.height + edge) - at).getDistance() }
                    }) { event, by ->
                        event.consume()
                        val area = area()
                        val points = current.list.toMutableList()
                        points[held] = Spot((points[held].x + by.x / area.width).coerceIn(0f, 1f), (points[held].y + by.y / area.height).coerceIn(0f, 1f))
                        val next = Corners(points[0], points[1], points[2], points[3])
                        if (next.isUsable()) change(next)
                    }
                },
        ) {
            val edge = 24.dp.toPx()
            val points = corners.list.map { Offset(it.x * (size.width - 2 * edge) + edge, it.y * (size.height - 2 * edge) + edge) }
            val outline = Path().apply {
                moveTo(points[0].x, points[0].y)
                points.drop(1).forEach { lineTo(it.x, it.y) }
                close()
            }
            drawPath(outline, Sun, style = Stroke(3.dp.toPx(), join = StrokeJoin.Round))
            for (point in points) {
                drawCircle(Color.White, 11.dp.toPx(), point)
                drawCircle(PanelBlue, 11.dp.toPx(), point, style = Stroke(3.dp.toPx()))
            }
        }
    }
}
