package io.github.bugwishperer18.docos

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException
import io.github.bugwishperer18.docos.engine.*
import java.io.File
import java.util.zip.InflaterInputStream
import java.util.zip.ZipFile
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

private const val NEPALI = "नेपाली कागजात"

/** Runs every tool on real files and reads the results back. */
@RunWith(AndroidJUnit4::class)
class EngineTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val work = Workspace(File(app.cacheDir, "test-${System.nanoTime()}"))
    private val fonts = Fonts(app.assets)

    @After
    fun tidy() {
        work.folder.deleteRecursively()
    }

    private fun fixture(name: String): File = work.newFile("pdf").apply {
        instrumentation.context.assets.open("$name.pdf").use { input -> outputStream().use(input::copyTo) }
    }

    private fun texts(file: File) = PageReader(file).use { reader -> (0 until reader.pageCount).map(reader::text) }

    private fun draw(file: File, page: Int = 0) = PageReader(file).use { it.draw(page, 1f) }

    private fun darkShare(bitmap: Bitmap, left: Int, top: Int, right: Int, bottom: Int): Float {
        var dark = 0
        for (y in top until bottom) for (x in left until right) if (Color.red(bitmap.getPixel(x, y)) < 128) dark++
        return dark.toFloat() / ((right - left) * (bottom - top))
    }

    /** The whole file with its compressed parts unpacked, to look for things that should be gone. */
    private fun contents(file: File): String {
        val bytes = file.readBytes()
        val raw = String(bytes, Charsets.ISO_8859_1)
        val text = StringBuilder(raw)
        var at = raw.indexOf("stream")
        while (at >= 0) {
            var start = at + 6
            if (start < bytes.size && bytes[start] == '\r'.code.toByte()) start++
            if (start < bytes.size && bytes[start] == '\n'.code.toByte()) start++
            try {
                text.append(String(InflaterInputStream(bytes.inputStream(start, bytes.size - start)).readBytes(), Charsets.ISO_8859_1))
            } catch (_: Exception) {
                // Not a compressed stream.
            }
            at = raw.indexOf("stream", at + 6)
        }
        return text.toString()
    }

    // Opening

    @Test
    fun passwordsAreAskedForAndChecked() {
        for (name in listOf("encrypted", "encrypted-rc4", "owner-only")) {
            val file = fixture(name)
            assertThrows(name, PasswordError::class.java) { work.accept(file, "") }
            assertThrows(name, PasswordError::class.java) { work.accept(file, "wrong") }
            val open = work.accept(file, "open-sesame")
            PDDocument.load(open).use { assertFalse(name, it.isEncrypted) }
            assertTrue(name, texts(open)[0].contains("PAGE1"))
        }
    }

    @Test
    fun damagedAndForeignFilesAreRefused() {
        assertThrows(UserError::class.java) { work.accept(fixture("damaged"), "") }
        assertThrows(UserError::class.java) { work.accept(work.newFile("pdf").apply { writeText("hello") }, "") }
        assertThrows(UserError::class.java) { work.accept(work.newFile("pdf").apply { createNewFile() }, "") }
    }

    @Test
    fun rangesAreReadAsTyped() {
        assertEquals(listOf(0, 1, 2, 4), Ranges.sequence("1-3, 5", 5))
        assertEquals(listOf(2, 1, 0), Ranges.sequence("3-1", 5))
        assertEquals(5, Ranges.sequence("all", 5).size)
        assertEquals("1-3, 5", Ranges.describe(setOf(4, 0, 2, 1)))
        for (bad in listOf("0", "6", "x", "2-9")) assertThrows(bad, UserError::class.java) { Ranges.sequence(bad, 5) }
    }

    // Pages

    @Test
    fun joinKeepsOrderFormsAndBookmarks() {
        val joined = work.join(listOf(fixture("text"), fixture("form"), fixture("form"), fixture("other")))
        val text = texts(joined)
        assertEquals(11, text.size)
        assertTrue(text[0].contains("PAGE1"))
        assertTrue(text[9].contains("OTHER1"))
        PDDocument.load(joined).use { document ->
            assertEquals(7, document.documentCatalog.documentOutline.children().count())
            val names = document.documentCatalog.acroForm.fieldTree.map { it.fullyQualifiedName }
            assertEquals(4, names.size)
            assertEquals("Two files with one field name must not share its value", 4, names.toSet().size)
            val last = document.documentCatalog.documentOutline.children().last()
            assertEquals(10, document.pages.indexOf(last.findDestinationPage(document)))
        }
    }

    @Test
    fun arrangeReordersRepeatsTurnsAndForgetsTheRest() {
        val file = work.arrange(fixture("text"), listOf(PageTurn(4), PageTurn(0, 90), PageTurn(0)))
        val text = texts(file)
        assertEquals(3, text.size)
        assertTrue(text[0].contains("PAGE5") && text[1].contains("PAGE1") && text[2].contains("PAGE1"))
        PDDocument.load(file).use { assertEquals(listOf(0, 90, 0), it.pages.map { page -> page.rotation }) }
        val everything = contents(file)
        for (gone in listOf("PAGE2", "PAGE3", "PAGE4", "PAGE 2", "PAGE 3")) assertFalse(gone, everything.contains(gone))
        assertThrows(UserError::class.java) { work.arrange(fixture("text"), emptyList()) }
    }

    @Test
    fun leftOutFormPagesLeaveNothingBehind() {
        val file = work.arrange(fixture("form"), listOf(PageTurn(1)))
        PDDocument.load(file).use { document ->
            assertEquals(listOf("full_name_2"), document.documentCatalog.acroForm.fieldTree.map { it.fullyQualifiedName })
        }
        val calculated = work.arrange(fixture("calculated"), listOf(PageTurn(0)))
        assertFalse(contents(calculated).contains("full_name_2"))
    }

    @Test
    fun splitMakesOneFileForEachRange() {
        val parts = work.split(fixture("text"), "1-2, 5")
        assertEquals(listOf("1-2", "5"), parts.map { it.first })
        assertEquals(2, texts(parts[0].second).size)
        assertTrue(texts(parts[1].second).single().contains("PAGE5"))
    }

    @Test
    fun rotateAddsToTheTurnAlreadyThere() {
        val file = work.rotate(fixture("rotated90"), "all", 270)
        PDDocument.load(file).use { assertEquals(0, it.getPage(0).rotation) }
    }

    @Test
    fun cropFollowsThePageAsSeen() {
        for (name in listOf("text", "rotated90", "shifted270")) {
            val source = fixture(name)
            val (width, height) = PageReader(source).use { it.size(0) }
            val file = work.crop(source, "1", Margins(10f, 20f, 30f, 40f))
            val before = draw(source)
            val after = draw(file)
            assertEquals(name, width - 40f, after.width.toFloat(), 1f)
            assertEquals(name, height - 60f, after.height.toFloat(), 1f)
            assertTrue(name, before.width > after.width)
        }
        assertThrows(UserError::class.java) { work.crop(fixture("text"), "all", Margins(400f, 0f, 300f, 0f)) }
        assertThrows(UserError::class.java) { work.crop(fixture("text"), "all", Margins(0f, 0f, 0f, 0f)) }
    }

    @Test
    fun bundleHasContentsHeadersAndNestedBookmarks() {
        val file = work.bundle(
            listOf(BundleItem(fixture("text"), "Annex A"), BundleItem(fixture("rotated90"), NEPALI), BundleItem(fixture("shifted270"), "Long ".repeat(80))),
            contents = true, headerSize = 9f, fonts = fonts,
        )
        val text = texts(file)
        assertEquals(8, text.size)
        assertTrue(text[0], text[0].contains("Table of Contents") && text[0].contains("Annex A"))
        assertTrue(text[2], text[2].contains("Annex A (Page 2 of 5)"))
        assertTrue(text[1].contains("PAGE1"))
        PDDocument.load(file).use { document ->
            val top = document.documentCatalog.documentOutline.children().toList()
            assertEquals(3, top.size)
            assertEquals(NEPALI, top[1].title)
            assertEquals(6, document.pages.indexOf(top[1].findDestinationPage(document)))
            assertEquals(5, top[0].children().count())
        }
        // The header is in the corner that a reader sees as top right, also on a turned page.
        for (page in 6..7) {
            val drawn = draw(file, page)
            assertTrue("page $page", darkShare(drawn, drawn.width - 90, 10, drawn.width - 18, 26) > 0.03f)
        }
    }

    // Details

    @Test
    fun detailsAreReadAndReplaced() {
        assertEquals("Private title", work.readDetails(fixture("text")).title)
        val file = work.writeDetails(fixture("text"), Details(title = NEPALI, author = "Sita"))
        assertEquals(Details(title = NEPALI, author = "Sita"), work.readDetails(file))
        assertFalse(contents(file).contains("Private title"))
    }

    @Test
    fun cleanRemovesWhatAReaderDoesNotSee() {
        val file = work.clean(fixture("loaded"), removeAnnotations = false)
        val left = contents(file)
        for (secret in listOf("SCRIPT-SECRET", "ATTACHMENT-SECRET", "PINNED-SECRET", "PAGE-FILE-SECRET", "AUTHOR-SECRET", "Private title")) assertFalse(secret, left.contains(secret))
        assertTrue(left.contains("COMMENT-SECRET"))
        assertFalse(contents(work.clean(fixture("loaded"), removeAnnotations = true)).contains("COMMENT-SECRET"))
        assertTrue(texts(file)[0].contains("PAGE1"))
    }

    // Drawing on pages

    @Test
    fun numbersAreTextInTheRightPlace() {
        val file = work.numberPages(fixture("text"), NumberStyle(start = 7, includeTotal = true), fonts)
        assertTrue(texts(file)[1].contains("Page 8 of 11"))
        val drawn = draw(work.numberPages(fixture("rotated90"), NumberStyle(), fonts))
        assertTrue(darkShare(drawn, drawn.width / 2 - 20, drawn.height - 52, drawn.width / 2 + 20, drawn.height - 30) > 0.03f)
    }

    @Test
    fun stampsLandWhereThePreviewShowsThem() {
        val signature = DrawnSignature(listOf(listOf(0.1f to 0.05f, 0.9f to 0.4f)), 0.4f, 1f, Position(Place.TopLeft, x = 0.5f, y = 0.5f))
        for (drawing in listOf(
            TextStamp(NEPALI, fonts, 42f, 1f, 0f, Position(Place.Center)),
            TypedSignature("सीता Sita", fonts, 0.4f, 1f, Position(Place.BottomRight)),
            signature,
        )) for (name in listOf("text", "rotated90", "shifted270")) {
            val file = work.stamp(fixture(name), drawing, null)
            val drawn = draw(file)
            val box = drawing.box(drawn.width.toFloat(), drawn.height.toFloat())
            val share = darkShare(drawn, box.left.toInt(), box.top.toInt(), box.right.toInt(), box.bottom.toInt())
            assertTrue("$name ${drawing.javaClass.simpleName} $share", share > 0.01f)
        }
        val one = work.stamp(fixture("text"), TextStamp("DRAFT", fonts, 42f, 0.3f, 30f, Position(Place.Center)), 2)
        assertEquals(listOf(false, false, true, false, false), texts(one).map { it.contains("DRAFT") })
        assertThrows(UserError::class.java) { TextStamp(" ", fonts, 42f, 1f, 0f, Position(Place.Center)) }
    }

    // Protecting

    @Test
    fun lockNeedsThePasswordAfterwards() {
        val file = work.lock(fixture("text"), "correct horse", "correct horse")
        assertThrows(InvalidPasswordException::class.java) { PDDocument.load(file) }
        PDDocument.load(file, "correct horse").use { assertEquals(5, it.numberOfPages); assertEquals(256, it.encryption.length) }
        assertFalse(contents(file).contains("Private title"))
        assertThrows(UserError::class.java) { work.lock(fixture("text"), "short", "short") }
        assertThrows(UserError::class.java) { work.lock(fixture("text"), "correct horse", "correct house") }
    }

    @Test
    fun redactionRemovesTheText() {
        val file = work.redact(fixture("text"), listOf(Box(0, 0.05f, 0.05f, 0.5f, 0.2f)))
        assertEquals(5, texts(file).size)
        assertTrue(texts(file).all { it.isEmpty() })
        val everything = contents(file)
        for (gone in listOf("PAGE1", "PAGE 1", "Private title", "Helvetica")) assertFalse(gone, everything.contains(gone))
        val drawn = draw(file)
        assertEquals(1f, darkShare(drawn, (drawn.width * 0.06).toInt(), (drawn.height * 0.06).toInt(), (drawn.width * 0.49).toInt(), (drawn.height * 0.19).toInt()), 0f)
        assertTrue("Page 2 keeps its text as a picture", darkShare(draw(file, 1), 70, 80, 130, 95) > 0.03f)
        assertThrows(UserError::class.java) { work.redact(fixture("text"), emptyList()) }
    }

    @Test
    fun flattenKeepsFormValues() {
        val before = draw(fixture("form"))
        val after = draw(work.rasterize(fixture("form"), 2f, 85))
        assertTrue(darkShare(before, 72, 162, 200, 192) > 0.02f)
        assertTrue(darkShare(after, 72, 162, 200, 192) > 0.02f)
    }

    // Sizes and formats

    private fun photo(width: Int, height: Int): Bitmap {
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val random = java.util.Random(1)
        val row = IntArray(width)
        for (y in 0 until height) {
            for (x in 0 until width) row[x] = Color.rgb((x * 255 / width + random.nextInt(24)).coerceAtMost(255), y * 255 / height, 120 + random.nextInt(24))
            bitmap.setPixels(row, 0, width, 0, y, width, 1)
        }
        return bitmap
    }

    private fun photoFile(width: Int, height: Int) =
        work.newFile("png").apply { outputStream().use { photo(width, height).compress(Bitmap.CompressFormat.PNG, 100, it) } }

    @Test
    fun picturesBecomePagesNearTheTarget() {
        val pictures = listOf(Picture(photoFile(1200, 800)), Picture(photoFile(800, 1200), turns = 1), Picture(photoFile(500, 900)))
        val free = work.picturesToPdf(pictures, PaperSize.A4, null)
        PageReader(free).use { reader ->
            assertEquals(3, reader.pageCount)
            assertEquals(listOf(true, true, false), (0..2).map { reader.size(it).let { (width, height) -> width > height } })
        }
        val small = work.picturesToPdf(pictures, PaperSize.Picture, 60 * 1024)
        assertTrue("${small.length()}", small.length() <= 60 * 1024)
        assertThrows(UserError::class.java) { work.picturesToPdf(listOf(Picture(fixture("text"))), PaperSize.A4, null) }
    }

    @Test
    fun compressMakesPhotosLighterAndKeepsText() {
        val photos = work.picturesToPdf(listOf(Picture(photoFile(2400, 1800))), PaperSize.A4, null)
        val source = work.join(listOf(fixture("text"), photos))
        val sharp = work.compress(source, Compression.KeepText)
        assertTrue("${sharp.length()} of ${source.length()}", sharp.length() < source.length() * 0.9)
        assertTrue(texts(sharp)[0].contains("PAGE1"))
        assertTrue(work.compress(source, Compression.Smallest).length() < sharp.length())
        val before = draw(source, 5).getPixel(300, 400)
        val after = draw(sharp, 5).getPixel(300, 400)
        assertEquals(Color.red(before).toFloat(), Color.red(after).toFloat(), 30f)
        assertTrue(work.compress(fixture("text"), Compression.Balanced).length() <= fixture("text").length())
    }

    @Test
    fun pagesAndStoredPicturesCanBeSaved() {
        val pages = work.pagesToJpg(fixture("text"), 2f, 88)
        assertEquals("page-5.jpg", pages.last().first)
        assertEquals(1224, loadPicture(pages[0].second).width)
        assertEquals(1, work.embeddedPictures(fixture("scan")).files.size)
        assertThrows(UserError::class.java) { work.embeddedPictures(fixture("text")) }
    }

    @Test
    fun textIsExtracted() {
        val text = work.extractText(fixture("text"), true).readText()
        assertTrue(text.startsWith("--- Page 1 ---\nPAGE1"))
        assertThrows(UserError::class.java) { work.extractText(fixture("scan"), true) }
    }

    // Forms

    @Test
    fun formsAreFilledInEnglishAndNepali() {
        val source = fixture("fields")
        val fields = work.readForm(source).associateBy { it.name }
        assertEquals(setOf("full_name", "address", "agree", "district", "size"), fields.keys)
        assertEquals(listOf("Kaski", "Lalitpur", "Morang"), fields.getValue("district").options.map { it.label })
        val values = mapOf("full_name" to NEPALI, "address" to "Ward 5\nPokhara", "agree" to "Yes", "district" to "Morang", "size" to "large")
        val file = work.fillForm(source, values, fonts)
        assertEquals(values, work.readForm(file).associate { it.name to it.value.replace("\r", "\n") })
        val drawn = draw(file)
        assertTrue("Nepali is drawn", darkShare(drawn, 72, 122, 180, 152) > 0.02f)
        assertTrue("English is drawn", darkShare(drawn, 72, 172, 180, 252) > 0.005f)
        assertThrows(UserError::class.java) { work.fillForm(source, emptyMap(), fonts) }
        assertThrows(UserError::class.java) { work.readForm(fixture("text")) }
    }

    @Test
    fun aTurnedFormKeepsItsCodesAndDrawsUpright() {
        val source = fixture("turned-fields")
        val district = work.readForm(source).first { it.name == "district" }
        assertEquals("KA", district.value)
        assertEquals(listOf(Option("KA", "Kaski"), Option("LA", "Lalitpur"), Option("MO", "Morang")), district.options)
        val file = work.fillForm(source, mapOf("district" to "MO", "address" to NEPALI), fonts)
        assertEquals("MO", work.readForm(file).first { it.name == "district" }.value)
        PDDocument.load(file).use { document ->
            val widget = document.documentCatalog.acroForm.getField("address").widgets.single()
            val box = widget.normalAppearanceStream.bBox
            assertTrue("The drawing lies along the turned field", box.height > box.width)
        }
        // A reader sees the field 540 points from the left and 72 from the top, 80 wide and 300 high.
        val drawn = draw(file)
        val ink = android.graphics.Rect()
        for (y in 74 until 370) for (x in 542 until 618) if (Color.red(drawn.getPixel(x, y)) < 100) ink.union(x, y)
        assertTrue("$ink", ink.width() > ink.height() && ink.left < 552 && ink.top < 90 && ink.bottom < 115)
    }

    @Test
    fun tappedPagesChangeOnlyTheirOwnRange() {
        assertEquals("1-3, 4-6, 8", Ranges.toggle("1-3, 4-6", 10, 7))
        assertEquals("1, 3, 4-6", Ranges.toggle("1-3, 4-6", 10, 1))
        assertEquals("1-2", Ranges.toggle("1", 10, 1))
        assertEquals("4-6", Ranges.toggle("5-6", 10, 3))
        assertEquals("", Ranges.toggle("2", 10, 1))
        assertEquals("3", Ranges.toggle("not pages", 10, 2))
    }

    @Test
    fun longNepaliNamesFitAndroid() {
        val name = safeName("नेपाली कागजात ".repeat(20), "document")
        assertTrue(name.toByteArray().size in 150..200)
        File(work.folder, "$name.pdf").createNewFile()
        assertEquals("a b", safeName(" a/b. ", "document"))
        assertEquals("document", safeName("///", "document"))
    }

    // Scans

    private fun page(vararg lines: String): Bitmap {
        val bitmap = Bitmap.createBitmap(1240, 1754, Bitmap.Config.ARGB_8888)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 48f; typeface = fonts.regular }
        Canvas(bitmap).apply {
            drawColor(Color.WHITE)
            lines.forEachIndexed { index, line -> drawText(line, 120f, 260f + index * 110f, paint) }
        }
        return bitmap
    }

    private fun scan(vararg pages: Bitmap): File = work.picturesToPdf(
        pages.map { bitmap -> Picture(work.newFile("png").apply { outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) } }) },
        PaperSize.A4, null,
    )

    @Test
    fun ocrReadsEnglishAndNepaliOverTheRightWords() {
        val recognizer = Recognizer(app.assets, File(app.cacheDir, "test-tessdata"))
        val source = work.join(listOf(scan(page("The umbrella was found on Tuesday", "नेपाल सरकार", "काठमाडौं महानगरपालिका")), fixture("text")))
        val result = recognizer.recognize(work, source, OcrOptions(Language.Both))
        assertEquals(listOf(0), result.read)
        assertEquals(listOf(1, 2, 3, 4, 5), result.skipped)
        val text = texts(result.file)[0]
        assertTrue(text, text.contains("umbrella") && text.contains("Tuesday"))
        assertTrue(text, text.contains("नेपाल") && text.contains("सरकार"))
        assertTrue(texts(result.file)[1].contains("PAGE1"))
        // The page looks the same, so the added text is invisible.
        val before = draw(source)
        val after = draw(result.file)
        assertEquals(darkShare(before, 0, 0, before.width, before.height), darkShare(after, 0, 0, after.width, after.height), 0.001f)
    }

    @Test
    fun ocrSaysWhenAPageIsEmptyAndStraightensASlantedOne() {
        val recognizer = Recognizer(app.assets, File(app.cacheDir, "test-tessdata"))
        val lines = Array(10) { "The umbrella was found on the number four bus" }
        val slanted = Bitmap.createBitmap(1240, 1754, Bitmap.Config.ARGB_8888)
        Canvas(slanted).apply { drawColor(Color.WHITE); rotate(3f, 620f, 877f); drawBitmap(page(*lines), 0f, 0f, null) }
        val blank = page()
        val result = recognizer.recognize(work, scan(blank, slanted), OcrOptions(straighten = true))
        assertEquals(listOf(0), result.empty)
        assertTrue(texts(result.file)[1].contains("umbrella"))
        // Level lines leave white rows between them.
        val drawn = draw(result.file, 1)
        val rows = (100 until 500).count { y -> darkShare(drawn, 60, y, drawn.width - 60, y + 1) == 0f }
        assertTrue("$rows", rows > 100)
    }

    @Test
    fun paperIsFoundAndStraightened() {
        val photo = Bitmap.createBitmap(1200, 1600, Bitmap.Config.ARGB_8888)
        val sheet = Path().apply { moveTo(200f, 220f); lineTo(1000f, 300f); lineTo(1080f, 1400f); lineTo(140f, 1330f); close() }
        Canvas(photo).apply {
            drawColor(Color.rgb(70, 50, 40))
            drawPath(sheet, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.rgb(225, 222, 210) })
        }
        val corners = findPaper(photo)
        assertNotNull(corners)
        assertEquals(200f / 1200, corners!!.topLeft.x, 0.02f)
        assertEquals(1400f / 1600, corners.bottomRight.y, 0.02f)
        val flat = straighten(photo, corners)
        assertTrue(Color.red(flat.getPixel(20, 20)) > 180 && Color.red(flat.getPixel(flat.width - 20, flat.height - 20)) > 180)
        assertNull(findPaper(Bitmap.createBitmap(400, 400, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.GRAY) }))
        assertEquals(Corners.Whole, Corners.Whole.turned().turned().turned().turned())
        val clean = prepare(Picture(work.newFile("png").apply { outputStream().use { photo.compress(Bitmap.CompressFormat.PNG, 100, it) } }, corners = corners, look = Look.BlackWhite))
        assertEquals(Color.WHITE, clean.getPixel(clean.width / 2, clean.height / 2))
    }

    // Many files

    @Test
    fun batchReportsAFailureAndGoesOn() {
        val files = listOf(Output("good.pdf", fixture("text")), Output("=bad.pdf", fixture("damaged")), Output("good.pdf", fixture("other")), Output("odd.pdf", fixture("other")))
        val result = work.batch(files, Progress.None) {
            if (it.name == "odd.pdf") throw ClassCastException("PdfBox met something it did not expect")
            listOf(Output("${baseName(it.name)}-turned.pdf", work.rotate(it.file, "all", 90)))
        }
        assertEquals(listOf("good-turned.pdf", "good-turned-2.pdf", "docos-batch-report.csv"), result.outputs.map { it.name })
        assertEquals(listOf("=bad.pdf", "odd.pdf"), result.failures.map { it.first })
        assertTrue(result.outputs.last().file.readText().contains("\"'=bad.pdf\""))
        ZipFile(work.zip(result.outputs)).use { assertEquals(3, it.size()) }
    }

    @Test
    fun aJobCanBeStopped() {
        class Stop : RuntimeException()
        assertThrows(Stop::class.java) { work.rasterize(fixture("text"), 1f, 80) { done, _ -> if (done == 2) throw Stop() } }
    }
}
