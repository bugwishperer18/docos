package io.github.bugwishperer18.docos.engine

import com.tom_roush.pdfbox.cos.COSArray
import com.tom_roush.pdfbox.cos.COSBase
import com.tom_roush.pdfbox.cos.COSDictionary
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.cos.COSObject
import com.tom_roush.pdfbox.cos.COSString
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.interactive.documentnavigation.destination.PDNamedDestination
import java.util.Collections
import java.util.IdentityHashMap

// Copying pages without losing what they hold, and without carrying over what the person left out.
// This follows pdf_pages.py, which does the same for the site.

internal fun <T> identitySet(): MutableSet<T> = Collections.newSetFromMap(IdentityHashMap())

internal fun name(text: String): COSName = COSName.getPDFName(text)

internal fun resolved(value: COSBase?): COSBase? = if (value is COSObject) value.`object` else value

/** Every dictionary that would be written to the file. */
internal fun reachableDictionaries(start: COSBase): List<COSDictionary> {
    val seen = identitySet<COSBase>()
    val found = mutableListOf<COSDictionary>()
    val pending = ArrayDeque<COSBase>()
    pending += start
    while (pending.isNotEmpty()) {
        val item = resolved(pending.removeLast()) ?: continue
        if (item !is COSDictionary && item !is COSArray) continue
        if (!seen.add(item)) continue
        if (item is COSDictionary) {
            found += item
            item.values.forEach { if (it != null) pending += it }
        } else if (item is COSArray) {
            item.forEach { if (it != null) pending += it }
        }
    }
    return found
}

/** One bookmark and the bookmarks below it. */
internal class Bookmark(val item: COSDictionary, var children: List<Bookmark>)

internal fun readBookmarks(document: PDDocument): List<Bookmark> {
    val seen = identitySet<COSDictionary>()

    fun level(parent: COSDictionary, depth: Int): List<Bookmark> {
        val result = mutableListOf<Bookmark>()
        var item = parent.getDictionaryObject(COSName.FIRST) as? COSDictionary
        while (item != null && seen.add(item)) {
            result += Bookmark(item, if (depth < 60) level(item, depth + 1) else emptyList())
            item = item.getDictionaryObject(COSName.NEXT) as? COSDictionary
        }
        return result
    }
    val root = document.documentCatalog.cosObject.getDictionaryObject(COSName.OUTLINES) as? COSDictionary
    return if (root == null) emptyList() else level(root, 0)
}

internal fun writeBookmarks(document: PDDocument, bookmarks: List<Bookmark>) {
    val catalog = document.documentCatalog.cosObject
    if (bookmarks.isEmpty()) {
        catalog.removeItem(COSName.OUTLINES)
        return
    }

    fun link(parent: COSDictionary, children: List<Bookmark>) {
        listOf(COSName.FIRST, COSName.LAST, COSName.COUNT).forEach(parent::removeItem)
        if (children.isEmpty()) return
        parent.setItem(COSName.FIRST, children.first().item)
        parent.setItem(COSName.LAST, children.last().item)
        children.forEachIndexed { index, child ->
            val item = child.item
            item.setItem(COSName.PARENT, parent)
            if (index > 0) item.setItem(COSName.PREV, children[index - 1].item) else item.removeItem(COSName.PREV)
            if (index < children.lastIndex) item.setItem(COSName.NEXT, children[index + 1].item) else item.removeItem(COSName.NEXT)
            link(item, child.children)
            // A negative count keeps the bookmark closed.
            if (child.children.isNotEmpty()) item.setInt(COSName.COUNT, -child.children.size)
        }
    }
    val root = COSDictionary()
    root.setItem(COSName.TYPE, COSName.OUTLINES)
    link(root, bookmarks)
    root.setInt(COSName.COUNT, bookmarks.size)
    catalog.setItem(COSName.OUTLINES, root)
}

/**
 * Points links and bookmarks straight at pages. Two documents can use one name for different places,
 * and a combined file has a single list of names.
 */
internal fun useDirectDestinations(document: PDDocument) {
    val catalog = document.documentCatalog

    fun direct(value: COSBase?): COSArray? {
        val text = when (value) {
            is COSName -> value.name
            is COSString -> value.string
            else -> return null
        }
        return try {
            catalog.findNamedDestinationPage(PDNamedDestination(text))?.cosObject
        } catch (_: Exception) {
            null
        }
    }
    if (catalog.cosObject.containsKey(COSName.DESTS) || catalog.cosObject.containsKey(COSName.NAMES)) {
        for (item in reachableDictionaries(catalog.cosObject)) {
            direct(item.getDictionaryObject(COSName.DEST))?.let { item.setItem(COSName.DEST, it) }
            if (item.getCOSName(COSName.S)?.name == "GoTo") {
                direct(item.getDictionaryObject(COSName.D))?.let { item.setItem(COSName.D, it) }
            }
        }
    }
    catalog.cosObject.removeItem(COSName.DESTS)
    (catalog.cosObject.getDictionaryObject(COSName.NAMES) as? COSDictionary)?.removeItem(COSName.DESTS)
}

/** The page that a bookmark or link opens, if it opens one in this file. */
private fun targetPage(item: COSDictionary): COSDictionary? {
    val action = item.getDictionaryObject(COSName.A) as? COSDictionary
    val target = item.getDictionaryObject(COSName.DEST)
        ?: action?.takeIf { it.getCOSName(COSName.S)?.name == "GoTo" }?.getDictionaryObject(COSName.D)
    return (target as? COSArray)?.takeIf { it.size() > 0 }?.getObject(0) as? COSDictionary
}

/** A page of the source, counted from 0, and how far to turn it. */
data class PageTurn(val index: Int, val degrees: Int = 0)

private val INHERITED = listOf(COSName.RESOURCES, COSName.MEDIA_BOX, COSName.CROP_BOX, COSName.ROTATE)

/** Leaves the document with only [order]. Pages may repeat, and repeated pages share their form fields. */
internal fun arrangePages(document: PDDocument, order: List<PageTurn>) {
    if (order.isEmpty()) throw UserError("Your settings remove every page. Keep at least one page.")
    useDirectDestinations(document)
    val catalog = document.documentCatalog.cosObject
    val sources = document.pages.toList()
    val originals = sources.map { it.cosObject }
    for (page in originals) {
        var parent = page.getDictionaryObject(COSName.PARENT) as? COSDictionary
        val seen = identitySet<COSDictionary>()
        while (parent != null && seen.add(parent)) {
            for (key in INHERITED) if (!page.containsKey(key) && parent.containsKey(key)) page.setItem(key, parent.getItem(key))
            parent = parent.getDictionaryObject(COSName.PARENT) as? COSDictionary
        }
        // Article threads lead to other pages.
        page.removeItem(COSName.B)
    }

    val turns = sources.map { it.rotation }
    val kept = identitySet<COSDictionary>()
    val pages = order.map { (index, degrees) ->
        val page = if (kept.add(originals[index])) originals[index] else COSDictionary(originals[index])
        page.setInt(COSName.ROTATE, Math.floorMod(turns[index] + degrees, 360))
        page
    }
    val root = COSDictionary()
    root.setItem(COSName.TYPE, COSName.PAGES)
    root.setItem(COSName.KIDS, COSArray().apply { pages.forEach(::add) })
    root.setInt(COSName.COUNT, pages.size)
    pages.forEach { it.setItem(COSName.PARENT, root) }
    catalog.setItem(COSName.PAGES, root)
    catalog.removeItem(name("PageLabels"))

    val omitted = originals.filter { it !in kept }
    if (omitted.isNotEmpty()) dropOmittedContent(document, originals, omitted, kept)
}

/** What a combined or shortened document may keep besides its pages. */
private val CATALOG_KEYS = setOf("Type", "Pages", "AcroForm", "Outlines", "Lang", "Version", "ViewerPreferences", "OCProperties")

private fun dropOmittedContent(
    document: PDDocument,
    originals: List<COSDictionary>,
    omitted: List<COSDictionary>,
    kept: Set<COSDictionary>,
) {
    val catalog = document.documentCatalog.cosObject
    val gone = identitySet<COSDictionary>().apply { addAll(omitted) }
    keepOnlyCatalogEntries(catalog)

    fun prune(bookmarks: List<Bookmark>): List<Bookmark> = bookmarks.filter { bookmark ->
        bookmark.children = prune(bookmark.children)
        val target = targetPage(bookmark.item)
        if (target != null && target in gone) {
            bookmark.item.removeItem(COSName.DEST)
            bookmark.item.removeItem(COSName.A)
            bookmark.children.isNotEmpty()
        } else {
            target != null || bookmark.children.isNotEmpty() || bookmark.item.containsKey(COSName.A)
        }
    }
    writeBookmarks(document, prune(readBookmarks(document)))

    val widgets = identitySet<COSDictionary>()
    for (page in originals) if (page in kept) {
        (page.getDictionaryObject(COSName.ANNOTS) as? COSArray)?.forEach { (resolved(it) as? COSDictionary)?.let(widgets::add) }
    }
    dropFieldsWithout(widgets, catalog)

    // A button action or a link can still lead to a page that was left out, and would carry it along.
    val pageSet = identitySet<COSDictionary>().apply { addAll(originals) }
    for (item in reachableDictionaries(document.document.trailer)) {
        if (item in gone || (item.getCOSName(COSName.TYPE) == COSName.PAGE && item !in pageSet && !isInTree(item, catalog))) item.clear()
    }
}

private fun isInTree(page: COSDictionary, catalog: COSDictionary) =
    page.getDictionaryObject(COSName.PARENT) === catalog.getDictionaryObject(COSName.PAGES)

internal fun keepOnlyCatalogEntries(catalog: COSDictionary) {
    for (key in catalog.keySet().toList()) if (key.name !in CATALOG_KEYS) catalog.removeItem(key)
    // The structure tree is gone, so nothing may point into it.
    for (item in reachableDictionaries(catalog)) {
        item.removeItem(COSName.STRUCT_PARENTS)
        item.removeItem(COSName.STRUCT_PARENT)
    }
}

/** Removes form fields that have no widget among [widgets]. */
private fun dropFieldsWithout(widgets: Set<COSDictionary>, catalog: COSDictionary) {
    val form = catalog.getDictionaryObject(COSName.ACRO_FORM) as? COSDictionary ?: return
    val seen = identitySet<COSDictionary>()

    fun keep(field: COSDictionary): Boolean {
        if (!seen.add(field)) return false
        val kids = field.getDictionaryObject(COSName.KIDS) as? COSArray
        val left = kids?.mapNotNull { resolved(it) as? COSDictionary }?.filter(::keep).orEmpty()
        if (left.isNotEmpty()) {
            field.setItem(COSName.KIDS, COSArray().apply { left.forEach(::add) })
            return true
        }
        if (field in widgets) return true
        field.clear()
        return false
    }
    val fields = (form.getDictionaryObject(COSName.FIELDS) as? COSArray)?.mapNotNull { resolved(it) as? COSDictionary }?.filter(::keep).orEmpty()
    if (fields.isEmpty()) {
        catalog.removeItem(COSName.ACRO_FORM)
        return
    }
    form.setItem(COSName.FIELDS, COSArray().apply { fields.forEach(::add) })
    // XFA describes the source document as a whole, so it no longer matches.
    form.removeItem(name("XFA"))
    (form.getDictionaryObject(name("CO")) as? COSArray)?.let { order ->
        val left = COSArray()
        order.forEach { item -> if ((resolved(item) as? COSDictionary)?.let { it.size() > 0 } == true) left.add(item) }
        form.setItem(name("CO"), left)
    }
}

internal fun newBookmark(title: String, page: COSDictionary, children: List<Bookmark>): Bookmark {
    val item = COSDictionary()
    item.setString(COSName.TITLE, title)
    item.setItem(COSName.DEST, COSArray().apply {
        add(page)
        add(name("Fit"))
    })
    return Bookmark(item, children)
}
