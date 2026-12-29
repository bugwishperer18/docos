package io.github.bugwishperer18.docos.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.error
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.abs
import kotlin.math.sin

/** The space at the sides of a page, as on the site. */
val Gutter = 20.dp

@Composable
fun IconAction(glyph: Glyph, label: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    IconButton(onClick, modifier.semantics { contentDescription = label }, enabled) { GlyphIcon(glyph, size = 24.dp) }
}

/** The blue bar that every page but the first one starts with. It reaches up behind the phone's own bar. */
@Composable
fun BlueBar(glyph: Glyph, label: String, onClick: () -> Unit, title: String? = null, action: @Composable () -> Unit = {}) {
    CompositionLocalProvider(LocalContentColor provides Color.White) {
        Row(
            Modifier.fillMaxWidth().background(site.blue)
                .windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Top + WindowInsetsSides.Horizontal))
                .heightIn(min = 56.dp).padding(horizontal = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconAction(glyph, label, onClick = onClick)
            Text(
                title.orEmpty(), Modifier.weight(1f).padding(horizontal = 4.dp).then(if (title == null) Modifier else Modifier.semantics { heading() }),
                style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis,
            )
            action()
        }
    }
}

@Composable
fun Heading(text: String, modifier: Modifier = Modifier) = Text(text, modifier.semantics { heading() }, style = MaterialTheme.typography.titleLarge)

/** A heading with how many there are at the other end. */
@Composable
fun CountedHeading(text: String, count: String, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp)) {
        Heading(text, Modifier.weight(1f).alignByBaseline())
        Text(count, Modifier.alignByBaseline(), MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun FinePrint(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier, MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)

enum class Tone { Plain, Good, Warn, Danger }

/** A message with a thick edge in its colour. */
@Composable
fun Notice(text: String, tone: Tone = Tone.Warn, title: String? = null, action: @Composable () -> Unit = {}) {
    val scheme = MaterialTheme.colorScheme
    val (color, wash) = when (tone) {
        Tone.Plain -> scheme.primary to scheme.primaryContainer
        Tone.Good -> scheme.tertiary to scheme.tertiaryContainer
        Tone.Warn -> site.warn to site.warnWash
        Tone.Danger -> scheme.error to scheme.errorContainer
    }
    val words = if (tone == Tone.Plain) scheme.onSurface else color
    Row(
        Modifier.fillMaxWidth().background(wash).drawBehind { drawRect(color, size = Size(4.dp.toPx(), size.height)) }.padding(start = 18.dp, end = 14.dp, top = 13.dp, bottom = 13.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            if (title != null) Text(title, Modifier.semantics { heading() }, words, style = MaterialTheme.typography.titleMedium)
            Text(text, color = words, style = MaterialTheme.typography.bodyMedium)
        }
        action()
    }
}

/** The one main button of a page. */
@Composable
fun MainButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Button(
        onClick, modifier.fillMaxWidth().heightIn(min = 54.dp), enabled, MaterialTheme.shapes.small,
        ButtonDefaults.buttonColors(site.action, Color.White, scheme.outlineVariant, scheme.onSurfaceVariant),
    ) { Text(text, textAlign = TextAlign.Center) }
}

@Composable
fun SecondButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    OutlinedButton(
        onClick, modifier.heightIn(min = 48.dp), enabled, MaterialTheme.shapes.small,
        ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.onSurface), border = BorderStroke(1.5.dp, site.lineStrong),
    ) { Text(text, fontWeight = Medium) }
}

/** A small action that looks like a link. */
@Composable
fun LinkButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, color: Color = MaterialTheme.colorScheme.primary, onClick: () -> Unit) {
    TextButton(
        onClick, modifier.heightIn(min = 48.dp), enabled, MaterialTheme.shapes.small, ButtonDefaults.textButtonColors(contentColor = color, disabledContentColor = color.copy(alpha = 0.55f)), contentPadding = PaddingValues(0.dp),
    ) { Text(text, style = MaterialTheme.typography.bodyMedium, textDecoration = TextDecoration.Underline) }
}

/** The box that words and choices stand in. */
@Composable
private fun ControlBox(focused: Boolean, error: Boolean, lines: Int = 1, end: Dp = 13.dp, content: @Composable RowScope.() -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        Modifier.fillMaxWidth().heightIn(min = if (lines == 1) 50.dp else 26.dp * lines + 24.dp)
            .border(if (focused) 2.5.dp else 1.5.dp, if (error) scheme.error else if (focused) scheme.primary else scheme.outline, MaterialTheme.shapes.small)
            .padding(start = 13.dp, end = end, top = if (lines == 1) 0.dp else 12.dp, bottom = if (lines == 1) 0.dp else 12.dp),
        verticalAlignment = if (lines == 1) Alignment.CenterVertically else Alignment.Top,
        content = content,
    )
}

/** A field with its name above it, as on the site. */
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
    problem: Boolean = false,
    onChange: (String) -> Unit,
) {
    var shown by remember { mutableStateOf(false) }
    val touches = remember { MutableInteractionSource() }
    val focused by touches.collectIsFocusedAsState()
    val scheme = MaterialTheme.colorScheme
    Column(modifier.fillMaxWidth()) {
        BasicTextField(
            value = value,
            onValueChange = onChange,
            // The name and the help belong to the field when it is read aloud.
            modifier = Modifier.fillMaxWidth().semantics(mergeDescendants = true) { if (problem) error(help.orEmpty()) },
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = scheme.onSurface),
            cursorBrush = SolidColor(scheme.primary),
            singleLine = lines == 1,
            minLines = lines,
            interactionSource = touches,
            visualTransformation = if (secret && !shown) PasswordVisualTransformation() else VisualTransformation.None,
            keyboardOptions = KeyboardOptions(
                keyboardType = if (secret) KeyboardType.Password else keyboard,
                autoCorrectEnabled = false,
                imeAction = if (lines == 1) ImeAction.Next else ImeAction.Default,
            ),
        ) { words ->
            Column {
                FinePrint(label, Modifier.padding(bottom = 6.dp))
                ControlBox(focused, problem, lines, if (secret) 4.dp else 13.dp) {
                    Box(Modifier.weight(1f)) {
                        if (value.isEmpty() && placeholder != null) Text(placeholder, color = scheme.onSurfaceVariant)
                        words()
                    }
                    if (secret) LinkButton(if (shown) "Hide" else "Show") { shown = !shown }
                }
            }
        }
        if (help != null) Text(help, Modifier.padding(top = 6.dp), if (problem) scheme.error else scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
    }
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
    Field(
        label, text, modifier, if (whole) KeyboardType.Number else KeyboardType.Decimal,
        help = if (valid) null else "${show(range.start)} to ${show(range.endInclusive)}", problem = !valid,
    ) {
        text = it
        val number = it.replace(',', '.').toFloatOrNull()
        if (number != null && number in range && (!whole || number % 1f == 0f)) onChange(number)
    }
}

@Composable
fun Check(label: String, checked: Boolean, help: String? = null, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(checked, role = Role.Checkbox, onValueChange = onChange).padding(vertical = 4.dp),
        Arrangement.spacedBy(12.dp),
    ) {
        // Level with the first line of the words.
        Checkbox(checked, null, Modifier.padding(top = 3.dp))
        Column {
            Text(label, style = MaterialTheme.typography.bodyLarge)
            if (help != null) FinePrint(help)
        }
    }
}

/** Choices in one box, with the chosen one tinted. */
@Composable
fun <T> Radios(options: List<T>, chosen: T, label: (T) -> String, note: (T) -> String = { "" }, onChoose: (T) -> Unit) {
    val line = MaterialTheme.colorScheme.outlineVariant
    Column(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.small).border(1.5.dp, site.lineStrong, MaterialTheme.shapes.small).selectableGroup()) {
        options.forEachIndexed { index, option ->
            val on = option == chosen
            Row(
                Modifier.fillMaxWidth()
                    .background(if (on) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                    .selectable(on, role = Role.RadioButton) { onChoose(option) }
                    .drawBehind { if (index > 0) drawRect(line, size = Size(size.width, 1.5.dp.toPx())) }
                    .padding(horizontal = 15.dp, vertical = 12.dp),
                Arrangement.spacedBy(12.dp),
            ) {
                RadioButton(on, null, Modifier.padding(top = 2.dp))
                Column {
                    Text(label(option), style = MaterialTheme.typography.titleSmall)
                    if (note(option).isNotEmpty()) FinePrint(note(option))
                }
            }
        }
    }
}

/** A few short choices side by side, joined into one bar. */
@Composable
fun <T> Tabs(options: List<T>, chosen: T, label: (T) -> String, onChoose: (T) -> Unit) {
    val line = site.lineStrong
    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min).clip(MaterialTheme.shapes.small).border(1.5.dp, line, MaterialTheme.shapes.small).selectableGroup()) {
        options.forEachIndexed { index, option ->
            val on = option == chosen
            Box(
                Modifier.weight(1f).fillMaxHeight().heightIn(min = 48.dp)
                    .background(if (on) site.action else Color.Transparent)
                    .selectable(on, role = Role.RadioButton) { onChoose(option) }
                    .drawBehind { if (index > 0) drawRect(line, size = Size(1.5.dp.toPx(), size.height)) }
                    .padding(horizontal = 6.dp, vertical = 8.dp),
                Alignment.Center,
            ) {
                Text(label(option), color = if (on) Color.White else MaterialTheme.colorScheme.onSurface, textAlign = TextAlign.Center, style = MaterialTheme.typography.titleSmall)
            }
        }
    }
}

@Composable
fun <T> Dropdown(label: String, options: List<T>, chosen: T, name: (T) -> String, modifier: Modifier = Modifier, onChoose: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    var width by remember { mutableIntStateOf(0) }
    val ink = MaterialTheme.colorScheme.onSurface
    Column(modifier.fillMaxWidth().clickable(role = Role.DropdownList) { open = true }) {
        FinePrint(label, Modifier.padding(bottom = 6.dp))
        Box(Modifier.onSizeChanged { width = it.width }) {
            ControlBox(open, false, end = 15.dp) {
                Text(name(chosen), Modifier.weight(1f).padding(vertical = 8.dp))
                Canvas(Modifier.size(12.dp, 6.dp)) {
                    drawPath(Path().apply { lineTo(size.width, 0f); lineTo(size.width / 2, size.height); close() }, ink)
                }
            }
            DropdownMenu(open, { open = false }, Modifier.width(with(LocalDensity.current) { width.toDp() })) {
                for (option in options) DropdownMenuItem({ Text(name(option), style = MaterialTheme.typography.bodyLarge) }, {
                    onChoose(option)
                    open = false
                })
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SliderRow(label: String, value: Float, range: ClosedFloatingPointRange<Float>, shown: String, onChange: (Float) -> Unit) {
    val accent = MaterialTheme.colorScheme.primary
    val line = site.lineStrong
    val state = remember(range) { SliderState(value, trackRange = range) }
    SideEffect { state.value = value }
    Column {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
            FinePrint(label)
            Text(shown, style = MaterialTheme.typography.labelMedium)
        }
        Slider(
            state, onChange, Modifier.semantics { contentDescription = label },
            thumb = { Box(Modifier.size(22.dp).background(accent, CircleShape)) },
            track = {
                val share = (value - range.start) / (range.endInclusive - range.start)
                Canvas(Modifier.fillMaxWidth().height(6.dp)) {
                    val round = CornerRadius(size.height / 2)
                    drawRoundRect(line, cornerRadius = round)
                    drawRoundRect(accent, size = Size(size.width * share, size.height), cornerRadius = round)
                }
            },
        )
    }
}

/** Rarely used settings, folded away behind a row between two lines. */
@Composable
fun More(title: String = "More options", content: @Composable () -> Unit) {
    var open by remember { mutableStateOf(false) }
    val turn by animateFloatAsState(if (open) 180f else 0f)
    val line = MaterialTheme.colorScheme.outlineVariant
    Column(Modifier.fillMaxWidth()) {
        HorizontalDivider(color = line)
        Row(
            Modifier.fillMaxWidth().heightIn(min = 50.dp).clickable(role = Role.Button) { open = !open }
                .semantics { stateDescription = if (open) "Open" else "Closed" }.padding(vertical = 8.dp),
            Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
        ) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            GlyphIcon(Glyph.Fold, Modifier.graphicsLayer { rotationZ = turn }, size = 24.dp)
        }
        if (open) Column(Modifier.padding(bottom = 16.dp), Arrangement.spacedBy(16.dp)) { content() }
        HorizontalDivider(color = line)
    }
}

@Composable
fun Frame(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(modifier.border(1.dp, site.lineStrong).background(Color.White)) { content() }
}

/** Turns what is inside, and shrinks it so that a turned page still fits. */
fun Modifier.rotated(degrees: Float): Modifier = graphicsLayer {
    rotationZ = degrees
    val sideways = abs(sin(Math.toRadians(degrees.toDouble()))).toFloat()
    if (sideways > 0) {
        val fit = 1 - sideways * (1 - minOf(size.width, size.height) / maxOf(size.width, size.height))
        scaleX = fit
        scaleY = fit
    }
}
