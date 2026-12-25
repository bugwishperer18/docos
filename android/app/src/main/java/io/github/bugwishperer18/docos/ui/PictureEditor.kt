package io.github.bugwishperer18.docos.ui

import android.graphics.Bitmap
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.bugwishperer18.docos.DocosModel
import io.github.bugwishperer18.docos.Shot
import io.github.bugwishperer18.docos.engine.Corners
import io.github.bugwishperer18.docos.engine.Look
import kotlinx.coroutines.launch

/** Set the edges, the look and the direction of one picture. */
@Composable
fun PictureEditor(model: DocosModel, shot: Shot, onDone: () -> Unit) {
    var picture by remember(shot.id) { mutableStateOf(shot.picture) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val whole by produceState<Bitmap?>(null, picture.turns) { value = model.wholePicture(picture) }
    Column(Modifier.fillMaxSize().safeDrawingPadding(), Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth().padding(end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            IconAction(Glyph.Close, "Leave without changing the picture", onClick = onDone)
            Text("Edit picture", Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
            IconAction(Glyph.Turn, "Turn") { picture = picture.copy(turns = (picture.turns + 1) % 4, corners = picture.corners.turned()) }
        }
        val shown = whole
        Box(Modifier.weight(1f).fillMaxWidth(), Alignment.Center) {
            if (shown == null) CircularProgressIndicator()
            else CornerEditor(shown, picture.corners, Modifier.fillMaxSize()) { picture = picture.copy(corners = it) }
        }
        Column(Modifier.padding(horizontal = 16.dp), Arrangement.spacedBy(8.dp)) {
            FinePrint(message ?: "Drag the circles onto the corners of the paper.")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton({
                    scope.launch {
                        val found = shown?.let { model.paperIn(it) }
                        message = if (found == null) "DocOS could not find the paper. Drag the circles yourself." else null
                        if (found != null) picture = picture.copy(corners = found)
                    }
                }, enabled = shown != null) { Text("Find the paper") }
                TextButton({ picture = picture.copy(corners = Corners.Whole) }) { Text("Whole picture") }
            }
            Chips(Look.entries, picture.look, { it.label }) { picture = picture.copy(look = it) }
            MainButton("Use these changes", Modifier.padding(vertical = 8.dp)) {
                model.changeShot(shot.id, picture)
                onDone()
            }
        }
    }
}
