package io.github.bugwishperer18.docos.ui

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.BiasAlignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.min
import androidx.core.net.toUri
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.Input
import io.github.bugwishperer18.docos.Tool

private const val SITE = "https://docos-mwyq.onrender.com"
private const val SOURCE = "https://github.com/bugwishperer18/docos"

/** The first screen: the sheet acts out a job, and every tool is one touch away. */
@Composable
fun HomeScreen(model: DocosModel) {
    var licenses by rememberSaveable { mutableStateOf(false) }
    if (licenses) {
        Licenses { licenses = false }
        return
    }
    SystemBars(blueTop = false)
    LaunchedEffect(Unit) { model.introduce() }
    var query by rememberSaveable { mutableStateOf("") }
    val waiting = model.incoming.size
    val groups = Tool.groups.map { (title, tools) ->
        title to tools.filter { tool ->
            tool.matches(query) && (waiting == 0 || model.accepts(tool))
        }
    }.filter { it.second.isNotEmpty() }
    val search = { text: String ->
        query = text
        if (text.isNotBlank()) Tool.groups.flatMap { it.second }.firstOrNull { it.matches(text) }?.let { model.show(it) }
    }

    BoxWithConstraints(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top))) {
        if (maxWidth >= 700.dp) Row {
            Tools(model, groups, query, search, { licenses = true }, Modifier.weight(1.18f), panel = false)
            TallPanel(model.shown, Modifier.weight(1f).fillMaxHeight())
        } else Tools(model, groups, query, search, { licenses = true }, Modifier, panel = true)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Tools(model: DocosModel, groups: List<Pair<String, List<Tool>>>, query: String, search: (String) -> Unit, onLicenses: () -> Unit, modifier: Modifier, panel: Boolean) {
    val waiting = model.incoming.size
    // The keyboard needs the room, and the tools that match should stay in view.
    val typing = query.isNotEmpty() || WindowInsets.isImeVisible
    LazyColumn(
        modifier.fillMaxHeight(),
        contentPadding = WindowInsets.safeDrawing.union(WindowInsets.ime).only(WindowInsetsSides.Bottom).asPaddingValues(),
    ) {
        item("brand") {
            Row(Modifier.sides().heightIn(min = 60.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
                DocosMark(30.dp)
                Text("DocOS", style = MaterialTheme.typography.titleMedium)
            }
        }
        if (panel) item("panel") { AnimatedVisibility(!typing, enter = expandVertically(), exit = shrinkVertically()) { Panel(model.shown) } }
        item("find") {
            Column(Modifier.sides().padding(top = 22.dp, bottom = 18.dp), Arrangement.spacedBy(16.dp)) {
                Text("Pick a job for your PDF", Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineLarge)
                if (waiting > 0) {
                    val what = if (model.incomingInput == Input.Pictures) "picture" else "PDF"
                    Notice("$waiting $what${if (waiting == 1) " is" else "s are"} ready. Choose what to do with ${if (waiting == 1) "it" else "them"}.", Tone.Plain) {
                        LinkButton("Cancel") { model.incoming = emptyList() }
                    }
                }
                Find(query, search)
            }
        }
        item("tools") {
            if (groups.isEmpty()) Text("No tool by that name. Try what you want to do, such as merge, sign or shrink.", Modifier.sides().padding(bottom = 24.dp))
            // The same two columns as the site. What is left of a search needs only one.
            else Row(Modifier.windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal)).padding(horizontal = Gutter - Outdent), Arrangement.spacedBy(4.dp)) {
                val left = groups.filter { (title, _) -> Tool.groups.indexOfFirst { it.first == title } < 2 }
                val columns = if (query.isEmpty()) listOf(left, groups - left.toSet()) else listOf(groups)
                for (column in columns.filter { it.isNotEmpty() }) Column(Modifier.weight(1f), Arrangement.spacedBy(18.dp)) {
                    for ((title, tools) in column) Column {
                        Text(
                            title, Modifier.padding(horizontal = Outdent).padding(bottom = 4.dp).semantics { heading() },
                            MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelMedium,
                        )
                        for (tool in tools) ToolLink(tool, tool == model.shown, { model.show(tool) }) { model.openTool(tool) }
                    }
                }
            }
        }
        item("about") { About(onLicenses) }
    }
}

private val Outdent = 10.dp

@Composable
private fun Modifier.sides() = fillMaxWidth().windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal)).padding(horizontal = Gutter)

@Composable
private fun Panel(tool: Tool) {
    Box(Modifier.fillMaxWidth().heightIn(min = 236.dp).clipToBounds().background(site.blue).clearAndSetSemantics {}) {
        Sheet(tool, 140.dp, Modifier.align(Alignment.TopEnd).padding(top = 20.dp, end = 42.dp))
        Caption(tool, Modifier.align(Alignment.BottomStart).padding(start = Gutter, end = 204.dp, top = 20.dp, bottom = 18.dp))
    }
}

/** On a wide screen the panel stands beside the tools. */
@Composable
private fun TallPanel(tool: Tool, modifier: Modifier) {
    BoxWithConstraints(modifier.clipToBounds().background(site.blue).windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Bottom + WindowInsetsSides.End)).clearAndSetSemantics {}) {
        Sheet(tool, min(maxWidth * 0.5f, maxHeight * 0.44f).coerceIn(100.dp, 370.dp), Modifier.align(BiasAlignment(0f, -0.25f)))
        Caption(tool, Modifier.align(Alignment.BottomStart).padding(horizontal = 32.dp, vertical = 28.dp))
    }
}

@Composable
private fun Caption(tool: Tool, modifier: Modifier) {
    Column(modifier) {
        Text(tool.label, color = Color(0xFFDBE6FF), style = MaterialTheme.typography.bodyLarge)
        Text(tool.caption, color = Color.White, fontWeight = FontWeight.Medium, style = MaterialTheme.typography.titleMedium)
    }
}

@Composable
private fun Find(query: String, search: (String) -> Unit) {
    val touches = remember { MutableInteractionSource() }
    val focused by touches.collectIsFocusedAsState()
    val scheme = MaterialTheme.colorScheme
    BasicTextField(
        query, search, Modifier.fillMaxWidth().semantics { contentDescription = "Find a tool" }, singleLine = true, interactionSource = touches,
        textStyle = MaterialTheme.typography.bodyLarge.copy(color = scheme.onSurface), cursorBrush = SolidColor(scheme.primary),
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, imeAction = ImeAction.Search),
    ) { words ->
        Row(
            Modifier.heightIn(min = 54.dp).border(if (focused) 2.5.dp else 1.5.dp, if (focused) scheme.primary else scheme.outline, MaterialTheme.shapes.small).padding(start = 16.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(Modifier.weight(1f)) {
                if (query.isEmpty()) Text("Find a tool, like merge", color = scheme.onSurfaceVariant)
                words()
            }
            if (query.isNotEmpty()) IconAction(Glyph.Close, "Clear the search") { search("") }
        }
    }
}

@Composable
private fun ToolLink(tool: Tool, shown: Boolean, onPress: () -> Unit, onOpen: () -> Unit) {
    val touches = remember { MutableInteractionSource() }
    val pressed by touches.collectIsPressedAsState()
    if (pressed) LaunchedEffect(Unit) { onPress() }
    val ink = if (shown) Color.White else MaterialTheme.colorScheme.onSurface
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(MaterialTheme.shapes.small).background(if (shown) site.blue else Color.Transparent)
            .clickable(touches, LocalIndication.current, role = Role.Button, onClick = onOpen)
            .padding(horizontal = Outdent, vertical = 4.dp),
        Arrangement.spacedBy(9.dp),
        Alignment.CenterVertically,
    ) {
        GlyphIcon(tool.icon, size = 28.dp, color = ink, accent = if (shown) Sun else MaterialTheme.colorScheme.primary)
        Text(tool.label, color = ink, style = MaterialTheme.typography.titleSmall)
    }
}

@Composable
private fun About(onLicenses: () -> Unit) {
    val context = LocalContext.current
    fun open(address: String) {
        try {
            context.startActivity(Intent(Intent.ACTION_VIEW, address.toUri()))
        } catch (_: android.content.ActivityNotFoundException) {
            // A phone without a browser has nowhere to show it.
        }
    }
    Column(Modifier.sides().padding(top = 20.dp, bottom = 16.dp)) {
        HorizontalDivider(Modifier.padding(bottom = 18.dp), color = MaterialTheme.colorScheme.outlineVariant)
        FinePrint("Your files stay on this phone. Every tool works here, without a connection, and this app has no permission to use the internet. It deletes its copies when you leave a tool. One that you share stays a few minutes longer, so that the other app can read it.")
        Row(Modifier.padding(top = 4.dp), Arrangement.spacedBy(20.dp)) {
            LinkButton("Website") { open(SITE) }
            LinkButton("Source code") { open(SOURCE) }
            LinkButton("Licenses", onClick = onLicenses)
        }
    }
}

@Composable
private fun Licenses(onClose: () -> Unit) {
    val assets = LocalContext.current.assets
    val parts = remember { assets.open("licenses.txt").bufferedReader().use { it.readText() }.split("\n\n") }
    BackHandler(onBack = onClose)
    SystemBars(blueTop = true)
    Column(Modifier.fillMaxSize()) {
        BlueBar(Glyph.Back, "Back to all tools", onClose, "Licenses")
        LazyColumn(
            Modifier.windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal + WindowInsetsSides.Bottom)),
            contentPadding = PaddingValues(Gutter), verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            items(parts.size) { Text(parts[it], style = MaterialTheme.typography.bodySmall) }
        }
    }
}
