package io.github.bugwishperer18.docos.ui

import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridState
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.bugwishperer18.docos.BatchJob
import io.github.bugwishperer18.docos.Doc
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.Input
import io.github.bugwishperer18.docos.MainActivity
import io.github.bugwishperer18.docos.PageCell
import io.github.bugwishperer18.docos.Tool
import io.github.bugwishperer18.docos.engine.Ranges
import io.github.bugwishperer18.docos.engine.UserError
import io.github.bugwishperer18.docos.engine.readableSize
import java.io.File

/** The page of one tool: files, settings, one button, and then the result. */
@Composable
fun ToolScreen(model: DocosModel, tool: Tool) {
    var leaving by remember { mutableStateOf(false) }
    var editing by remember(tool) { mutableStateOf<Int?>(null) }
    val leave = { if (model.hasUnsavedWork) leaving = true else model.closeTool() }
    BackHandler { if (editing != null) editing = null else leave() }

    val view = LocalView.current
    DisposableEffect(model.working != null) {
        view.keepScreenOn = model.working != null
        onDispose { view.keepScreenOn = false }
    }

    val shot = model.shots.firstOrNull { it.id == editing }
    if (shot != null) {
        PictureEditor(model, shot) { editing = null }
        return
    }

    val grid = rememberLazyGridState()
    Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding()) {
        Row(Modifier.fillMaxWidth().padding(end = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            IconAction(Glyph.Back, "Back to all tools", onClick = leave)
            Text(tool.heading, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        when {
            model.working != null -> WorkingView(model)
            model.outcome != null -> ResultView(model)
            else -> SetupView(model, tool, grid, onEdit = { editing = it })
        }
    }
    model.locked?.let { PasswordDialog(model, it) }
    if (model.arriving != null) AlertDialog(
        onDismissRequest = {},
        title = { Text("Open the new file?") },
        text = { Text("Another app sent a file to DocOS. What you did here is not saved, and opening the file removes it.") },
        confirmButton = { TextButton({ model.answerArrival(true) }) { Text("Open it") } },
        dismissButton = { TextButton({ model.answerArrival(false) }) { Text("Stay here") } },
    )
    if (leaving) AlertDialog(
        onDismissRequest = { leaving = false },
        title = { Text(if (model.outcome != null) "Leave without saving?" else "Leave this tool?") },
        text = { Text(if (model.outcome != null) "The finished file has not been saved. It is deleted when you leave." else "What you did here is not kept.") },
        confirmButton = {
            TextButton({
                leaving = false
                model.closeTool()
            }) { Text("Leave") }
        },
        dismissButton = { TextButton({ leaving = false }) { Text("Stay") } },
    )
}

@Composable
private fun PasswordDialog(model: DocosModel, file: DocosModel.LockedFile) {
    var password by remember(file) { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = {},
        title = { Text("Password needed") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("${file.name}: ${file.message}")
                Field("Password", password, secret = true) { password = it }
            }
        },
        confirmButton = { TextButton({ model.unlock(password) }, enabled = password.isNotEmpty()) { Text("Open") } },
        dismissButton = { TextButton({ model.skipLocked() }) { Text("Skip this file") } },
    )
}

// Choosing files and settings

@Composable
private fun SetupView(model: DocosModel, tool: Tool, grid: LazyGridState, onEdit: (Int) -> Unit) {
    val context = LocalContext.current
    var picked by remember(tool) { mutableStateOf<Int?>(null) }
    // Android may stop DocOS while the camera app is open, so this has to come back by itself.
    var photo by rememberSaveable { mutableStateOf<String?>(null) }
    val chooseOne = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) model.add(listOf(uri)) }
    val chooseMany = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { model.add(it) }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { taken ->
        photo?.let { model.addPhoto(File(it), taken) }
        photo = null
    }
    val hasCamera = remember { context.packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY) }
    val choose = {
        when (tool.input) {
            Input.Pdf -> chooseOne.launch(PDF_TYPES)
            Input.Pdfs -> chooseMany.launch(PDF_TYPES)
            Input.Pictures -> chooseMany.launch(arrayOf("image/*"))
        }
    }
    val takePhoto = {
        val (file, uri) = model.newPhoto()
        photo = file.path
        try {
            camera.launch(uri)
        } catch (_: android.content.ActivityNotFoundException) {
            photo = null
            model.addPhoto(file, false)
            model.problem = "This phone has no camera app. Choose photos instead."
        }
    }

    val movable = tool == Tool.Organize || tool.input == Input.Pictures
    fun move(from: Int, to: Int) {
        if (tool == Tool.Organize) model.cells.apply { if (to in indices) add(to, removeAt(from)) }
        else model.shots.apply { if (to in indices) add(to, removeAt(from)) }
    }
    val ids = if (tool == Tool.Organize) model.cells.map { it.id } else model.shots.map { it.id }

    Column(Modifier.fillMaxSize()) {
        LazyVerticalGrid(
            columns = GridCells.Adaptive(104.dp),
            modifier = Modifier.weight(1f).fillMaxWidth()
                .then(if (movable) Modifier.reorder(grid, ids.size, { ids.indexOf(it) }, { picked = it }, ::move) else Modifier),
            state = grid,
            contentPadding = PaddingValues(16.dp, 4.dp, 16.dp, 24.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            wide("lead") { Text(tool.lead, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            wide("files") { FilePanel(model, tool, hasCamera, choose, takePhoto) }
            if (tool.input == Input.Pdfs) items(model.docs, key = { "doc-${it.id}" }, span = { GridItemSpan(maxLineSpan) }) { DocRow(model, tool, it) }

            if (tool.input == Input.Pictures) itemsIndexed(model.shots, key = { _, shot -> "cell-${shot.id}" }) { index, shot ->
                Tile("${index + 1}", "Picture ${index + 1}", shot.thumbnail, picked == shot.id, Modifier.animateItem()) { picked = if (picked == shot.id) null else shot.id }
            }
            val doc = model.docs.firstOrNull()
            if (doc != null && tool == Tool.Organize) itemsIndexed(model.cells, key = { _, cell -> "cell-${cell.id}" }) { index, cell ->
                Tile("${cell.index + 1}", "Page ${cell.index + 1}, in place ${index + 1}", pageImage(model, doc, cell.index, 300), picked == cell.id, Modifier.animateItem(), cell.degrees) {
                    picked = if (picked == cell.id) null else cell.id
                }
            }
            if (doc != null && (tool == Tool.Split || tool == Tool.Rotate)) {
                wide("ranges") { PageRanges(model, tool) }
                items(doc.pages, key = { "page-$it" }) { index ->
                    val chosen = chosenPages(model, tool, doc.pages)
                    Tile("${index + 1}", "Page ${index + 1}", pageImage(model, doc, index, 300), index in chosen, degrees = if (tool == Tool.Rotate && index in chosen) model.settings.degrees else 0) {
                        if (tool == Tool.Split) {
                            model.settings.ranges = Ranges.toggle(model.settings.ranges, doc.pages, index)
                            return@Tile
                        }
                        val next = if (chosen.size == doc.pages && doc.pages > 1) setOf(index) else if (index in chosen) chosen - index else chosen + index
                        model.settings.pages = if (next.isEmpty() || next.size == doc.pages) "all" else Ranges.describe(next)
                    }
                }
            }
            if (model.docs.isNotEmpty() || model.shots.isNotEmpty()) wide("settings") { ToolSettings(model, tool) }
        }
        model.problem?.let { ErrorNotice(it, Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
        val at = ids.indexOf(picked)
        if (at >= 0) PickedBar {
            IconAction(Glyph.Back, "Move earlier", enabled = at > 0) { move(at, at - 1) }
            IconAction(Glyph.Right, "Move later", enabled = at < ids.lastIndex) { move(at, at + 1) }
            if (tool == Tool.Organize) {
                val cell = model.cells[at]
                IconAction(Glyph.Turn, "Turn") { model.cells[at] = cell.copy(degrees = (cell.degrees + 90) % 360) }
                IconAction(Glyph.Plus, "Copy this page") { model.repeatCell(at) }
                IconAction(Glyph.Remove, "Remove this page", enabled = ids.size > 1) { model.cells.removeAt(at) }
            } else {
                val shot = model.shots[at]
                IconAction(Glyph.Edit, "Edit this picture") { onEdit(shot.id) }
                IconAction(Glyph.Turn, "Turn") { model.changeShot(shot.id, shot.picture.copy(turns = (shot.picture.turns + 1) % 4, corners = shot.picture.corners.turned())) }
                IconAction(Glyph.Remove, "Remove this picture") { model.shots.removeAt(at) }
            }
            IconAction(Glyph.Close, "Done with this one") { picked = null }
        }
        if (model.docs.isNotEmpty() || model.shots.isNotEmpty()) Column {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            MainButton(tool.action, Modifier.padding(16.dp, 12.dp), enabled = model.loading == 0) { model.run() }
        }
    }
}

private val PDF_TYPES = arrayOf("application/pdf", "application/octet-stream")

private fun androidx.compose.foundation.lazy.grid.LazyGridScope.wide(key: String, content: @Composable () -> Unit) =
    item(key, span = { GridItemSpan(maxLineSpan) }) { content() }

private fun chosenPages(model: DocosModel, tool: Tool, total: Int): Set<Int> = try {
    val text = if (tool == Tool.Split) model.settings.ranges else model.settings.pages
    (if (tool == Tool.Split) Ranges.optional(text, total) else Ranges.sequence(text, total)).toSet()
} catch (_: UserError) {
    emptySet()
}

/** Hold a tile, then drag it over the others. */
@Composable
private fun Modifier.reorder(grid: LazyGridState, count: Int, indexOf: (Int) -> Int, onPick: (Int) -> Unit, onMove: (Int, Int) -> Unit): Modifier {
    var held by remember { mutableStateOf<Int?>(null) }
    var finger by remember { mutableStateOf(Offset.Zero) }
    fun under(at: Offset): Int? = grid.layoutInfo.visibleItemsInfo.firstOrNull { item ->
        (item.key as? String)?.startsWith("cell-") == true &&
            at.x.toInt() in item.offset.x..item.offset.x + item.size.width && at.y.toInt() - grid.layoutInfo.beforeContentPadding in item.offset.y..item.offset.y + item.size.height
    }?.let { (it.key as String).removePrefix("cell-").toInt() }
    val find by androidx.compose.runtime.rememberUpdatedState(indexOf)
    val move by androidx.compose.runtime.rememberUpdatedState(onMove)
    fun follow() {
        val from = held?.let { find(it) } ?: return
        val to = under(finger)?.let { find(it) } ?: return
        if (from >= 0 && to >= 0 && from != to) move(from, to)
    }
    if (held != null) LaunchedEffect(Unit) {
        // Near the top or bottom edge, the list scrolls along.
        while (true) {
            withFrameNanos { }
            val height = grid.layoutInfo.viewportSize.height
            val edge = height / 8f
            val by = when {
                finger.y < edge -> (finger.y - edge) / 6
                finger.y > height - edge -> (finger.y - height + edge) / 6
                else -> 0f
            }
            if (by != 0f) {
                grid.scrollBy(by)
                follow()
            }
        }
    }
    return pointerInput(count > 0) {
        detectDragGesturesAfterLongPress(
            onDragStart = { at ->
                finger = at
                held = under(at)
                held?.let(onPick)
            },
            onDragEnd = { held = null },
            onDragCancel = { held = null },
        ) { change, by ->
            change.consume()
            finger += by
            follow()
        }
    }
}

@Composable
private fun FilePanel(model: DocosModel, tool: Tool, hasCamera: Boolean, choose: () -> Unit, takePhoto: () -> Unit) {
    val doc = model.docs.firstOrNull()
    val empty = doc == null && model.shots.isEmpty()
    val scan = tool == Tool.Scan && hasCamera
    Column(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(PanelBlue).padding(16.dp),
        Arrangement.spacedBy(12.dp),
    ) {
        if (tool.input == Input.Pdf && doc != null) {
            Column {
                Text(doc.name, color = Color.White, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text("${count(doc.pages, "page")}, ${readableSize(doc.bytes)}", color = Color.White.copy(alpha = 0.85f), style = MaterialTheme.typography.bodySmall)
            }
        }
        val white = ButtonDefaults.buttonColors(Color.White, PanelBlueDark, Color.White.copy(alpha = 0.6f), PanelBlueDark)
        val ready = model.loading == 0
        if (scan) PanelButton(if (empty) "Take a photo" else "Take another photo", Glyph.Camera, white, ready, takePhoto)
        PanelButton(
            when (tool.input) {
                Input.Pdf -> if (empty) "Choose a PDF" else "Choose another PDF"
                Input.Pdfs -> if (empty) "Choose PDFs" else "Add more PDFs"
                Input.Pictures -> if (scan) "Choose photos instead" else if (empty) "Choose pictures" else "Add more pictures"
            },
            Glyph.Plus,
            if (scan) ButtonDefaults.buttonColors(PanelBlueDark, Color.White, PanelBlueDark, Color.White.copy(alpha = 0.6f)) else white,
            ready,
            choose,
        )
        if (!ready) Row(Modifier.semantics { liveRegion = LiveRegionMode.Polite }) { Text("Opening…", color = Color.White, style = MaterialTheme.typography.bodySmall) }
        else if (empty) Text("Your files stay on this phone.", color = Color.White.copy(alpha = 0.85f), style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun PanelButton(text: String, glyph: Glyph, colors: androidx.compose.material3.ButtonColors, enabled: Boolean, onClick: () -> Unit) {
    Button(onClick, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled, MaterialTheme.shapes.small, colors) {
        val tint = if (enabled) colors.contentColor else colors.disabledContentColor
        GlyphIcon(glyph, size = 24.dp, color = tint, accent = tint)
        Text(text, Modifier.padding(start = 8.dp))
    }
}

@Composable
private fun DocRow(model: DocosModel, tool: Tool, doc: Doc) {
    val at = model.docs.indexOf(doc)
    fun move(to: Int) = model.docs.apply { add(to, removeAt(at)) }
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("${at + 1}. ${doc.name}", maxLines = 2, overflow = TextOverflow.Ellipsis)
                FinePrint("${count(doc.pages, "page")}, ${readableSize(doc.bytes)}")
            }
            if (tool != Tool.Batch) {
                IconAction(Glyph.Up, "Move ${doc.name} up", enabled = at > 0) { move(at - 1) }
                IconAction(Glyph.Down, "Move ${doc.name} down", enabled = at < model.docs.lastIndex) { move(at + 1) }
            }
            IconAction(Glyph.Remove, "Remove ${doc.name}") { model.docs.removeAt(at) }
        }
        if (tool == Tool.Orderly) Field("Header on its pages", doc.header) { text -> model.docs[at] = doc.copy(header = text) }
        HorizontalDivider(Modifier.padding(top = 8.dp), color = MaterialTheme.colorScheme.outlineVariant)
    }
}

@Composable
private fun PageRanges(model: DocosModel, tool: Tool) {
    val settings = model.settings
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (tool == Tool.Split) {
            Field("Pages to pull out", settings.ranges, help = "Each range becomes its own PDF. Tap pages below, or type 1-3, 5.") { settings.ranges = it }
        } else {
            Chips(listOf(90, 180, 270), settings.degrees, { if (it == 90) "Right" else if (it == 180) "Upside down" else "Left" }) { settings.degrees = it }
            Field("Pages to turn", settings.pages, help = "Tap pages below, or type all or 1-3, 5.") { settings.pages = it }
        }
    }
}

@Composable
private fun Tile(number: String, name: String, image: android.graphics.Bitmap?, selected: Boolean, modifier: Modifier = Modifier, degrees: Int = 0, onClick: () -> Unit) {
    Column(
        modifier.clip(MaterialTheme.shapes.small)
            .background(if (selected) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
            .selectable(selected, role = Role.Checkbox, onClick = onClick)
            .semantics { contentDescription = name }
            .padding(6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(Modifier.fillMaxWidth().heightIn(min = 124.dp, max = 124.dp), Alignment.Center) {
            if (image != null) {
                Frame(Modifier.rotated(degrees)) { Image(image.asImageBitmap(), null, Modifier.heightIn(max = 120.dp)) }
            }
        }
        Row(Modifier.padding(top = 4.dp), Arrangement.spacedBy(4.dp), Alignment.CenterVertically) {
            Text(number, style = MaterialTheme.typography.bodySmall)
            if (selected) GlyphIcon(Glyph.Check, size = 16.dp)
        }
    }
}

@Composable
private fun PickedBar(actions: @Composable () -> Unit) {
    Row(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 4.dp), Arrangement.SpaceEvenly, Alignment.CenterVertically) { actions() }
}

@Composable
fun MainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Button(onClick, modifier.fillMaxWidth().heightIn(min = 52.dp), enabled, MaterialTheme.shapes.small, ButtonDefaults.buttonColors(PanelBlue, Color.White)) { Text(text) }
}

@Composable
private fun ErrorNotice(text: String, modifier: Modifier = Modifier) {
    Box(modifier.semantics { liveRegion = LiveRegionMode.Assertive }) {
        Notice(text, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer)
    }
}

// Working, and the result

@Composable
private fun WorkingView(model: DocosModel) {
    val working = model.working ?: return
    Column(Modifier.fillMaxSize().padding(24.dp), Arrangement.spacedBy(16.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
        Text("Working on it", style = MaterialTheme.typography.titleLarge)
        if (working.total > 1) {
            LinearProgressIndicator({ working.done.toFloat() / working.total }, Modifier.fillMaxWidth())
            Text("${working.done} of ${working.total} done", color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else LinearProgressIndicator(Modifier.fillMaxWidth())
        FinePrint("Keep DocOS open until this is done.")
        OutlinedButton({ model.stop() }, Modifier.heightIn(min = 48.dp), shape = MaterialTheme.shapes.small) { Text("Stop") }
    }
}

@Composable
private fun ResultView(model: DocosModel) {
    val done = model.outcome ?: return
    val context = LocalContext.current
    val type = model.outputType
    val save = rememberLauncherForActivityResult(remember(type) { ActivityResultContracts.CreateDocument(type) }) { uri -> if (uri != null) model.save(uri) }
    val single = done.outputs.singleOrNull()
    fun send(open: Boolean) = model.share(open) { intent ->
        val chooser = Intent.createChooser(intent, null).putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS, arrayOf(ComponentName(context, MainActivity::class.java)))
        context.startActivity(chooser)
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), Arrangement.spacedBy(16.dp)) {
        Column(Modifier.semantics { liveRegion = LiveRegionMode.Polite }) {
            Heading(if (model.saved) "Saved" else if (single != null) "Your file is ready" else "Your ${done.outputs.size} files are ready")
            Text(
                if (done.before > 0 && single != null) "${readableSize(done.bytes)}. It was ${readableSize(done.before)}." else readableSize(done.bytes),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        if (done.note.isNotEmpty()) Notice(done.note)
        model.problem?.let { ErrorNotice(it) }
        Field("File name", model.outputName, help = if (single != null) "Saved as .${model.outputExtension}" else "Saved together as one ZIP file") { model.outputName = it }
        MainButton(if (model.saved) "Save another copy" else "Save to this phone", enabled = model.loading == 0) { save.launch(model.finalName) }
        Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
            OutlinedButton({ send(false) }, Modifier.weight(1f).heightIn(min = 48.dp), shape = MaterialTheme.shapes.small) { Text("Share") }
            if (single != null) OutlinedButton({ send(true) }, Modifier.weight(1f).heightIn(min = 48.dp), shape = MaterialTheme.shapes.small) { Text("Open") }
        }
        TextButton({ model.changeSettings() }) { Text("Change settings and do it again") }
        // A locked result cannot be drawn, and needs no preview.
        val pdf = single?.file?.takeIf { single.name.endsWith(".pdf") }
        val preview by produceState<android.graphics.Bitmap?>(null, pdf) { value = pdf?.let { model.firstPage(it) } }
        preview?.let {
            Box(Modifier.fillMaxWidth(), Alignment.Center) {
                Frame(Modifier.heightIn(max = 480.dp)) { Image(it.asImageBitmap(), "The first page of the result") }
            }
        }
    }
}

fun count(number: Int, thing: String) = if (number == 1) "1 $thing" else "$number ${thing}s"
