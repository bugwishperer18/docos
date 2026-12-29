package io.github.bugwishperer18.docos.engine

import com.tom_roush.pdfbox.io.MemoryUsageSetting
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.encryption.AccessPermission
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException
import com.tom_roush.pdfbox.pdmodel.encryption.StandardProtectionPolicy
import java.io.File
import java.io.IOException
import java.text.BreakIterator
import java.util.UUID

/** A problem that the person can act on. Its message is shown as it is. */
open class UserError(message: String) : Exception(message)

/** The PDF needs a password, or the one given is wrong. */
class PasswordError(message: String) : UserError(message)

const val MAX_PAGES = 2000
const val MAX_FILE_BYTES = 300L * 1024 * 1024
const val MIN_LOCK_PASSWORD_LENGTH = 8
private const val DAMAGED = "This file could not be read as a valid PDF. Try opening and saving it in another app, then use that copy."

/** Tells the screen how far a job is, and stops the job when the person cancels it. */
fun interface Progress {
    /** Called before each step. Throws to stop the job. */
    fun step(done: Int, total: Int)

    companion object {
        val None = Progress { _, _ -> }
    }
}

/** The folder for one tool's files. It is deleted when the person leaves the tool. */
class Workspace(val folder: File) {
    init {
        folder.mkdirs()
    }

    fun newFile(extension: String) = File(folder, "${UUID.randomUUID()}.$extension")

    /** Large files go to storage, not to memory. */
    private fun memory() = MemoryUsageSetting.setupMixed(24L * 1024 * 1024).setTempDir(folder)

    fun newDocument() = PDDocument(memory())

    fun load(file: File, password: String = ""): PDDocument {
        val document = try {
            PDDocument.load(file, password, memory())
        } catch (error: InvalidPasswordException) {
            throw PasswordError(if (password.isEmpty()) "This PDF has a password. Enter it to go on." else "The password did not unlock this PDF.")
        } catch (error: IOException) {
            throw UserError(DAMAGED)
        } catch (error: RuntimeException) {
            throw UserError(DAMAGED)
        }
        try {
            // Such a file opens for reading, but its author limited changes to people who know the password.
            if (document.isEncrypted && password.isEmpty()) {
                throw PasswordError("This PDF is protected against changes. Enter its password to go on.")
            }
            if (document.numberOfPages == 0) throw UserError(DAMAGED)
            if (document.numberOfPages > MAX_PAGES) {
                throw UserError("DocOS supports up to $MAX_PAGES pages per PDF. Split this document into smaller parts and try again.")
            }
            document.isAllSecurityToBeRemoved = true
            return document
        } catch (error: Exception) {
            document.close()
            throw error as? UserError ?: UserError(DAMAGED)
        }
    }

    inline fun <T> open(file: File, action: (PDDocument) -> T): T = load(file).use(action)

    /** Opens [file], changes it, and returns the changed copy. */
    inline fun edit(file: File, action: (PDDocument) -> Unit): File = load(file).use {
        action(it)
        save(it)
    }

    fun save(document: PDDocument): File {
        val output = newFile("pdf")
        document.save(output)
        return output
    }

    /** Checks a file that the person picked. Returns a copy without a password if it had one. */
    fun accept(file: File, password: String): File {
        if (!looksLikePdf(file)) throw UserError("This file does not look like a PDF. Choose another one.")
        return load(file, password).use { if (it.isEncrypted) save(it) else file }
    }

    private fun looksLikePdf(file: File): Boolean {
        val start = ByteArray(1024)
        val length = file.inputStream().use { it.read(start) }
        return length > 0 && String(start, 0, length, Charsets.ISO_8859_1).contains("%PDF")
    }

    fun lock(file: File, password: String, repeated: String): File {
        if (password.isEmpty()) throw UserError("Enter a password.")
        if (password != repeated) throw UserError("Passwords do not match.")
        if (password.length < MIN_LOCK_PASSWORD_LENGTH) {
            throw UserError("Use a password with at least $MIN_LOCK_PASSWORD_LENGTH characters.")
        }
        return edit(file) {
            it.isAllSecurityToBeRemoved = false
            val policy = StandardProtectionPolicy(password, password, AccessPermission())
            policy.encryptionKeyLength = 256
            it.protect(policy)
        }
    }
}

/** A name that every phone and computer accepts, without its extension. */
fun safeName(name: String, fallback: String): String {
    val clean = name.replace(Regex("[\\\\/:*?\"<>|\\p{Cntrl}]"), " ").replace(Regex("\\s+"), " ").trim(' ', '.')
    // Android limits a name to 255 bytes, and a Nepali letter takes 3. Never cut one in half.
    val letters = BreakIterator.getCharacterInstance().apply { setText(clean) }
    var end = 0
    while (true) {
        val next = letters.next()
        if (next == BreakIterator.DONE || next > 100 || clean.substring(0, next).toByteArray().size > MAX_NAME_BYTES) break
        end = next
    }
    return clean.substring(0, end).trim().ifEmpty { fallback }
}

private const val MAX_NAME_BYTES = 200

fun baseName(name: String): String = name.substringBeforeLast('.', name)

fun readableSize(bytes: Long): String = when {
    bytes >= 1024 * 1024 -> String.format(java.util.Locale.getDefault(), "%.1f MB", bytes / 1048576.0)
    else -> "${maxOf(1, bytes / 1024)} KB"
}
