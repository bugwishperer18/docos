package io.github.bugwishperer18.docos.engine

/** Page lists that people type, such as "1-3, 5, 8-10". Pages are counted from 0 once parsed. */
object Ranges {
    private const val HELP = "Check the page count and use ranges like 1-3, 5, 8-10."

    /** Each part between commas, with its pages. */
    fun sections(text: String, total: Int): List<Pair<String, List<Int>>> {
        val sections = parts(text).map { part ->
            val (start, end) = bounds(part, total)
            if (end < start) throw UserError("Range $part runs backwards. $HELP")
            part.replace(" ", "") to (start - 1 until end).toList()
        }
        return sections.ifEmpty { throw UserError("Enter page ranges such as 1-3, 5, 8-10.") }
    }

    /** All pages in the order given. A range may run backwards. */
    fun sequence(text: String, total: Int): List<Int> {
        if (text.isBlank() || text.trim().equals("all", ignoreCase = true)) return (0 until total).toList()
        return parts(text).flatMap { part ->
            val (start, end) = bounds(part, total)
            if (end >= start) (start - 1 until end).toList() else (start - 1 downTo end - 1).toList()
        }
    }

    /** Pages that may be left empty. */
    fun optional(text: String, total: Int): List<Int> = if (text.isBlank()) emptyList() else sequence(text, total)

    /**
     * [text] with [page] added or taken out. Other ranges stay as they are, since each becomes a file of its own.
     * A page next to a range joins it.
     */
    fun toggle(text: String, total: Int, page: Int): String {
        val sections = try {
            sections(text, total).map { it.second }
        } catch (_: UserError) {
            emptyList()
        }
        val next = when {
            sections.any { page in it } -> sections.flatMap { section -> listOf(section.filter { it < page }, section.filter { it > page }).takeIf { page in section } ?: listOf(section) }
            sections.any { it.last() + 1 == page } -> sections.indexOfFirst { it.last() + 1 == page }.let { at -> sections.mapIndexed { index, it -> if (index == at) it + page else it } }
            sections.any { it.first() - 1 == page } -> sections.indexOfFirst { it.first() - 1 == page }.let { at -> sections.mapIndexed { index, it -> if (index == at) listOf(page) + it else it } }
            else -> (sections + listOf(listOf(page))).sortedBy { it.first() }
        }
        return next.filter { it.isNotEmpty() }.joinToString(", ", transform = ::describe)
    }

    /** The shortest text for a set of pages. */
    fun describe(pages: Collection<Int>): String {
        val runs = mutableListOf<IntRange>()
        for (page in pages.sorted()) {
            val last = runs.lastOrNull()
            if (last != null && last.last + 1 == page) runs[runs.lastIndex] = last.first..page else runs += page..page
        }
        return runs.joinToString(", ") { if (it.first == it.last) "${it.first + 1}" else "${it.first + 1}-${it.last + 1}" }
    }

    private fun parts(text: String) = text.split(',').map { it.trim() }.filter { it.isNotEmpty() }

    private fun bounds(part: String, total: Int): Pair<Int, Int> {
        val ends = part.split('-', '–', limit = 2).map { it.trim().toIntOrNull() ?: throw UserError("“$part” is not a page or a range. $HELP") }
        val start = ends.first()
        val end = ends.last()
        if (minOf(start, end) < 1 || maxOf(start, end) > total) {
            throw UserError(if (total == 1) "$part is outside this PDF, which has 1 page." else "$part is outside this PDF's $total pages. $HELP")
        }
        return start to end
    }
}
