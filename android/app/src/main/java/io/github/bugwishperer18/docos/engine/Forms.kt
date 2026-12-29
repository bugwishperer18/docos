package io.github.bugwishperer18.docos.engine

import android.graphics.Color
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import com.tom_roush.harmony.awt.geom.AffineTransform
import com.tom_roush.pdfbox.cos.COSDictionary
import com.tom_roush.pdfbox.cos.COSName
import com.tom_roush.pdfbox.multipdf.LayerUtility
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotationWidget
import com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAppearanceDictionary
import com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAppearanceStream
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDCheckBox
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDChoice
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDField
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDRadioButton
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDTerminalField
import com.tom_roush.pdfbox.pdmodel.interactive.form.PDTextField
import java.io.File
import kotlin.math.ceil
import kotlin.math.max

enum class FieldKind { Text, LongText, Check, Choice }

/** What a form stores for a choice, and the words it shows. */
data class Option(val value: String, val label: String = value)

/** A form field to fill in. [value] of a check box is "Yes" or empty. */
data class FormField(
    val name: String,
    val label: String,
    val kind: FieldKind,
    val value: String,
    val options: List<Option> = emptyList(),
)

fun Workspace.readForm(file: File): List<FormField> = open(file) { document ->
    val form = document.documentCatalog.acroForm
    val fields = form?.fieldTree?.mapNotNull(::describe).orEmpty()
    if (fields.isEmpty()) {
        throw UserError(
            if (form?.xfa != null) "This is an XFA form, which only Adobe's own reader can fill."
            else "This PDF has no fields to fill. To write on it, use Stamp or Sign.",
        )
    }
    fields
}

private fun describe(field: PDField): FormField? {
    if (field.isReadOnly) return null
    val name = field.fullyQualifiedName ?: return null
    val label = field.alternateFieldName?.trim()?.ifEmpty { null } ?: field.partialName?.replace('_', ' ') ?: name
    return when (field) {
        is PDTextField -> FormField(name, label, if (field.isMultiline) FieldKind.LongText else FieldKind.Text, field.value.orEmpty())
        is PDCheckBox -> FormField(name, label, FieldKind.Check, if (field.isChecked) "Yes" else "")
        is PDRadioButton -> FormField(name, label, FieldKind.Choice, field.value.orEmpty().takeUnless { it == "Off" }.orEmpty(), field.onValues.map { Option(it) })
        is PDChoice -> FormField(name, label, FieldKind.Choice, field.value.firstOrNull().orEmpty(), field.optionsExportValues.zip(field.optionsDisplayValues, ::Option))
        else -> null
    }
}

/** Fills in the fields whose value changed. */
fun Workspace.fillForm(file: File, values: Map<String, String>, fonts: Fonts): File = edit(file) { document ->
    val form = document.documentCatalog.acroForm ?: throw UserError("This PDF has no fields to fill.")
    var changed = 0
    for (field in form.fieldTree.toList()) {
        val value = values[field.fullyQualifiedName] ?: continue
        val current = describe(field) ?: continue
        if (current.value == value) continue
        changed++
        when (field) {
            is PDCheckBox -> if (value.isEmpty()) field.unCheck() else field.check()
            is PDRadioButton -> field.setValue(value.ifEmpty { "Off" })
            is PDTextField -> setText(document, field, value, fonts)
            is PDChoice -> {
                // Drawing shows the words, and the form keeps the value behind them.
                setText(document, field, current.options.firstOrNull { it.value == value }?.label ?: value, fonts)
                field.cosObject.setString(COSName.V, value)
            }
        }
    }
    if (changed == 0) throw UserError("Change at least one field first.")
    // XFA holds its own copy of the values, which would hide the new ones in some readers.
    form.cosObject.removeItem(name("XFA"))
    form.setNeedAppearances(false)
}

private fun setText(document: PDDocument, field: PDTerminalField, value: String, fonts: Fonts) {
    val previous = field.cosObject.getDictionaryObject(COSName.V)
    try {
        field.setValue(value)
    } catch (_: Exception) {
        // The form's own font has no letters for this text, as with Nepali. Store it, and draw it with ours.
        field.cosObject.setItem(COSName.V, previous)
        field.cosObject.setString(COSName.V, value)
        val multiline = field is PDTextField && field.isMultiline
        for (widget in field.widgets) drawValue(document, widget, value, multiline, fonts)
    }
}

private fun drawValue(document: PDDocument, widget: PDAnnotationWidget, value: String, multiline: Boolean, fonts: Fonts) {
    val area = widget.rectangle ?: return
    // On a turned page, the form says how far its fields are turned to look upright.
    val turned = ((widget.cosObject.getDictionaryObject(name("MK")) as? COSDictionary)?.getInt(COSName.R, 0) ?: 0).mod(360)
    val sideways = turned % 180 == 90
    val width = max(4f, if (sideways) area.height else area.width)
    val height = max(4f, if (sideways) area.width else area.height)
    val paint = TextPaint(Paint.ANTI_ALIAS_FLAG or Paint.SUBPIXEL_TEXT_FLAG).apply {
        typeface = fonts.regular
        color = Color.BLACK
        textSize = if (multiline) 11f else (height * 0.6f).coerceIn(4f, 12f)
    }
    val room = (width - 4f).toInt().coerceAtLeast(1)
    while (!multiline && paint.textSize > 4f && paint.measureText(value) > room) paint.textSize -= 0.5f
    val pdf = PdfDocument()
    val file = File.createTempFile("field", ".pdf")
    try {
        val page = pdf.startPage(PdfDocument.PageInfo.Builder(ceil(width).toInt(), ceil(height).toInt(), 1).create())
        if (multiline) {
            page.canvas.translate(2f, 2f)
            StaticLayout.Builder.obtain(value, 0, value.length, paint, room).setAlignment(Layout.Alignment.ALIGN_NORMAL).build().draw(page.canvas)
        } else {
            val metrics = paint.fontMetrics
            page.canvas.drawText(value, 2f, height / 2 - (metrics.ascent + metrics.descent) / 2, paint)
        }
        pdf.finishPage(page)
        file.outputStream().use(pdf::writeTo)
        val drawn = PDDocument.load(file).use { LayerUtility(document).importPageAsForm(it, 0) }
        val appearance = PDAppearanceStream(drawn.cosObject)
        // Readers move the turned drawing into the field themselves.
        if (turned != 0) appearance.setMatrix(AffineTransform.getRotateInstance(Math.toRadians(turned.toDouble())))
        widget.appearance = PDAppearanceDictionary().apply { setNormalAppearance(appearance) }
    } finally {
        pdf.close()
        file.delete()
    }
}
