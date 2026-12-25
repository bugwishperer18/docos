package io.github.bugwishperer18.docos

import io.github.bugwishperer18.docos.ui.Glyph

enum class Input { Pdf, Pdfs, Pictures }

/** Every tool. The words follow TOOL_REGISTRY in app.py and the tool pages of the site. */
enum class Tool(
    val label: String,
    val heading: String,
    val lead: String,
    val action: String,
    val suffix: String,
    val icon: Glyph,
    val keywords: String,
    val input: Input = Input.Pdf,
) {
    Join("Join", "Join PDFs", "Put several PDFs into one, in the order you want.", "Join the PDFs", "joined", Glyph.Join, "merge combine append together", Input.Pdfs),
    Split("Split", "Split a PDF", "Pick pages or ranges. Each range becomes its own PDF.", "Split the PDF", "split", Glyph.Split, "extract separate pages pull out"),
    Organize("Organize", "Organize pages", "Put pages in order, turn them, or leave some out.", "Save the new order", "organized", Glyph.Organize, "reorder rearrange delete remove move sort pages"),
    Rotate("Rotate", "Rotate pages", "Turn every page, or only the ones you pick.", "Turn the pages", "rotated", Glyph.Rotate, "turn sideways upside down landscape"),
    Crop("Crop", "Crop a PDF", "Trim wide margins and dark scan edges.", "Crop the pages", "cropped", Glyph.Crop, "trim margins cut edges border"),
    Number("Number", "Number pages", "Number every page, in the place and style you choose.", "Number the pages", "numbered", Glyph.Number, "page numbers pagination footer"),
    Orderly("Orderly", "Build an orderly bundle", "Join documents with a header on each, running page numbers and a contents page.", "Create the bundle", "bundle", Glyph.Orderly, "bundle contents table annexure exhibit court merge label", Input.Pdfs),

    Scan("Scan", "Scan with the camera", "Photograph papers and get a straight, clean PDF.", "Create the PDF", "scan", Glyph.Scan, "camera photo paper document receipt", Input.Pictures),
    Images("Images to PDF", "Turn images into a PDF", "Put photos into one PDF, close to the file size you need.", "Create the PDF", "images", Glyph.Images, "photo jpg jpeg png picture press heic", Input.Pictures),
    Compress("Compress", "Compress a PDF", "Make a file small enough to send.", "Compress the PDF", "compressed", Glyph.Compress, "shrink reduce smaller size email"),
    Convert("Convert", "Turn a PDF into pictures", "Save every page as a JPG, or take out the pictures inside.", "Save the pictures", "pictures", Glyph.Convert, "jpg jpeg picture image export extract"),
    Text("Text", "Extract the text", "Copy the words out of a PDF into a plain text file.", "Extract the text", "text", Glyph.Text, "copy words txt extract"),
    Ocr("OCR", "Make a scan searchable", "Add real text behind a scan, so you can search and copy it.", "Make it searchable", "ocr", Glyph.Ocr, "scan searchable recognize recognise nepali text"),

    Sign("Sign", "Sign a PDF", "Draw or type your signature, or use a picture of it, and place it on the page.", "Sign the PDF", "signed", Glyph.Sign, "signature esign autograph initials"),
    Stamp("Stamp", "Stamp a PDF", "Put a word or a picture on top of every page, or only one.", "Stamp the PDF", "stamped", Glyph.Stamp, "watermark overlay confidential draft logo"),
    Forms("Forms", "Fill a form", "Type into the fields of a PDF form.", "Save the filled form", "filled", Glyph.Forms, "fill fields application blanks"),

    Redact("Redact", "Redact a PDF", "Draw boxes over private details. What they cover is removed from the file.", "Redact the PDF", "redacted", Glyph.Redact, "black out hide censor remove private"),
    Lock("Lock", "Lock a PDF", "Add a password, so only the people you tell can open it.", "Lock the PDF", "locked", Glyph.Lock, "password protect encrypt secure"),
    Unlock("Unlock", "Unlock a PDF", "Remove a password that you know.", "Remove the password", "unlocked", Glyph.Unlock, "password remove decrypt open"),
    Clean("Clean", "Clean a PDF", "Remove the author, title and other hidden details before you share a file.", "Clean the PDF", "cleaned", Glyph.Clean, "sanitize hidden info comments remove author private"),
    Flatten("Flatten", "Flatten a PDF", "Fix forms, notes and signatures in place, so they look the same everywhere.", "Flatten the PDF", "flattened", Glyph.Flatten, "fix forms annotations layers finalize"),
    Metadata("Metadata", "Edit metadata", "See and change the title, author and other details of a PDF.", "Save the details", "details", Glyph.Metadata, "title author properties details info keywords"),

    Batch("Batch", "Run one job on many PDFs", "Up to 25 files, one after the other.", "Run the batch", "batch", Glyph.Batch, "many multiple bulk queue", Input.Pdfs),
    ;

    fun matches(query: String): Boolean {
        val words = "$label $heading $keywords".lowercase()
        return query.lowercase().split(' ').filter { it.isNotBlank() }.all { it in words }
    }

    companion object {
        val groups: List<Pair<String, List<Tool>>> = listOf(
            "Arrange pages" to listOf(Join, Split, Organize, Rotate, Crop, Number, Orderly),
            "Change size or format" to listOf(Scan, Images, Compress, Convert, Text, Ocr),
            "Sign and fill" to listOf(Sign, Stamp, Forms),
            "Protect" to listOf(Redact, Lock, Unlock, Clean, Flatten, Metadata),
            "Many files" to listOf(Batch),
        )
    }
}
