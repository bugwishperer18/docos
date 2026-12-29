package io.github.bugwishperer18.docos.engine

import com.tom_roush.pdfbox.cos.COSArray
import com.tom_roush.pdfbox.cos.COSDictionary
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.multipdf.PDFMergerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.PDDocumentInformation
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle
import java.io.File
import java.util.Calendar

fun Workspace.arrange(file: File, order: List<PageTurn>): File = edit(file) { arrangePages(it, order) }

fun Workspace.rotate(file: File, pages: String, degrees: Int): File = edit(file) { document ->
    val chosen = Ranges.sequence(pages, document.numberOfPages).toSet()
    if (chosen.isEmpty()) throw UserError("Choose at least one page to rotate.")
    chosen.forEach { document.getPage(it).run { rotation = Math.floorMod(rotation + degrees, 360) } }
}

/** One file for each range. The label is the range as typed. */
fun Workspace.split(file: File, ranges: String, progress: Progress = Progress.None): List<Pair<String, File>> {
    val sections = open(file) { Ranges.sections(ranges, it.numberOfPages) }
    return sections.mapIndexed { index, (label, pages) ->
        progress.step(index, sections.size)
        label to arrange(file, pages.map(::PageTurn))
    }
}

data class Margins(val left: Float, val top: Float, val right: Float, val bottom: Float)

/** Hides what lies outside the margins. The hidden part stays in the file, so [rasterize] the result to remove it. */
fun Workspace.crop(file: File, pages: String, margins: Margins): File = edit(file) { document ->
    val sides = listOf(margins.left, margins.top, margins.right, margins.bottom)
    if (sides.any { it < 0 || it.isNaN() }) throw UserError("Crop margins cannot be negative.")
    if (sides.all { it == 0f }) throw UserError("Enter at least one crop margin.")
    for (index in Ranges.sequence(pages, document.numberOfPages).toSet()) {
        val page = document.getPage(index)
        val visible = visiblePage(page)
        if (visible.width - margins.left - margins.right < 36 || visible.height - margins.top - margins.bottom < 36) {
            throw UserError("These margins leave almost nothing of page ${index + 1}. Use smaller ones.")
        }
        val first = visible.matrix.transformPoint(margins.left, margins.bottom)
        val second = visible.matrix.transformPoint(visible.width - margins.right, visible.height - margins.top)
        page.cropBox = PDRectangle(
            minOf(first.x, second.x),
            minOf(first.y, second.y),
            kotlin.math.abs(second.x - first.x),
            kotlin.math.abs(second.y - first.y),
        )
    }
}

data class Details(
    val title: String = "",
    val author: String = "",
    val subject: String = "",
    val keywords: String = "",
    val creator: String = "",
    val producer: String = "",
)

fun Workspace.readDetails(file: File): Details = open(file) {
    val info = it.documentInformation
    Details(
        info.title.orEmpty(),
        info.author.orEmpty(),
        info.subject.orEmpty(),
        info.keywords.orEmpty(),
        info.creator.orEmpty(),
        info.producer.orEmpty(),
    )
}

/** Writes the details as given. An empty one is removed. */
fun Workspace.writeDetails(file: File, details: Details): File = edit(file) { document ->
    document.documentInformation.apply {
        title = details.title.trim().ifEmpty { null }
        author = details.author.trim().ifEmpty { null }
        subject = details.subject.trim().ifEmpty { null }
        keywords = details.keywords.trim().ifEmpty { null }
        creator = details.creator.trim().ifEmpty { null }
        producer = details.producer.trim().ifEmpty { null }
    }
    // The XMP packet repeats the old values, which would undo an edit or removal.
    document.documentCatalog.metadata = null
}

/** Removes the details, scripts, attachments and editing history that a file carries, and comments if asked. */
fun Workspace.clean(file: File, removeAnnotations: Boolean): File = edit(file) { document ->
    val catalog = document.documentCatalog.cosObject
    useDirectDestinations(document)
    keepOnlyCatalogEntries(catalog)
    for (page in document.pages) {
        val annotations = page.cosObject.getDictionaryObject(COSName.ANNOTS) as? COSArray ?: continue
        if (removeAnnotations) {
            page.cosObject.removeItem(COSName.ANNOTS)
            continue
        }
        val left = COSArray()
        annotations.forEach { item ->
            val annotation = resolved(item) as? COSDictionary
            // The window of a note leads back to the note.
            val note = annotation?.getDictionaryObject(COSName.PARENT) as? COSDictionary
            if (annotation != null && listOf(annotation, note).none { it?.getCOSName(COSName.SUBTYPE)?.name == "FileAttachment" }) left.add(item)
        }
        page.cosObject.setItem(COSName.ANNOTS, left)
    }
    if (removeAnnotations) catalog.removeItem(COSName.ACRO_FORM)
    for (item in reachableDictionaries(catalog)) {
        // EF holds an attached file, and AF leads to one. A page, a picture or a link can have them too.
        for (key in listOf("Metadata", "PieceInfo", "LastModified", "AA", "AF", "EF")) item.removeItem(name(key))
        if (item.getCOSName(COSName.S)?.name == "JavaScript") item.clear()
    }
    document.documentInformation = PDDocumentInformation()
}

private fun Workspace.append(target: PDDocument, source: PDDocument) {
    useDirectDestinations(source)
    PDFMergerUtility().appendDocument(target, source)
}

/** The PDFs in order, in one file. */
fun Workspace.join(files: List<File>, progress: Progress = Progress.None): File = combine(files, progress) {}

private fun Workspace.combine(files: List<File>, progress: Progress, finish: (PDDocument) -> Unit): File {
    if (files.isEmpty()) throw UserError("Choose at least one PDF.")
    // Merged pages read from their source until the result is saved.
    val sources = mutableListOf<PDDocument>()
    try {
        newDocument().use { target ->
            files.forEachIndexed { index, file ->
                progress.step(index, files.size + 1)
                append(target, load(file).also(sources::add))
            }
            progress.step(files.size, files.size + 1)
            // The first file's details would otherwise describe the whole.
            if (files.size > 1) {
                target.documentCatalog.metadata = null
                target.documentCatalog.cosObject.removeItem(name("PageLabels"))
                target.documentInformation = PDDocumentInformation().apply { creationDate = Calendar.getInstance() }
            }
            finish(target)
            return save(target)
        }
    } finally {
        sources.forEach { it.close() }
    }
}

class BundleItem(val file: File, val header: String)

/** A bundle: a header on every page, a bookmark for each document, and a contents page if asked. */
fun Workspace.bundle(items: List<BundleItem>, contents: Boolean, headerSize: Float, fonts: Fonts, progress: Progress = Progress.None): File {
    val headers = items.mapIndexed { index, item -> item.header.replace(Regex("\\s+"), " ").trim().ifEmpty { "Document ${index + 1}" } }
    val counts = mutableListOf<Int>()
    val bookmarkCounts = mutableListOf<Int>()
    for (item in items) open(item.file) {
        counts += it.numberOfPages
        bookmarkCounts += readBookmarks(it).size
    }
    val front = if (contents) listOf(contentsPages(headers.zip(counts), fonts)) else emptyList()
    val frontPages = front.firstOrNull()?.let { file -> open(file) { it.numberOfPages } } ?: 0
    return combine(front + items.map { it.file }, progress) { document ->
        val remaining = readBookmarks(document).toMutableList()
        val bookmarks = mutableListOf<Bookmark>()
        val overlays = mutableListOf<PageOverlay>()
        var start = frontPages
        headers.forEachIndexed { index, header ->
            val own = List(minOf(bookmarkCounts[index], remaining.size)) { remaining.removeAt(0) }
            bookmarks += newBookmark(header, document.getPage(start).cosObject, own)
            for (page in 0 until counts[index]) {
                overlays += PageOverlay(start + page, start + page, bundleHeader(header, page + 1, counts[index], headerSize, fonts))
            }
            start += counts[index]
        }
        writeBookmarks(document, bookmarks)
        drawOnPages(document, overlays)
    }
}
