package io.github.bugwishperer18.docos

import android.app.Application
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.provider.OpenableColumns
import android.util.LruCache
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.FileProvider
import androidx.compose.ui.MotionDurationScale
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.bugwishperer18.docos.engine.*
import java.io.File
import java.io.IOException
import java.util.concurrent.CancellationException
import java.util.concurrent.Executors
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/** A note in the cache about a scan that waits for the camera app. */
const val OPEN_SCAN = "open-scan.json"

/** A PDF the person added. [file] has no password, even if the original had one. */
data class Doc(val id: Int, val name: String, val file: File, val bytes: Long, val pages: Int, val hadPassword: Boolean, val header: String)

data class Shot(val id: Int, val name: String, val picture: Picture, val thumbnail: Bitmap)

data class PageCell(val id: Int, val index: Int, val degrees: Int)

enum class BatchJob(val label: String, val suffix: String) {
    Compress("Compress", "compressed"),
    Stamp("Stamp", "stamped"),
    Pictures("Pages to JPG", "pages"),
    Organize("Organize", "organized"),
    Lock("Lock", "locked"),
    Ocr("OCR", "ocr"),
}

enum class SignMode(val label: String) { Draw("Draw"), Type("Type"), Picture("Picture") }

/** Everything the person can choose in a tool. A new tool starts with new settings. */
class Settings {
    var level by mutableStateOf(Compression.Balanced)
    var targetMb by mutableStateOf("")
    var ranges by mutableStateOf("1")
    var pages by mutableStateOf("all")
    var degrees by mutableIntStateOf(90)
    var margins by mutableStateOf(Margins(18f, 18f, 18f, 18f))
    var cropForGood by mutableStateOf(false)
    var details by mutableStateOf(Details())
    var number by mutableStateOf(NumberStyle())
    var contents by mutableStateOf(true)
    var headerSize by mutableFloatStateOf(9f)
    var embedded by mutableStateOf(false)
    var fine by mutableStateOf(false)
    var paper by mutableStateOf(PaperSize.A4)
    var searchable by mutableStateOf(false)
    var markPages by mutableStateOf(true)
    var ocr by mutableStateOf(OcrOptions())
    var signMode by mutableStateOf(SignMode.Draw)
    val strokes = mutableStateListOf<List<Pair<Float, Float>>>()
    var typed by mutableStateOf("")
    var stampWithPicture by mutableStateOf(false)
    var stampText by mutableStateOf("CONFIDENTIAL")
    var stampSize by mutableFloatStateOf(42f)
    var stampAngle by mutableFloatStateOf(0f)
    var overlay by mutableStateOf<Bitmap?>(null)
    var overlayWidth by mutableFloatStateOf(0.28f)
    var opacity by mutableFloatStateOf(0.9f)
    var position by mutableStateOf(Position(Place.BottomRight))
    var everyPage by mutableStateOf(false)
    val boxes = mutableStateListOf<Box>()
    var password by mutableStateOf("")
    var repeated by mutableStateOf("")
    var removeAnnotations by mutableStateOf(false)
    var batchJob by mutableStateOf(BatchJob.Compress)
}

class Working(val done: Int, val total: Int)

/** A finished job. */
class Outcome(val outputs: List<Output>, val note: String, val before: Long) {
    val bytes = outputs.sumOf { it.file.length() }
}

class DocosModel(private val app: Application) : AndroidViewModel(app) {
    // One thread, because PDFium and large pictures cannot share memory with a second job. Deeply nested PDFs need a deep stack.
    private val executor = Executors.newSingleThreadExecutor { Thread(null, it, "engine", 32L * 1024 * 1024) }
    private val engine = executor.asCoroutineDispatcher()
    val fonts by lazy { Fonts(app.assets) }
    private val recognizer by lazy { Recognizer(app.assets, File(app.filesDir, "tessdata")) }

    var tool by mutableStateOf<Tool?>(null)
        private set
    var settings by mutableStateOf(Settings())
        private set
    val docs = mutableStateListOf<Doc>()
    val shots = mutableStateListOf<Shot>()
    val cells = mutableStateListOf<PageCell>()
    val fields = mutableStateListOf<FormField>()
    val answers = mutableStateMapOf<String, String>()
    var shownPage by mutableIntStateOf(0)

    /** Files sent from another app, waiting for the person to pick a tool. */
    var incoming by mutableStateOf<List<Uri>>(emptyList())
    var incomingInput by mutableStateOf(Input.Pdf)
        private set

    /** The tool that the sheet acts out on the first screen. */
    var shown by mutableStateOf(Tool.Sign)
        private set
    private var introduced = false

    fun show(tool: Tool) {
        introduced = true
        shown = tool
    }

    /** Nothing points at a tool on a phone, so the sheet acts out a few once, when the app opens. */
    suspend fun introduce() {
        if (introduced || currentCoroutineContext()[MotionDurationScale]?.scaleFactor == 0f) return
        for (next in listOf(Tool.Stamp, Tool.Redact, Tool.Rotate, Tool.Sign)) {
            delay(1050)
            if (introduced) return
            shown = next
        }
        introduced = true
    }

    /** Files sent from another app while there is unsaved work here. The person decides which goes first. */
    var arriving by mutableStateOf<Arrival?>(null)
        private set
    var loading by mutableIntStateOf(0)
        private set
    var working by mutableStateOf<Working?>(null)
        private set
    var problem by mutableStateOf<String?>(null)
    var locked by mutableStateOf<LockedFile?>(null)
        private set
    var outcome by mutableStateOf<Outcome?>(null)
        private set
    var saved by mutableStateOf(false)
        private set
    var outputName by mutableStateOf("")

    class Arrival(val uris: List<Uri>, val input: Input)

    class LockedFile(val name: String, val file: File, val message: String, val rest: List<Uri>)

    private var workspace: Workspace? = null
    private var job: Job? = null
    private var nextId = 0
    private var storedDetails = Details()
    private var reader: Pair<File, PageReader>? = null
    private val pageImages = object : LruCache<String, Bitmap>(48 * 1024) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount / 1024
    }

    @Volatile
    private var stopped = false

    val hasUnsavedWork: Boolean
        get() = working != null || (outcome != null && !saved) ||
            (outcome == null && (shots.isNotEmpty() || settings.boxes.isNotEmpty() || settings.strokes.isNotEmpty() || answers.isNotEmpty() || isRearranged))

    /** Whether the order, headers or details differ from those in the files. */
    private val isRearranged: Boolean
        get() = when (tool) {
            Tool.Organize -> cells.map { it.index to it.degrees } != List(docs.firstOrNull()?.pages ?: 0) { it to 0 }
            Tool.Orderly -> docs.any { it.header != headerFor(it.name) }
            Tool.Metadata -> settings.details != storedDetails
            else -> false
        }

    // Moving between tools

    fun openTool(next: Tool) {
        closeTool()
        show(next)
        tool = next
        settings = Settings().apply {
            when (next) {
                Tool.Stamp -> {
                    position = Position(Place.Center)
                    opacity = 0.25f
                    everyPage = true
                }
                Tool.Batch -> {
                    position = Position(Place.Center)
                    opacity = 0.25f
                }
                else -> Unit
            }
        }
        workspace = Workspace(File(app.cacheDir, "work/${System.nanoTime()}"))
        val waiting = incoming
        incoming = emptyList()
        if (waiting.isNotEmpty() && accepts(next, waiting.size)) add(waiting)
    }

    /** Whether a tool can take all the files that wait for one. */
    fun accepts(tool: Tool, waiting: Int = incoming.size) = when (tool.input) {
        Input.Pictures -> incomingInput == Input.Pictures
        Input.Pdfs -> incomingInput == Input.Pdf
        Input.Pdf -> incomingInput == Input.Pdf && waiting == 1
    }

    fun closeTool() {
        stopped = true
        job?.cancel()
        job = null
        val old = workspace
        workspace = null
        tool = null
        docs.clear()
        shots.clear()
        cells.clear()
        fields.clear()
        answers.clear()
        shownPage = 0
        loading = 0
        working = null
        problem = null
        locked = null
        outcome = null
        saved = false
        CoroutineScope(engine).launch {
            forgetPages()
            old?.folder?.deleteRecursively()
            File(app.cacheDir, OPEN_SCAN).delete()
        }
        // The app that the person shared a file with may still be reading it.
        val shared = File(app.cacheDir, "share").listFiles().orEmpty()
        if (shared.isNotEmpty()) CoroutineScope(Dispatchers.IO).launch {
            delay(5 * 60_000L)
            shared.forEach { it.deleteRecursively() }
        }
    }

    /** Back to the settings, with the same files. */
    fun changeSettings() {
        outcome = null
        saved = false
    }

    fun receive(intent: Intent?) {
        val uris = when (intent?.action) {
            Intent.ACTION_VIEW -> listOfNotNull(intent.data)
            Intent.ACTION_SEND -> listOfNotNull(extra(intent))
            Intent.ACTION_SEND_MULTIPLE -> extras(intent)
            else -> return
        }.filter { it.scheme == "content" }
        if (uris.isEmpty()) return
        val arrival = Arrival(uris, if (intent.type?.startsWith("image/") == true) Input.Pictures else Input.Pdf)
        if (tool != null && hasUnsavedWork) arriving = arrival else take(arrival)
    }

    fun answerArrival(open: Boolean) {
        val arrival = arriving ?: return
        arriving = null
        if (open) take(arrival)
    }

    private fun take(arrival: Arrival) {
        closeTool()
        incomingInput = arrival.input
        incoming = arrival.uris
    }

    @Suppress("DEPRECATION")
    private fun extra(intent: Intent): Uri? = intent.getParcelableExtra(Intent.EXTRA_STREAM)

    @Suppress("DEPRECATION")
    private fun extras(intent: Intent): List<Uri> = intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM).orEmpty()

    // Adding files

    fun add(uris: List<Uri>) {
        val current = tool ?: return
        if (uris.isEmpty()) return
        problem = null
        changeSettings()
        val space = workspace ?: return
        val wanted = if (current.input == Input.Pdf) uris.take(1) else uris
        onEngine {
            val failures = mutableListOf<String>()
            for ((index, uri) in wanted.withIndex()) {
                val name = nameOf(uri)
                try {
                    val file = copy(space, uri, name)
                    if (current.input == Input.Pictures) addPicture(space, name, file)
                    else if (!addPdf(space, name, file, "", wanted.drop(index + 1))) break
                } catch (error: CancellationException) {
                    throw error
                } catch (error: Throwable) {
                    failures += if (wanted.size == 1) explain(error) else "Not added, $name: ${explain(error)}"
                }
            }
            if (failures.isNotEmpty()) onScreen { if (workspace === space) problem = failures.joinToString("\n") }
        }
    }

    /** Returns false when the file waits for its password. The [rest] is added after it. */
    private suspend fun addPdf(space: Workspace, name: String, file: File, password: String, rest: List<Uri>): Boolean {
        val open = try {
            space.accept(file, password)
        } catch (error: PasswordError) {
            onScreen { locked = LockedFile(name, file, error.message.orEmpty(), rest) }
            return false
        }
        val current = tool
        val pages = PageReader(open).use { it.pageCount }
        val form = if (current == Tool.Forms) space.readForm(open) else emptyList()
        val details = if (current == Tool.Metadata) space.readDetails(open) else null
        onScreen {
            if (workspace !== space) return@onScreen
            val doc = Doc(nextId++, name, open, file.length(), pages, open != file, headerFor(name))
            if (tool?.input == Input.Pdf) {
                docs.clear()
                settings.boxes.clear()
                shownPage = 0
                cells.clear()
                fields.clear()
                fields.addAll(form)
                answers.clear()
                details?.let {
                    settings.details = it
                    storedDetails = it
                }
            }
            docs += doc
            if (tool == Tool.Organize) resetCells()
            outputName = defaultName()
        }
        return true
    }

    fun unlock(password: String) {
        val waiting = locked ?: return
        val space = workspace ?: return
        locked = null
        onEngine {
            if (addPdf(space, waiting.name, waiting.file, password, waiting.rest) && waiting.rest.isNotEmpty()) onScreen { add(waiting.rest) }
        }
    }

    fun skipLocked() {
        val rest = locked?.rest.orEmpty()
        locked = null
        add(rest)
    }

    private suspend fun addPicture(space: Workspace, name: String, file: File) {
        val preview = loadPicture(file, PREVIEW_PIXELS)
        val scan = tool == Tool.Scan
        val corners = if (scan) findPaper(preview) else null
        val picture = Picture(file, corners = corners ?: Corners.Whole, look = if (scan) Look.Paper else Look.Original)
        val thumbnail = prepare(picture, PREVIEW_PIXELS)
        preview.recycle()
        onScreen {
            if (workspace !== space) return@onScreen
            shots += Shot(nextId++, name, picture, thumbnail)
            outputName = defaultName()
        }
    }

    fun changeShot(id: Int, picture: Picture) = onEngine {
        val thumbnail = prepare(picture, PREVIEW_PIXELS)
        onScreen {
            val index = shots.indexOfFirst { it.id == id }
            if (index >= 0) shots[index] = shots[index].copy(picture = picture, thumbnail = thumbnail)
        }
    }

    /** The whole photo, turned but not cut, for moving its corners. */
    suspend fun wholePicture(picture: Picture): Bitmap? = quietly { turn(loadPicture(picture.file, PREVIEW_PIXELS * 3), picture.turns) }

    suspend fun paperIn(bitmap: Bitmap): Corners? = quietly { findPaper(bitmap) }

    fun useOverlay(uri: Uri) = onEngine {
        val space = workspace ?: return@onEngine
        val file = copy(space, uri, "picture")
        // Loading makes a picture opaque, and a logo or signature should keep its clear background.
        val bitmap = decodeWithTransparency(file) ?: loadPicture(file, PREVIEW_PIXELS * 2)
        onScreen { settings.overlay = bitmap }
    }

    /** An empty photo for the camera app to fill. */
    fun newPhoto(): Pair<File, Uri> {
        val file = File(shareFolder(), "photo-${System.nanoTime()}.jpg")
        file.createNewFile()
        rememberScan()
        return file to FileProvider.getUriForFile(app, "${app.packageName}.files", file)
    }

    fun addPhoto(file: File, taken: Boolean = true) {
        File(app.cacheDir, OPEN_SCAN).delete()
        val space = workspace
        if (!taken || space == null || file.length() == 0L) {
            file.delete()
            return
        }
        changeSettings()
        onEngine {
            val kept = space.newFile("jpg")
            file.copyTo(kept)
            file.delete()
            addPicture(space, "Photo ${shots.size + 1}.jpg", kept)
        }
    }

    /** Notes the pictures, in case Android stops the app while the camera app is open. */
    private fun rememberScan() {
        val list = JSONArray()
        for (shot in shots) with(shot.picture) {
            val spots = JSONArray(corners.list.flatMap { listOf(it.x.toDouble(), it.y.toDouble()) })
            list.put(JSONObject().put("name", shot.name).put("file", file.path).put("turns", turns).put("look", look.name).put("corners", spots))
        }
        val folder = workspace?.folder?.path ?: return
        File(app.cacheDir, OPEN_SCAN).writeText(JSONObject().put("tool", tool?.name).put("folder", folder).put("shots", list).toString())
    }

    /** Android stopped the app and the person came back. Picks up the scan that was open. */
    fun comeBack() {
        val note = File(app.cacheDir, OPEN_SCAN)
        if (tool != null || !note.exists()) return
        val saved = try {
            JSONObject(note.readText())
        } catch (_: org.json.JSONException) {
            return
        }
        openTool(Tool.valueOf(saved.getString("tool")))
        val space = Workspace(File(saved.getString("folder")))
        workspace = space
        val list = saved.getJSONArray("shots")
        val pictures = (0 until list.length()).map { index ->
            val item = list.getJSONObject(index)
            val at = item.getJSONArray("corners").let { spots -> (0..3).map { Spot(spots.getDouble(it * 2).toFloat(), spots.getDouble(it * 2 + 1).toFloat()) } }
            item.getString("name") to Picture(File(item.getString("file")), item.getInt("turns"), Corners(at[0], at[1], at[2], at[3]), Look.valueOf(item.getString("look")))
        }
        onEngine {
            // All at once, so that the new photo cannot come between them.
            val thumbnails = pictures.map { (_, picture) -> prepare(picture, PREVIEW_PIXELS) }
            onScreen {
                if (workspace !== space) return@onScreen
                shots.addAll(0, pictures.zip(thumbnails) { (name, picture), thumbnail -> Shot(nextId++, name, picture, thumbnail) })
                outputName = defaultName()
            }
        }
    }

    fun repeatCell(at: Int) = cells.add(at + 1, cells[at].copy(id = nextId++))

    fun resetCells() {
        val pages = docs.firstOrNull()?.pages ?: return
        cells.clear()
        cells.addAll((0 until pages).map { PageCell(nextId++, it, 0) })
    }

    // Pages on screen

    /** A page drawn about [width] pixels wide. */
    suspend fun pageImage(doc: Doc, index: Int, width: Int): Bitmap? {
        val key = "${doc.id}/$index/$width"
        pageImages.get(key)?.let { return it }
        return quietly {
            pageImages.get(key) ?: run {
                val pages = readerOf(doc.file)
                pages.draw(index, width / pages.size(index).first, PREVIEW_PIXELS * 4).also { pageImages.put(key, it) }
            }
        }
    }

    suspend fun pageSize(doc: Doc, index: Int): Pair<Float, Float>? = quietly { readerOf(doc.file).size(index) }

    /** The first page of a finished PDF. */
    suspend fun firstPage(file: File): Bitmap? = quietly { PageReader(file).use { it.draw(0, 1.4f) } }

    private fun readerOf(file: File): PageReader {
        reader?.let { (open, pages) -> if (open == file) return pages }
        reader?.second?.close()
        reader = null
        return PageReader(file).also { reader = file to it }
    }

    private fun forgetPages() {
        reader?.second?.close()
        reader = null
        pageImages.evictAll()
    }

    private suspend fun <T> quietly(action: () -> T): T? = withContext(engine) {
        try {
            action()
        } catch (_: Exception) {
            null
        } catch (_: OutOfMemoryError) {
            null
        }
    }

    // Running a job

    /** What Stamp or Sign would draw, or null while something is missing. */
    fun drawing(): PlacedDrawing? = try {
        makeDrawing(tool == Tool.Sign)
    } catch (_: UserError) {
        null
    }

    private fun makeDrawing(sign: Boolean): PlacedDrawing = with(settings) {
        val picture = { PictureDrawing(overlay ?: throw UserError("Choose a picture first."), overlayWidth, opacity, position) }
        when {
            !sign && stampWithPicture -> picture()
            !sign -> TextStamp(stampText, fonts, stampSize, opacity, stampAngle, position)
            signMode == SignMode.Draw -> DrawnSignature(strokes.toList(), overlayWidth, opacity, position)
            signMode == SignMode.Type -> TypedSignature(typed, fonts, overlayWidth, opacity, position)
            else -> picture()
        }
    }

    fun run() {
        val current = tool ?: return
        val space = workspace ?: return
        problem = null
        stopped = false
        working = Working(0, 0)
        val files = docs.toList()
        val pictures = shots.map { it.picture }
        val before = files.sumOf { it.bytes }
        job = viewModelScope.launch {
            try {
                val progress = Progress { done, total ->
                    if (stopped) throw CancellationException()
                    viewModelScope.launch { if (working != null) working = Working(done, total) }
                }
                val done = withContext(engine) { perform(current, space, files, pictures, before, progress) }
                val locks = current == Tool.Lock || (current == Tool.Batch && settings.batchJob == BatchJob.Lock)
                val unlocked = files.any { it.hadPassword } && current != Tool.Unlock && !locks
                val note = if (unlocked) "${done.note}\nThe result has no password. Use Lock to add one.".trim() else done.note
                if (tool == current && !stopped) outcome = Outcome(done.outputs, note, done.before)
            } catch (_: CancellationException) {
                // The person stopped it.
            } catch (error: Throwable) {
                problem = explain(error)
            } finally {
                working = null
            }
        }
    }

    fun stop() {
        stopped = true
    }

    private fun perform(tool: Tool, space: Workspace, files: List<Doc>, pictures: List<Picture>, before: Long, progress: Progress): Outcome {
        if (tool.input == Input.Pictures) return picturesOutcome(tool, space, pictures, progress)
        if (files.isEmpty()) throw UserError("Choose a PDF first.")
        val first = files.first()
        val source = first.file
        val set = settings
        var note = ""
        val result: File = when (tool) {
            Tool.Join -> {
                if (files.size < 2) throw UserError("Add at least two PDFs to join.")
                space.join(files.map { it.file }, progress)
            }
            Tool.Orderly -> space.bundle(files.map { BundleItem(it.file, it.header) }, set.contents, set.headerSize, fonts, progress)
            Tool.Split -> {
                val parts = space.split(source, set.ranges, progress)
                val base = baseName(first.name)
                return Outcome(uniqueNames(parts.map { (label, file) -> Output(partName(base, "$label.pdf"), file) }), "", before)
            }
            Tool.Organize -> space.arrange(source, cells.map { PageTurn(it.index, it.degrees) })
            Tool.Rotate -> space.rotate(source, set.pages, set.degrees)
            Tool.Crop -> {
                val cropped = space.crop(source, set.pages, set.margins)
                if (set.cropForGood) space.rasterize(cropped, 2f, 88, progress = progress) else {
                    note = "What you cropped is hidden, not removed. Someone could still bring it back."
                    cropped
                }
            }
            Tool.Number -> space.numberPages(source, set.number, fonts)
            Tool.Compress -> compress(space, source, set, progress).also {
                if (it == source) note = "DocOS could not make this file any smaller, so this is a copy of it."
                else target(set)?.let { wanted -> if (it.length() > wanted) note = "This is as small as DocOS can make it. It is still over your target." }
            }
            Tool.Convert -> {
                val inside = if (set.embedded) space.embeddedPictures(source, progress) else null
                if (inside != null && inside.skipped > 0) note = "DocOS could not read ${inside.skipped} of the pictures. To get them, save every page as a JPG instead."
                val parts = inside?.files ?: space.pagesToJpg(source, if (set.fine) 4f else 2f, 88, progress)
                val base = baseName(first.name)
                return Outcome(uniqueNames(parts.map { (name, file) -> Output(partName(base, name), file) }), note, before)
            }
            Tool.Text -> return Outcome(listOf(Output("${baseName(first.name)}.txt", space.extractText(source, set.markPages, progress))), "", before)
            Tool.Ocr -> {
                val read = recognizer.recognize(space, source, set.ocr, progress)
                note = describe(read)
                read.file
            }
            Tool.Sign, Tool.Stamp -> space.stamp(source, makeDrawing(tool == Tool.Sign), if (set.everyPage) null else shownPage)
            Tool.Forms -> space.fillForm(source, answers.toMap(), fonts)
            Tool.Redact -> {
                note = "Every page is now a picture, so nothing is left under the boxes. Check each page before you share it."
                space.redact(source, set.boxes.toList(), progress = progress)
            }
            Tool.Lock -> space.lock(source, set.password, set.repeated)
            Tool.Unlock -> if (first.hadPassword) source else throw UserError("This PDF has no password, so there is nothing to remove.")
            Tool.Clean -> space.clean(source, set.removeAnnotations)
            Tool.Flatten -> space.rasterize(source, if (set.fine) 2.5f else 1.6f, if (set.fine) 90 else 82, progress = progress)
            Tool.Metadata -> space.writeDetails(source, set.details)
            Tool.Batch -> return batch(space, files, set, before, progress)
            Tool.Scan, Tool.Images -> error("Pictures are handled above")
        }
        return Outcome(listOf(Output("${defaultName()}.pdf", result)), note, before)
    }

    private fun picturesOutcome(tool: Tool, space: Workspace, pictures: List<Picture>, progress: Progress): Outcome {
        val set = settings
        var file = space.picturesToPdf(pictures, set.paper, target(set), progress)
        val before = pictures.sumOf { it.file.length() }
        var note = ""
        target(set)?.let { wanted -> if (file.length() > wanted) note = "This is as small as DocOS can make it. It is still over your target." }
        if (tool == Tool.Scan && set.searchable) {
            val read = recognizer.recognize(space, file, set.ocr, progress)
            file = read.file
            note = listOf(note, describe(read)).filter { it.isNotEmpty() }.joinToString(" ")
        }
        return Outcome(listOf(Output("${defaultName()}.pdf", file)), note, before)
    }

    private fun batch(space: Workspace, files: List<Doc>, set: Settings, before: Long, progress: Progress): Outcome {
        val job = set.batchJob
        // Inside one file, only listen for the person stopping the job.
        val quiet = Progress { _, _ -> if (stopped) throw CancellationException() }
        val stamp = if (job == BatchJob.Stamp) makeDrawing(false) else null
        val sources = files.map { Output(it.name, it.file) }
        val result = space.batch(sources, progress) { item ->
            val base = baseName(item.name)
            if (job == BatchJob.Pictures) {
                return@batch space.pagesToJpg(item.file, 2f, 88, quiet).map { (name, file) -> Output(partName(base, name), file) }
            }
            val file = when (job) {
                BatchJob.Compress -> compress(space, item.file, set, quiet)
                BatchJob.Stamp -> space.stamp(item.file, stamp!!, null)
                BatchJob.Organize -> {
                    val pages = space.open(item.file) { Ranges.sequence(set.pages, it.numberOfPages) }
                    space.arrange(item.file, pages.map { PageTurn(it) })
                }
                BatchJob.Lock -> space.lock(item.file, set.password, set.repeated)
                BatchJob.Ocr -> recognizer.recognize(space, item.file, set.ocr, quiet).file
                BatchJob.Pictures -> error("Pictures are handled above")
            }
            listOf(Output(safeName("$base-${job.suffix}", job.suffix) + ".pdf", file))
        }
        val note = if (result.failures.isEmpty()) "" else {
            result.failures.joinToString("\n", prefix = "Not done:\n") { (name, reason) -> "$name: $reason" }
        }
        return Outcome(result.outputs, note, before)
    }

    private fun compress(space: Workspace, file: File, set: Settings, progress: Progress) = space.compress(file, set.level, target(set), progress)

    private fun target(set: Settings): Long? {
        if (set.targetMb.isBlank()) return null
        val megabytes = set.targetMb.replace(',', '.').toDoubleOrNull() ?: throw UserError("Enter the target size as a number, such as 1.5.")
        return (megabytes * 1024 * 1024).toLong()
    }

    private fun describe(result: OcrResult): String = when {
        result.read.isEmpty() -> "Every page already had text, so nothing was changed."
        result.empty.size == result.read.size -> "DocOS found no text. Try a sharper scan, or check the language."
        result.empty.isNotEmpty() -> "No text was found on ${pagesNamed(result.empty)}. Check names and numbers on the others yourself."
        else -> "Check names and numbers yourself. Text recognition makes mistakes."
    }

    private fun pagesNamed(pages: List<Int>) = (if (pages.size == 1) "page " else "pages ") + Ranges.describe(pages)

    /** [part] holds the pages and the extension, which a long [base] must not push out. */
    private fun partName(base: String, part: String) = "${safeName(base, "document")}-$part"

    private fun headerFor(name: String) = baseName(name).replace('_', ' ')

    private fun defaultName(): String {
        val current = tool ?: return "document"
        val first = docs.firstOrNull()?.name ?: return if (current == Tool.Scan) "Scan" else "Pictures"
        return safeName("${baseName(first)}-${current.suffix}", current.suffix)
    }

    // Keeping the result

    /** One file as it is, and several as a ZIP. */
    val outputExtension: String get() = outcome?.outputs?.singleOrNull()?.name?.substringAfterLast('.') ?: "zip"

    val outputType: String get() = typeOf(outputExtension)

    val finalName: String get() = "${safeName(outputName, "document")}.$outputExtension"

    fun save(target: Uri) {
        val done = outcome ?: return
        val space = workspace ?: return
        onEngine {
            val file = done.outputs.singleOrNull()?.file ?: space.zip(done.outputs)
            val stream = app.contentResolver.openOutputStream(target, "wt") ?: throw IOException("No access")
            stream.use { output -> file.inputStream().use { it.copyTo(output) } }
            onScreen { saved = true }
        }
    }

    /** Gives [action] an intent that hands the result to another app. */
    fun share(open: Boolean, action: (Intent) -> Unit) {
        val done = outcome ?: return
        val single = done.outputs.singleOrNull()
        val name = finalName
        onEngine {
            val folder = File(shareFolder(), System.nanoTime().toString()).apply { mkdirs() }
            val files = if (single != null) listOf(Output(name, single.file)) else done.outputs
            val uris = files.map { output ->
                val copy = File(folder, output.name)
                output.file.copyTo(copy)
                FileProvider.getUriForFile(app, "${app.packageName}.files", copy)
            }
            val type = files.map { typeOf(it.name.substringAfterLast('.')) }.distinct().singleOrNull() ?: "*/*"
            val intent = when {
                open -> Intent(Intent.ACTION_VIEW).setDataAndType(uris.first(), type)
                uris.size == 1 -> Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, uris.first())
                else -> Intent(Intent.ACTION_SEND_MULTIPLE).setType(type).putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris))
            }
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            // The permission to read travels with the clip.
            intent.clipData = android.content.ClipData.newRawUri(null, uris.first()).apply { uris.drop(1).forEach { addItem(android.content.ClipData.Item(it)) } }
            onScreen { action(intent) }
        }
    }

    // Plumbing

    private fun onEngine(action: suspend () -> Unit) {
        loading++
        val space = workspace
        viewModelScope.launch {
            try {
                withContext(engine) { action() }
            } catch (_: CancellationException) {
                // The tool was closed.
            } catch (error: Throwable) {
                if (workspace === space) problem = explain(error)
            } finally {
                if (workspace === space) loading--
            }
        }
    }

    private suspend fun onScreen(action: () -> Unit) = withContext(Dispatchers.Main) { action() }

    private fun explain(error: Throwable): String = when (error) {
        is UserError -> error.message.orEmpty()
        is OutOfMemoryError -> "This is too large for the memory on this phone. Try fewer pages or smaller pictures."
        is IOException -> {
            if (error.message.orEmpty().contains("ENOSPC")) "The phone is out of storage. Free some space and try again."
            else "DocOS could not read or write this file. Check it and try again."
        }
        else -> "DocOS could not finish this. Check the file and the settings, then try again."
    }

    private fun shareFolder() = File(app.cacheDir, "share").apply { mkdirs() }

    private fun nameOf(uri: Uri): String {
        val name = try {
            app.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
        } catch (_: Exception) {
            null
        }
        return safeName(name ?: "document", "document")
    }

    private fun copy(space: Workspace, uri: Uri, name: String): File {
        val file = space.newFile("in")
        val input = try {
            app.contentResolver.openInputStream(uri)
        } catch (_: Exception) {
            null
        } ?: throw UserError("DocOS could not open $name. Choose it again.")
        input.use { source ->
            file.outputStream().use { target ->
                val buffer = ByteArray(64 * 1024)
                var total = 0L
                while (true) {
                    val count = source.read(buffer)
                    if (count < 0) break
                    total += count
                    if (total > MAX_FILE_BYTES) {
                        file.delete()
                        throw UserError("$name is larger than ${MAX_FILE_BYTES / 1024 / 1024} MB, which is too much for DocOS on a phone.")
                    }
                    target.write(buffer, 0, count)
                }
            }
        }
        return file
    }

    override fun onCleared() {
        closeTool()
        executor.shutdown()
    }

    private companion object {
        const val PREVIEW_PIXELS = 700_000

        fun typeOf(extension: String) = when (extension) {
            "pdf" -> "application/pdf"
            "txt" -> "text/plain"
            "jpg" -> "image/jpeg"
            "png" -> "image/png"
            "jp2" -> "image/jp2"
            "csv" -> "text/csv"
            else -> "application/zip"
        }

        fun decodeWithTransparency(file: File): Bitmap? {
            val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
            android.graphics.BitmapFactory.decodeFile(file.path, bounds)
            if (bounds.outMimeType != "image/png" && bounds.outMimeType != "image/webp") return null
            var sample = 1
            while (bounds.outWidth.toLong() * bounds.outHeight / (sample * sample) > PREVIEW_PIXELS * 4L) sample *= 2
            return android.graphics.BitmapFactory.decodeFile(file.path, android.graphics.BitmapFactory.Options().apply { inSampleSize = sample })
        }
    }
}
