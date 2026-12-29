package io.github.bugwishperer18.docos

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.net.Uri
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasScrollToKeyAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.v2.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTouchInput
import androidx.core.content.FileProvider
import androidx.lifecycle.ViewModelProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.tom_roush.pdfbox.pdmodel.PDDocument
import io.github.bugwishperer18.docos.engine.PageReader
import io.github.bugwishperer18.docos.engine.PaperSize
import io.github.bugwishperer18.docos.engine.Picture
import io.github.bugwishperer18.docos.engine.Workspace
import io.github.bugwishperer18.docos.engine.picturesToPdf
import java.io.File
import java.util.zip.ZipFile
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Uses every tool through its screen, from an added file to the saved one.
 * Pictures of the screens and the saved files stay in Android/data/<app>/files/screens for a look by eye.
 */
@RunWith(AndroidJUnit4::class)
class ScreenTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val model get() = ViewModelProvider(compose.activity)[DocosModel::class.java]
    private val kept get() = File(app.getExternalFilesDir(null), "screens").apply { mkdirs() }

    @Before
    fun wake() = instrumentation.runOnMainSync { compose.activity.setTurnScreenOn(true) }

    // Steps a person takes

    private fun open(tool: Tool) {
        compose.onNode(hasScrollToKeyAction()).performScrollToNode(hasText(tool.label))
        compose.onNodeWithText(tool.label).performClick()
        compose.onNodeWithText(tool.heading).assertIsDisplayed()
    }

    private fun shared(name: String) = File(File(app.cacheDir, "share/test-${System.nanoTime()}").apply { mkdirs() }, name)

    private fun uri(file: File): Uri = FileProvider.getUriForFile(app, "${app.packageName}.files", file)

    private fun fixture(name: String): Uri {
        val file = shared("$name.pdf")
        instrumentation.context.assets.open("$name.pdf").use { input -> file.outputStream().use(input::copyTo) }
        return uri(file)
    }

    private fun photo(file: File = shared("photo.jpg")): File {
        val bitmap = Bitmap.createBitmap(1800, 2400, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)
        canvas.scale(2f, 2f)
        canvas.drawColor(Color.rgb(70, 60, 50))
        canvas.drawPath(Path().apply {
            moveTo(150f, 130f)
            lineTo(760f, 170f)
            lineTo(790f, 1050f)
            lineTo(110f, 1010f)
            close()
        }, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.rgb(225, 220, 205) })
        val ink = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK; textSize = 60f }
        canvas.drawText("Receipt number 4821", 180f, 400f, ink)
        canvas.drawText("Paid in full", 180f, 520f, ink)
        file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 92, it) }
        return file
    }

    private fun add(vararg uris: Uri) {
        instrumentation.runOnMainSync { model.add(uris.toList()) }
        settle()
    }

    private fun settle() {
        compose.waitUntil(60_000) { model.loading == 0 && model.working == null }
        compose.waitForIdle()
    }

    private fun find(text: String): SemanticsNodeInteraction {
        compose.onNode(hasScrollToKeyAction()).performScrollToKey("settings")
        return compose.onNodeWithText(text).performScrollTo()
    }

    private fun type(label: String, text: String) = compose.onNode(hasText(label) and hasSetTextAction()).performScrollTo().performTextReplacement(text)

    private fun press(description: String) = compose.onNodeWithContentDescription(description).performClick()

    private fun start(tool: Tool, seconds: Int = 60) {
        compose.onNode(hasText(tool.action) and hasClickAction()).performClick()
        compose.waitUntil(seconds * 1000L) { model.working == null }
        compose.waitForIdle()
    }

    /** Saves the result the way the button does, and returns the saved file. */
    private fun save(): File {
        assertNull(model.problem)
        val target = File(kept, model.finalName)
        target.delete()
        val between = shared(model.finalName).apply { createNewFile() }
        instrumentation.runOnMainSync { model.save(uri(between)) }
        settle()
        assertNull(model.problem)
        compose.onNodeWithText("Saved").assertIsDisplayed()
        return between.copyTo(target)
    }

    private fun finish(tool: Tool, seconds: Int = 60): File {
        picture(tool.name.lowercase())
        start(tool, seconds)
        return save()
    }

    /** Draws the window without the graphics chip, which the test phone does not have. */
    private fun picture(name: String) {
        compose.waitForIdle()
        Thread.sleep(300)
        instrumentation.runOnMainSync {
            val view = compose.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            File(kept, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 90, it) }
        }
    }

    private fun texts(file: File) = PageReader(file).use { reader -> (0 until reader.pageCount).map { reader.text(it).trim() } }

    private fun pages(vararg numbers: Int) = numbers.map { "PAGE$it" }

    // Tests, one for each tool

    @Test
    fun homeFindsTools() {
        picture("home")
        compose.onNode(hasSetTextAction()).performTextReplacement("merge")
        compose.onNodeWithText("Join").assertIsDisplayed()
        compose.onNodeWithText("Orderly").assertIsDisplayed()
        assertEquals(0, compose.onAllNodesWithText("Split").fetchSemanticsNodes().size)
        compose.onNode(hasSetTextAction()).performTextReplacement("zzz")
        compose.onNodeWithText("No tool by that name", substring = true).assertIsDisplayed()
    }

    @Test
    fun licensesAreInTheApp() {
        compose.onNode(hasScrollToKeyAction()).performScrollToNode(hasText("Licenses"))
        picture("home-end")
        compose.onNodeWithText("Licenses").performClick()
        compose.onNodeWithText("GNU Affero General Public License", substring = true).assertIsDisplayed()
        press("Back to all tools")
        compose.onNodeWithText("Pick a job for your PDF").assertIsDisplayed()
    }

    @Test
    fun aPdfFromAnotherAppWaitsForATool() {
        val file = fixture("text")
        instrumentation.runOnMainSync { model.receive(Intent(Intent.ACTION_VIEW).setDataAndType(file, "application/pdf")) }
        compose.onNodeWithText("1 PDF is ready", substring = true).assertIsDisplayed()
        picture("home-waiting")
        open(Tool.Split)
        settle()
        assertEquals(5, model.docs.single().pages)
    }

    @Test
    fun join() {
        open(Tool.Join)
        picture("join-empty")
        add(fixture("text"), fixture("other"))
        press("Move other.pdf up")
        assertEquals(listOf("OTHER1", "OTHER2") + pages(1, 2, 3, 4, 5), texts(finish(Tool.Join)))
        picture("join-result")
    }

    @Test
    fun split() {
        open(Tool.Split)
        add(fixture("text"))
        compose.onNodeWithContentDescription("Page 2").performClick()
        compose.onNodeWithContentDescription("Page 4").performClick()
        assertEquals("1-2, 4", model.settings.ranges)
        ZipFile(finish(Tool.Split)).use { zip -> assertEquals(listOf("text-1-2.pdf", "text-4.pdf"), zip.entries().toList().map { it.name }) }
    }

    @Test
    fun organize() {
        open(Tool.Organize)
        add(fixture("text"))
        fun tap(page: Int, place: Int) = compose.onNodeWithContentDescription("Page $page, in place $place").performClick()
        tap(1, 1)
        press("Remove this page")
        tap(3, 2)
        press("Move earlier")
        press("Turn")
        press("Copy this page")
        val saved = finish(Tool.Organize)
        assertEquals(pages(3, 3, 2, 4, 5), texts(saved))
        PDDocument.load(saved).use { assertEquals(90, it.getPage(0).rotation) }
    }

    @Test
    fun organizeByDragging() {
        open(Tool.Organize)
        add(fixture("text"))
        val target = compose.onNodeWithContentDescription("Page 3, in place 3").fetchSemanticsNode().boundsInRoot.center
        val tile = compose.onNodeWithContentDescription("Page 1, in place 1").fetchSemanticsNode().boundsInRoot.center
        compose.onNode(hasScrollToKeyAction()).performTouchInput {
            val origin = compose.onNode(hasScrollToKeyAction()).fetchSemanticsNode().boundsInRoot.topLeft
            down(tile - origin)
            advanceEventTime(800)
            repeat(10) { step -> moveTo(tile - origin + (target - tile) * ((step + 1) / 10f), 50) }
            up()
        }
        compose.waitForIdle()
        assertEquals(listOf(1, 2, 0, 3, 4), model.cells.map { it.index })
    }

    @Test
    fun rotate() {
        open(Tool.Rotate)
        add(fixture("text"))
        compose.onNodeWithContentDescription("Page 2").performClick()
        val saved = finish(Tool.Rotate)
        PDDocument.load(saved).use { document -> assertEquals(listOf(0, 90, 0, 0, 0), document.pages.map { it.rotation }) }
    }

    @Test
    fun crop() {
        open(Tool.Crop)
        add(fixture("text"))
        compose.onNodeWithContentDescription("Drag the edges", substring = true).performScrollTo().performTouchInput {
            val scale = width / 612f
            down(Offset(18f * scale, 300f * scale))
            moveBy(Offset(30f * scale, 0f))
            moveBy(Offset(60f * scale, 0f))
            up()
        }
        assertTrue(model.settings.margins.left in 60f..110f)
        assertEquals(18f, model.settings.margins.right, 0.1f)
        val saved = finish(Tool.Crop)
        PDDocument.load(saved).use { assertTrue(it.getPage(0).cropBox.width in 484f..534f) }
    }

    @Test
    fun number() {
        open(Tool.Number)
        add(fixture("text"))
        find("Show the total, as in 1 of 5").performClick()
        assertTrue("Page 5 of 5" in texts(finish(Tool.Number)).last())
    }

    @Test
    fun orderly() {
        open(Tool.Orderly)
        add(fixture("text"), fixture("other"))
        compose.onNode(hasText("text") and hasSetTextAction()).performScrollTo().performTextReplacement("Annexure A नेपाली")
        val saved = texts(finish(Tool.Orderly))
        assertEquals(8, saved.size)
        assertTrue(saved[0], "Annexure A" in saved[0])
        assertTrue(saved[1], "Annexure A" in saved[1])
    }

    @Test
    fun imagesToPdf() {
        open(Tool.Images)
        add(uri(photo()), uri(photo(shared("second.jpg"))))
        assertEquals(2, PageReader(finish(Tool.Images)).use { it.pageCount })
    }

    @Test
    fun scan() {
        open(Tool.Scan)
        picture("scan-empty")
        instrumentation.runOnMainSync { model.addPhoto(photo(File(app.cacheDir, "share/photo.jpg"))) }
        settle()
        compose.onNodeWithContentDescription("Picture 1").performClick()
        press("Edit this picture")
        compose.waitUntil(20_000) { compose.onAllNodesWithText("Find the paper").fetchSemanticsNodes().isNotEmpty() }
        compose.onNodeWithText("Black and white").performClick()
        Thread.sleep(1500)
        picture("scan-edit")
        compose.onNodeWithText("Use these changes").performClick()
        settle()
        find("Make the text searchable").performClick()
        val text = texts(finish(Tool.Scan, 200)).single()
        assertTrue(text, "Paid in full" in text)
        picture("scan-result")
    }

    @Test
    fun compress() {
        open(Tool.Compress)
        add(fixture("scan"))
        finish(Tool.Compress)
    }

    @Test
    fun convert() {
        open(Tool.Convert)
        add(fixture("text"))
        ZipFile(finish(Tool.Convert)).use { assertEquals(5, it.size()) }
    }

    @Test
    fun text() {
        open(Tool.Text)
        add(fixture("text"))
        assertTrue("PAGE5" in finish(Tool.Text).readText())
    }

    @Test
    fun ocr() {
        open(Tool.Ocr)
        val scan = shared("receipt.pdf")
        Workspace(File(app.cacheDir, "share")).picturesToPdf(listOf(Picture(photo())), PaperSize.A4, null).copyTo(scan)
        add(uri(scan))
        assertTrue("Paid in full" in texts(finish(Tool.Ocr, 200)).single())
        picture("ocr-result")
    }

    @Test
    fun signByDrawing() {
        open(Tool.Sign)
        add(fixture("rotated90"))
        compose.onNodeWithContentDescription("Draw your signature here").performScrollTo().performTouchInput {
            down(Offset(width * 0.1f, height * 0.7f))
            for (step in 1..20) moveTo(Offset(width * (0.1f + step * 0.04f), height * (0.5f + 0.3f * kotlin.math.sin(step.toFloat()))), 16)
            up()
        }
        compose.onNodeWithContentDescription("Drag to place it", substring = true).performScrollTo().performTouchInput { click(Offset(width * 0.3f, height * 0.8f)) }
        assertEquals(0.3f, model.settings.position.x!! + 0.14f, 0.03f)
        finish(Tool.Sign)
        picture("sign-result")
    }

    private fun androidx.compose.ui.test.TouchInjectionScope.click(at: Offset) {
        down(at)
        advanceEventTime(50)
        up()
    }

    @Test
    fun signByTyping() {
        open(Tool.Sign)
        add(fixture("text"))
        find("Type").performClick()
        type("Your name", "सुनीता Sharma")
        picture("sign-typed")
        start(Tool.Sign)
        assertTrue("Sharma" in texts(save())[0])
    }

    @Test
    fun stamp() {
        open(Tool.Stamp)
        add(fixture("text"))
        type("Words to stamp", "मस्यौदा DRAFT")
        assertTrue(texts(finish(Tool.Stamp)).all { "DRAFT" in it })
    }

    @Test
    fun forms() {
        open(Tool.Forms)
        add(fixture("fields"))
        type(model.fields.first { it.name == "full_name" }.label, "सुनीता Sharma")
        PDDocument.load(finish(Tool.Forms)).use { assertEquals("सुनीता Sharma", it.documentCatalog.acroForm.getField("full_name").valueAsString) }
        picture("forms-result")
    }

    @Test
    fun redact() {
        open(Tool.Redact)
        add(fixture("text"))
        val page = compose.onNodeWithContentDescription("Drag over what you want", substring = true)
        page.performScrollTo().performTouchInput {
            down(Offset(width * 0.1f, height * 0.05f))
            moveTo(Offset(width * 0.3f, height * 0.1f), 50)
            moveTo(Offset(width * 0.6f, height * 0.2f), 50)
            up()
        }
        assertEquals(1, model.settings.boxes.size)
        assertEquals(0.6f, model.settings.boxes[0].right, 0.02f)
        val saved = finish(Tool.Redact, 120)
        assertTrue(texts(saved).all { it.isEmpty() })
        picture("redact-result")
    }

    @Test
    fun lockThenUnlock() {
        open(Tool.Lock)
        add(fixture("text"))
        start(Tool.Lock)
        assertTrue(model.problem!!.isNotEmpty())
        picture("lock-problem")
        type("Password", "correct horse")
        type("Password again", "correct horse")
        val locked = finish(Tool.Lock)
        press("Back to all tools")

        open(Tool.Unlock)
        val copy = shared("locked.pdf").also { locked.copyTo(it) }
        add(uri(copy))
        compose.onNodeWithText("Password needed").assertIsDisplayed()
        compose.onNode(hasText("Password") and hasSetTextAction()).performTextReplacement("wrong")
        compose.onNodeWithText("Open").performClick()
        settle()
        compose.onNodeWithText("Password needed").assertIsDisplayed()
        compose.onNode(hasText("Password") and hasSetTextAction()).performTextReplacement("correct horse")
        compose.onNodeWithText("Open").performClick()
        settle()
        assertEquals(pages(1, 2, 3, 4, 5), texts(finish(Tool.Unlock)))
        assertFalse(model.outcome!!.note.contains("no password"))
        press("Back to all tools")

        // Any other tool saves a copy without the password, and must say so.
        open(Tool.Compress)
        add(uri(copy))
        compose.onNode(hasText("Password") and hasSetTextAction()).performTextReplacement("correct horse")
        compose.onNodeWithText("Open").performClick()
        settle()
        finish(Tool.Compress)
        assertTrue(model.outcome!!.note.contains("The result has no password"))
    }

    @Test
    fun clean() {
        open(Tool.Clean)
        add(fixture("loaded"))
        PDDocument.load(finish(Tool.Clean)).use { assertNull(it.documentInformation.author) }
    }

    @Test
    fun flatten() {
        open(Tool.Flatten)
        add(fixture("fields"))
        PDDocument.load(finish(Tool.Flatten)).use { assertNull(it.documentCatalog.acroForm) }
    }

    @Test
    fun metadata() {
        open(Tool.Metadata)
        add(fixture("loaded"))
        type("Title", "Yearly report")
        PDDocument.load(finish(Tool.Metadata)).use { assertEquals("Yearly report", it.documentInformation.title) }
    }

    @Test
    fun batch() {
        open(Tool.Batch)
        add(fixture("text"), fixture("other"))
        find("Compress").performClick()
        compose.onNodeWithText("Stamp").performClick()
        ZipFile(finish(Tool.Batch)).use { zip -> assertEquals(listOf("text-stamped.pdf", "other-stamped.pdf"), zip.entries().toList().map { it.name }.take(2)) }
    }

    @Test
    fun aNewFileDoesNotRemoveUnsavedWork() {
        open(Tool.Organize)
        add(fixture("text"))
        compose.onNodeWithContentDescription("Page 1, in place 1").performClick()
        press("Turn")
        val file = fixture("other")
        val arrive = { instrumentation.runOnMainSync { model.receive(Intent(Intent.ACTION_VIEW).setDataAndType(file, "application/pdf")) } }
        arrive()
        compose.onNodeWithText("Stay here").performClick()
        assertEquals(90, model.cells[0].degrees)
        arrive()
        compose.onNodeWithText("Open it").performClick()
        compose.onNodeWithText("1 PDF is ready", substring = true).assertIsDisplayed()
    }

    @Test
    fun oneBadFileDoesNotStopTheOthers() {
        open(Tool.Join)
        add(fixture("text"), fixture("damaged"), fixture("other"))
        assertEquals(listOf("text.pdf", "other.pdf"), model.docs.map { it.name })
        compose.onNodeWithText("Not added, damaged.pdf", substring = true).assertIsDisplayed()
    }

    @Test
    fun aScanComesBackAfterAndroidStopsTheApp() {
        open(Tool.Scan)
        instrumentation.runOnMainSync { model.addPhoto(photo(File(app.cacheDir, "share/first.jpg"))) }
        settle()
        val before = model.shots.single().picture
        var waiting: File? = null
        instrumentation.runOnMainSync { waiting = model.newPhoto().first }
        // A new process starts with an empty model and the files that DocosApp left alone.
        lateinit var next: DocosModel
        instrumentation.runOnMainSync {
            next = DocosModel(app.applicationContext as android.app.Application)
            next.comeBack()
            next.addPhoto(photo(waiting!!))
        }
        compose.waitUntil(60_000) { next.shots.size == 2 && next.loading == 0 }
        assertEquals(Tool.Scan, next.tool)
        assertEquals(before, next.shots[0].picture)
        assertFalse(File(app.cacheDir, OPEN_SCAN).exists())
        instrumentation.runOnMainSync { next.closeTool() }
    }

    @Test
    fun aLongJobCanBeStopped() {
        open(Tool.Flatten)
        add(fixture("text"))
        compose.mainClock.autoAdvance = true
        instrumentation.runOnMainSync {
            model.run()
            model.stop()
        }
        settle()
        assertNull(model.outcome)
        assertNull(model.problem)
        compose.onNodeWithText(Tool.Flatten.action).assertIsDisplayed()
    }

    @Test
    fun leavingAsksBeforeWorkIsLost() {
        open(Tool.Number)
        add(fixture("text"))
        start(Tool.Number)
        press("Back to all tools")
        compose.onNodeWithText("Leave without saving?").assertIsDisplayed()
        compose.onNodeWithText("Stay").performClick()
        save()
        press("Back to all tools")
        compose.onNodeWithText("Pick a job for your PDF").assertIsDisplayed()
        assertFalse(model.hasUnsavedWork)
    }
}
