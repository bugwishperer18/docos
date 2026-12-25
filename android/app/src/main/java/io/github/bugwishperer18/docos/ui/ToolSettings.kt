package io.github.bugwishperer18.docos.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import io.github.bugwishperer18.docos.BatchJob
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.Settings
import io.github.bugwishperer18.docos.SignMode
import io.github.bugwishperer18.docos.Tool
import io.github.bugwishperer18.docos.engine.Box
import io.github.bugwishperer18.docos.engine.Compression
import io.github.bugwishperer18.docos.engine.FieldKind
import io.github.bugwishperer18.docos.engine.Language
import io.github.bugwishperer18.docos.engine.PaperSize
import io.github.bugwishperer18.docos.engine.Place
import io.github.bugwishperer18.docos.engine.Position
import io.github.bugwishperer18.docos.engine.Recognizer
import io.github.bugwishperer18.docos.engine.pageNumber
import kotlin.math.roundToInt

@Composable
fun ToolSettings(model: DocosModel, tool: Tool) {
    val set = model.settings
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        when (tool) {
            Tool.Join, Tool.Split, Tool.Rotate -> Unit
            Tool.Organize -> {
                FinePrint("Tap a page to move, turn, copy or remove it. You can also hold a page and drag it.")
                TextButton({ model.resetCells() }) { Text("Start over") }
            }
            Tool.Orderly -> {
                Check("Add a contents page", set.contents) { set.contents = it }
                More { SliderRow("Header size", set.headerSize, 6f..18f, "${set.headerSize.roundToInt()} pt") { set.headerSize = it.roundToInt().toFloat() } }
            }
            Tool.Crop -> CropSettings(model)
            Tool.Number -> NumberSettings(model)
            Tool.Compress -> CompressSettings(set)
            Tool.Convert -> {
                Radios(
                    listOf(false, true), set.embedded, { if (it) "Pictures inside the PDF" else "Every page as a JPG" },
                    { if (it) "Photos and logos, without the text around them" else "" },
                ) { set.embedded = it }
                if (!set.embedded) Check("Fine quality", set.fine, "Sharper when you print, but larger") { set.fine = it }
            }
            Tool.Text -> {
                Check("Mark where each page starts", set.markPages) { set.markPages = it }
                FinePrint("A scan has no text of its own. Use OCR on it first.")
            }
            Tool.Ocr -> OcrSettings(set, forced = true)
            Tool.Scan -> {
                FinePrint("Tap a picture to move its edges, change how it looks, or turn it. Hold and drag to change the order.")
                Check("Make the text searchable", set.searchable, if (Recognizer.isAvailable) "Takes a few seconds for each page" else NO_OCR) { set.searchable = it && Recognizer.isAvailable }
                if (set.searchable) Languages(set)
                More { PictureSettings(set) }
            }
            Tool.Images -> {
                FinePrint("Tap a picture to edit it, turn it or remove it. Hold and drag to change the order.")
                PictureSettings(set)
            }
            Tool.Sign -> SignSettings(model)
            Tool.Stamp -> {
                StampSettings(set)
                Placement(model)
            }
            Tool.Forms -> FormFields(model)
            Tool.Redact -> RedactEditor(model)
            Tool.Lock -> Passwords(set)
            Tool.Unlock -> model.docs.firstOrNull()?.let {
                Text(if (it.hadPassword) "The password is right. You can now save a copy without it." else "This PDF has no password, so there is nothing to remove.")
            }
            Tool.Clean -> {
                Text("Removes the title, author, dates, attached files and scripts, which most readers never show.")
                Check("Remove notes and links too", set.removeAnnotations, "Form fields go as well") { set.removeAnnotations = it }
                FinePrint("What you can see on the pages stays. To remove that, use Redact.")
            }
            Tool.Flatten -> {
                Check("Fine quality", set.fine, "Sharper, but larger") { set.fine = it }
                FinePrint("Every page becomes a picture, so its text can no longer be selected.")
            }
            Tool.Metadata -> with(set.details) {
                Field("Title", title) { set.details = copy(title = it) }
                Field("Author", author) { set.details = copy(author = it) }
                Field("Subject", subject) { set.details = copy(subject = it) }
                Field("Keywords", keywords) { set.details = copy(keywords = it) }
                Field("Made with", creator) { set.details = copy(creator = it) }
                Field("PDF producer", producer) { set.details = copy(producer = it) }
            }
            Tool.Batch -> BatchSettings(set)
        }
    }
}

private const val NO_OCR = "Text recognition needs a 64-bit phone, and this one runs apps in 32 bits."

@Composable
private fun CompressSettings(set: Settings) {
    Radios(Compression.entries, set.level, { it.label }, { it.note }) { set.level = it }
    Field("Aim for a size in MB (optional)", set.targetMb, keyboard = KeyboardType.Decimal, placeholder = "2", help = "DocOS tries lighter settings until the file fits. Some files cannot get that small.") { set.targetMb = it }
}

@Composable
private fun PictureSettings(set: Settings) {
    Dropdown("Page size", PaperSize.entries, set.paper, { it.label }) { set.paper = it }
    Field("Aim for a size in MB (optional)", set.targetMb, keyboard = KeyboardType.Decimal, placeholder = "2") { set.targetMb = it }
}

@Composable
private fun Languages(set: Settings) = Dropdown("Language of the text", Language.entries, set.ocr.language, { it.label }) { set.ocr = set.ocr.copy(language = it) }

@Composable
private fun OcrSettings(set: Settings, forced: Boolean) {
    if (!Recognizer.isAvailable) {
        Notice(NO_OCR)
        return
    }
    Languages(set)
    Check("It is a photo with shadows", set.ocr.photo, "Leave this off for flat scans and faint text") { set.ocr = set.ocr.copy(photo = it) }
    if (forced) More {
        Check("Straighten crooked pages", set.ocr.straighten) { set.ocr = set.ocr.copy(straighten = it) }
        Check("Read pages that already have text again", set.ocr.everyPage, "Use this if their text copies as nonsense. These pages become pictures.") { set.ocr = set.ocr.copy(everyPage = it) }
    }
    FinePrint("Clear scans give the best text. Check names and numbers yourself.")
}

@Composable
private fun Passwords(set: Settings) {
    Field("Password", set.password, secret = true) { set.password = it }
    Field("Password again", set.repeated, secret = true) { set.repeated = it }
    FinePrint("Nobody can recover a forgotten password, so store it somewhere safe. Very old PDF readers cannot open the file.")
}

@Composable
private fun CropSettings(model: DocosModel) {
    val set = model.settings
    val doc = model.docs.firstOrNull() ?: return
    PageStage(model, doc, model.shownPage) { points -> CropLayer(set.margins, points) { set.margins = it } }
    PageSwitcher(model.shownPage, doc.pages) { model.shownPage = it }
    FinePrint("Drag the edges of the frame. The same margins apply to every page you choose.")
    Field("Pages", set.pages, help = "all, or 1-3, 5") { set.pages = it }
    Radios(
        listOf(false, true), set.cropForGood, { if (it) "Remove what is outside for good" else "Hide what is outside" },
        { if (it) "Every page becomes a picture, so its text can no longer be selected" else "Text and forms keep working, but someone could bring it back" },
    ) { set.cropForGood = it }
    More("Exact margins") {
        FinePrint("In points. 72 points make 1 inch.")
        val range = 0f..1440f
        Pair({ NumberField("Left", set.margins.left, range, it) { value -> set.margins = set.margins.copy(left = value) } }) {
            NumberField("Right", set.margins.right, range, it) { value -> set.margins = set.margins.copy(right = value) }
        }
        Pair({ NumberField("Top", set.margins.top, range, it) { value -> set.margins = set.margins.copy(top = value) } }) {
            NumberField("Bottom", set.margins.bottom, range, it) { value -> set.margins = set.margins.copy(bottom = value) }
        }
    }
}

@Composable
private fun Pair(first: @Composable (Modifier) -> Unit, second: @Composable (Modifier) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        first(Modifier.weight(1f))
        second(Modifier.weight(1f))
    }
}

@Composable
private fun NumberSettings(model: DocosModel) {
    val set = model.settings
    val doc = model.docs.firstOrNull() ?: return
    PageStage(model, doc, model.shownPage) { points -> DrawingLayer(pageNumber(set.number, model.shownPage, doc.pages, model.fonts), points) }
    PageSwitcher(model.shownPage, doc.pages) { model.shownPage = it }
    Dropdown("Position", Place.entries, set.number.place, { it.label }) { set.number = set.number.copy(place = it) }
    Pair({ Field("Before the number", set.number.prefix, it) { text -> set.number = set.number.copy(prefix = text) } }) {
        Field("After the number", set.number.suffix, it) { text -> set.number = set.number.copy(suffix = text) }
    }
    Check("Show the total, as in 1 of ${doc.pages}", set.number.includeTotal) { set.number = set.number.copy(includeTotal = it) }
    More {
        NumberField("First number", set.number.start.toFloat(), 0f..100000f, whole = true) { set.number = set.number.copy(start = it.toInt()) }
        SliderRow("Size", set.number.size, 6f..36f, "${set.number.size.roundToInt()} pt") { set.number = set.number.copy(size = it.roundToInt().toFloat()) }
        SliderRow("Distance from the edge", set.number.margin, 8f..144f, "${set.number.margin.roundToInt()} pt") { set.number = set.number.copy(margin = it.roundToInt().toFloat()) }
        SliderRow("Opacity", set.number.opacity, 0.1f..1f, percent(set.number.opacity)) { set.number = set.number.copy(opacity = it) }
    }
}

private fun percent(share: Float) = "${(share * 100).roundToInt()}%"

@Composable
private fun OverlayPicture(model: DocosModel, name: String) {
    val choose = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) model.useOverlay(uri) }
    OutlinedButton({ choose.launch(arrayOf("image/*")) }, Modifier.fillMaxWidth().heightIn(min = 48.dp), shape = MaterialTheme.shapes.small) {
        Text(if (model.settings.overlay == null) "Choose $name" else "Choose another picture")
    }
}

@Composable
private fun SignSettings(model: DocosModel) {
    val set = model.settings
    Chips(SignMode.entries, set.signMode, { it.label }) { set.signMode = it }
    when (set.signMode) {
        SignMode.Draw -> SignaturePad(set.strokes)
        SignMode.Type -> Field("Your name", set.typed) { set.typed = it }
        SignMode.Picture -> OverlayPicture(model, "a picture of your signature")
    }
    Placement(model)
    FinePrint("This puts your signature on the page as a picture. It is not a certificate-based digital signature.")
}

@Composable
private fun StampSettings(set: Settings) {
    Chips(listOf(false, true), set.stampWithPicture, { if (it) "Picture" else "Words" }) { set.stampWithPicture = it }
    if (!set.stampWithPicture) Field("Words to stamp", set.stampText) { set.stampText = it }
}

@Composable
private fun Placement(model: DocosModel) {
    val set = model.settings
    val doc = model.docs.firstOrNull() ?: return
    if (model.settings.stampWithPicture && model.tool == Tool.Stamp) OverlayPicture(model, "a picture")
    val drawing = model.drawing()
    PageStage(model, doc, model.shownPage) { points -> PlacementLayer(drawing, points) { x, y -> set.position = set.position.copy(x = x, y = y) } }
    PageSwitcher(model.shownPage, doc.pages) { model.shownPage = it }
    if (drawing != null) FinePrint("Drag it to its place, or tap where it should go.")
    if (doc.pages > 1) Radios(listOf(false, true), set.everyPage, { if (it) "On every page" else "Only on page ${model.shownPage + 1}" }) { set.everyPage = it }
    val shaped = model.tool == Tool.Sign || set.stampWithPicture
    if (shaped) SliderRow("Width", set.overlayWidth, 0.05f..1f, percent(set.overlayWidth)) { set.overlayWidth = it } else TextStampSize(set)
    More {
        SliderRow("Opacity", set.opacity, 0.05f..1f, percent(set.opacity)) { set.opacity = it }
        Dropdown("Position", listOf<Place?>(null) + Place.entries, if (set.position.x == null) set.position.place else null, { it?.label ?: "Where you put it" }) {
            if (it != null) set.position = Position(it)
        }
    }
}

@Composable
private fun TextStampSize(set: Settings) {
    SliderRow("Size", set.stampSize, 8f..144f, "${set.stampSize.roundToInt()} pt") { set.stampSize = it.roundToInt().toFloat() }
    SliderRow("Angle", set.stampAngle, -90f..90f, "${set.stampAngle.roundToInt()}°") { set.stampAngle = it.roundToInt().toFloat() }
}

@Composable
private fun FormFields(model: DocosModel) {
    for (field in model.fields) {
        val value = model.answers[field.name] ?: field.value
        val change = { text: String -> model.answers[field.name] = text }
        when (field.kind) {
            FieldKind.Text -> Field(field.label, value, onChange = change)
            FieldKind.LongText -> Field(field.label, value, lines = 3, onChange = change)
            FieldKind.Check -> Check(field.label, value.isNotEmpty()) { change(if (it) "Yes" else "") }
            FieldKind.Choice -> Dropdown(field.label, listOf("") + field.options.map { it.value }.filter { it.isNotEmpty() }, value, { chosen ->
                field.options.firstOrNull { it.value == chosen }?.label ?: chosen
            }, change)
        }
    }
}

@Composable
private fun RedactEditor(model: DocosModel) {
    val boxes = model.settings.boxes
    val doc = model.docs.firstOrNull() ?: return
    var chosen by remember(doc.id) { mutableStateOf<Box?>(null) }
    PageStage(model, doc, model.shownPage) { RedactionLayer(model.shownPage, boxes, chosen) { chosen = it } }
    PageSwitcher(model.shownPage, doc.pages) {
        model.shownPage = it
        chosen = null
    }
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        val pages = boxes.map { it.page }.distinct().size
        Text(if (boxes.isEmpty()) "No boxes yet" else "${if (boxes.size == 1) "1 box" else "${boxes.size} boxes"} on ${count(pages, "page")}")
        val box = chosen
        if (box != null) TextButton({
            boxes.remove(box)
            chosen = null
        }) { Text("Remove this box") }
        else TextButton({ boxes.removeAt(boxes.lastIndex) }, enabled = boxes.isNotEmpty()) { Text("Undo") }
    }
    FinePrint("Drag over what should go. Use two fingers to zoom in, and tap a box to remove it. Every page becomes a picture, so nothing stays under the boxes.")
}

@Composable
private fun BatchSettings(set: Settings) {
    Dropdown("Job for every file", BatchJob.entries, set.batchJob, { it.label }) { set.batchJob = it }
    when (set.batchJob) {
        BatchJob.Compress -> CompressSettings(set)
        BatchJob.Stamp -> {
            Field("Words to stamp", set.stampText) { set.stampText = it }
            Dropdown("Position", Place.entries, set.position.place, { it.label }) { set.position = Position(it) }
            TextStampSize(set)
            SliderRow("Opacity", set.opacity, 0.05f..1f, percent(set.opacity)) { set.opacity = it }
        }
        BatchJob.Pictures -> FinePrint("Saves every page of every file as a JPG.")
        BatchJob.Organize -> Field("Pages to keep, in order", set.pages, help = "For example 1-3, 5, or 3-1 to turn the order around") { set.pages = it }
        BatchJob.Lock -> Passwords(set)
        BatchJob.Ocr -> OcrSettings(set, forced = false)
    }
}
