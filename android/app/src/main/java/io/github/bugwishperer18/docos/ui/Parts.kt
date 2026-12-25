package io.github.bugwishperer18.docos.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp

@Composable
fun IconAction(glyph: Glyph, label: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    IconButton(onClick, modifier.semantics { contentDescription = label }, enabled) { GlyphIcon(glyph, size = 24.dp) }
}

@Composable
fun Heading(text: String) = Text(text, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)

@Composable
fun FinePrint(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier, MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)

@Composable
fun Notice(
    text: String,
    background: Color = MaterialTheme.colorScheme.primaryContainer,
    color: Color = MaterialTheme.colorScheme.onPrimaryContainer,
    action: @Composable () -> Unit = {},
) {
    Row(
        Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(background).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, Modifier.weight(1f), color, style = MaterialTheme.typography.bodyMedium)
        action()
    }
}

@Composable
fun Field(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    keyboard: KeyboardType = KeyboardType.Text,
    lines: Int = 1,
    help: String? = null,
    placeholder: String? = null,
    secret: Boolean = false,
    onChange: (String) -> Unit,
) {
    var shown by remember { mutableStateOf(false) }
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        modifier = modifier.fillMaxWidth(),
        label = { Text(label) },
        supportingText = help?.let { { Text(it) } },
        placeholder = placeholder?.let { { Text(it) } },
        singleLine = lines == 1,
        minLines = lines,
        visualTransformation = if (secret && !shown) PasswordVisualTransformation() else VisualTransformation.None,
        trailingIcon = if (secret) ({ TextButton({ shown = !shown }) { Text(if (shown) "Hide" else "Show") } }) else null,
        keyboardOptions = KeyboardOptions(
            keyboardType = if (secret) KeyboardType.Password else keyboard,
            autoCorrectEnabled = false,
            imeAction = if (lines == 1) ImeAction.Next else ImeAction.Default,
        ),
    )
}

/** A number field that keeps what was typed until it is a number within [range]. */
@Composable
fun NumberField(label: String, value: Float, range: ClosedFloatingPointRange<Float>, modifier: Modifier = Modifier, whole: Boolean = false, onChange: (Float) -> Unit) {
    fun show(number: Float) = if (number % 1f == 0f) number.toInt().toString() else String.format(java.util.Locale.ROOT, "%.1f", number)
    var text by remember { mutableStateOf(show(value)) }
    val typed = text.replace(',', '.').toFloatOrNull()
    // A drag on the page can change the value too.
    if (typed != null && typed in range && kotlin.math.abs(typed - value) > 0.06f) text = show(value)
    val valid = typed != null && typed in range && (!whole || typed % 1f == 0f)
    OutlinedTextField(
        value = text,
        onValueChange = {
            text = it
            val number = it.replace(',', '.').toFloatOrNull()
            if (number != null && number in range && (!whole || number % 1f == 0f)) onChange(number)
        },
        modifier = modifier.fillMaxWidth(),
        label = { Text(label) },
        isError = !valid,
        supportingText = if (valid) null else ({ Text("${show(range.start)} to ${show(range.endInclusive)}") }),
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = if (whole) KeyboardType.Number else KeyboardType.Decimal, imeAction = ImeAction.Next),
    )
}

@Composable
fun Check(label: String, checked: Boolean, help: String? = null, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(checked, role = Role.Checkbox, onValueChange = onChange),
        Arrangement.spacedBy(12.dp),
        Alignment.CenterVertically,
    ) {
        Checkbox(checked, null)
        Column {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            if (help != null) FinePrint(help)
        }
    }
}

@Composable
fun <T> Radios(options: List<T>, chosen: T, label: (T) -> String, note: (T) -> String = { "" }, onChoose: (T) -> Unit) {
    Column(Modifier.selectableGroup()) {
        for (option in options) {
            Row(
                Modifier.fillMaxWidth().heightIn(min = 52.dp).selectable(option == chosen, role = Role.RadioButton) { onChoose(option) }.padding(vertical = 4.dp),
                Arrangement.spacedBy(12.dp),
                Alignment.CenterVertically,
            ) {
                RadioButton(option == chosen, null)
                Column {
                    Text(label(option), style = MaterialTheme.typography.bodyLarge)
                    if (note(option).isNotEmpty()) FinePrint(note(option))
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun <T> Chips(options: List<T>, chosen: T, label: (T) -> String, onChoose: (T) -> Unit) {
    FlowRow(Modifier.selectableGroup(), Arrangement.spacedBy(8.dp)) {
        for (option in options) FilterChip(option == chosen, { onChoose(option) }, { Text(label(option)) }, Modifier.heightIn(min = 48.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun <T> Dropdown(label: String, options: List<T>, chosen: T, name: (T) -> String, onChoose: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(open, { open = it }) {
        OutlinedTextField(
            value = name(chosen),
            onValueChange = {},
            modifier = Modifier.fillMaxWidth().menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable),
            readOnly = true,
            singleLine = true,
            label = { Text(label) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) },
        )
        DropdownMenu(open, { open = false }, Modifier.exposedDropdownSize()) {
            for (option in options) DropdownMenuItem({ Text(name(option)) }, {
                onChoose(option)
                open = false
            })
        }
    }
}

@Composable
fun SliderRow(label: String, value: Float, range: ClosedFloatingPointRange<Float>, shown: String, onChange: (Float) -> Unit) {
    Column {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
            Text(label, style = MaterialTheme.typography.bodyMedium)
            Text(shown, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
        }
        Slider(value, onChange, Modifier.semantics { contentDescription = label }, valueRange = range)
    }
}

/** Rarely used settings, folded away. */
@Composable
fun More(title: String = "More options", content: @Composable () -> Unit) {
    var open by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
        TextButton({ open = !open }) { Text(if (open) "Hide: ${title.lowercase()}" else title) }
        if (open) content()
    }
}

@Composable
fun Frame(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(modifier.border(1.dp, MaterialTheme.colorScheme.outlineVariant).background(Color.White)) { content() }
}

/** Turns what is inside, and shrinks it so that a turned page still fits. */
fun Modifier.rotated(degrees: Int): Modifier = if (degrees == 0) this else graphicsLayer {
    rotationZ = degrees.toFloat()
    if (degrees % 180 != 0) {
        val fit = minOf(size.width, size.height) / maxOf(size.width, size.height)
        scaleX = fit
        scaleY = fit
    }
}
