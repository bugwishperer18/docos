package io.github.bugwishperer18.docos.ui

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.Input
import io.github.bugwishperer18.docos.Tool

private const val SITE = "https://docos-mwyq.onrender.com"
private const val SOURCE = "https://github.com/bugwishperer18/docos"

@Composable
fun HomeScreen(model: DocosModel) {
    var licenses by rememberSaveable { mutableStateOf(false) }
    if (licenses) {
        Licenses { licenses = false }
        return
    }
    var query by rememberSaveable { mutableStateOf("") }
    val insets = WindowInsets.safeDrawing.union(WindowInsets.ime).asPaddingValues()
    val direction = LocalLayoutDirection.current
    val waiting = model.incoming.size
    val groups = Tool.groups.map { (title, tools) ->
        title to tools.filter { tool ->
            tool.matches(query) && (waiting == 0 || model.accepts(tool))
        }
    }.filter { it.second.isNotEmpty() }

    LazyVerticalGrid(
        columns = GridCells.Adaptive(152.dp),
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp + insets.calculateLeftPadding(direction),
            end = 16.dp + insets.calculateRightPadding(direction),
            top = 24.dp + insets.calculateTopPadding(),
            bottom = 24.dp + insets.calculateBottomPadding(),
        ),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                Text("Pick a job for your PDF", Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineLarge)
                if (waiting > 0) {
                    val what = if (model.incomingInput == Input.Pictures) "picture" else "PDF"
                    Notice("$waiting $what${if (waiting == 1) " is" else "s are"} ready. Choose what to do with ${if (waiting == 1) "it" else "them"}.") {
                        TextButton({ model.incoming = emptyList() }) { Text("Cancel") }
                    }
                }
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("Find a tool, like merge") },
                    leadingIcon = { GlyphIcon(Glyph.Search, size = 24.dp) },
                    trailingIcon = if (query.isEmpty()) null else ({ IconAction(Glyph.Close, "Clear the search") { query = "" } }),
                    singleLine = true,
                )
            }
        }
        for ((title, tools) in groups) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Text(
                    title,
                    Modifier.padding(top = 24.dp, bottom = 4.dp).semantics { heading() },
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.titleMedium,
                )
            }
            items(tools, key = { it.name }) { tool ->
                Row(
                    Modifier
                        .fillMaxWidth()
                        .heightIn(min = 52.dp)
                        .clip(MaterialTheme.shapes.small)
                        .clickable(role = Role.Button) { model.openTool(tool) }
                        .padding(horizontal = 4.dp, vertical = 8.dp),
                    Arrangement.spacedBy(12.dp),
                    Alignment.CenterVertically,
                ) {
                    GlyphIcon(tool.icon, size = 32.dp)
                    Text(tool.label, style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
        if (groups.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
            Text("No tool by that name. Try what you want to do, such as merge, sign or shrink.", Modifier.padding(top = 24.dp))
        }
        item(span = { GridItemSpan(maxLineSpan) }) { About { licenses = true } }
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
    Column(
        Modifier.padding(top = 32.dp).fillMaxWidth().clip(MaterialTheme.shapes.medium).background(MaterialTheme.colorScheme.surfaceVariant).padding(16.dp),
    ) {
        Text("Your files stay on this phone", style = MaterialTheme.typography.titleMedium)
        Text(
            "Every tool works here, without a connection. This app has no permission to use the internet. It deletes its copies when you leave a tool. One that you share stays a few minutes longer, so that the other app can read it.",
            Modifier.padding(top = 4.dp),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyMedium,
        )
        Row(Modifier.padding(top = 4.dp), Arrangement.spacedBy(8.dp)) {
            TextButton({ open(SITE) }, contentPadding = PaddingValues(0.dp)) { Text("Website") }
            TextButton({ open(SOURCE) }) { Text("Source code") }
            TextButton(onLicenses) { Text("Licenses") }
        }
    }
}

@Composable
private fun Licenses(onClose: () -> Unit) {
    val assets = LocalContext.current.assets
    val parts = remember { assets.open("licenses.txt").bufferedReader().use { it.readText() }.split("\n\n") }
    BackHandler(onBack = onClose)
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconAction(Glyph.Back, "Back to all tools", onClick = onClose)
            Heading("Licenses")
        }
        LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            items(parts.size) { Text(parts[it], style = MaterialTheme.typography.bodySmall) }
        }
    }
}
