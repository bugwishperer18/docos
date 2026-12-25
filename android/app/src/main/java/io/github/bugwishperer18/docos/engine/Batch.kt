package io.github.bugwishperer18.docos.engine

import java.io.File
import java.util.concurrent.CancellationException
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

const val MAX_BATCH_FILES = 25

/** One finished file and the name to save it under. */
data class Output(val name: String, val file: File)

class BatchResult(val outputs: List<Output>, val failures: List<Pair<String, String>>)

/** Runs [job] on each file. A file that fails is reported and does not stop the others. */
fun Workspace.batch(files: List<Output>, progress: Progress, job: (Output) -> List<Output>): BatchResult {
    if (files.isEmpty()) throw UserError("Add at least one PDF.")
    if (files.size > MAX_BATCH_FILES) throw UserError("A batch can have up to $MAX_BATCH_FILES files.")
    val outputs = mutableListOf<Output>()
    val failures = mutableListOf<Pair<String, String>>()
    val report = StringBuilder("file,result\n")
    files.forEachIndexed { index, file ->
        progress.step(index, files.size)
        val problem = try {
            outputs += job(file)
            null
        } catch (error: UserError) {
            error.message
        } catch (error: CancellationException) {
            throw error
        } catch (error: Exception) {
            "DocOS could not process this file."
        } catch (error: OutOfMemoryError) {
            "This file is too large for the memory on this phone."
        }
        if (problem != null) failures += file.name to problem
        report.append(csv(file.name)).append(',').append(csv(problem ?: "done")).append('\n')
    }
    if (outputs.isEmpty()) throw UserError(failures.first().second)
    if (failures.isNotEmpty()) outputs += Output("docos-batch-report.csv", newFile("csv").apply { writeText(report.toString()) })
    return BatchResult(uniqueNames(outputs), failures)
}

private fun csv(value: String): String {
    // A spreadsheet runs a cell that starts with one of these as a formula.
    val safe = if (value.firstOrNull() in listOf('=', '+', '-', '@')) "'$value" else value
    return "\"${safe.replace("\"", "\"\"")}\""
}

fun uniqueNames(outputs: List<Output>): List<Output> {
    val used = mutableSetOf<String>()
    return outputs.map { output ->
        var name = output.name
        var number = 2
        while (!used.add(name.lowercase())) name = "${baseName(output.name)}-${number++}.${output.name.substringAfterLast('.')}"
        output.copy(name = name)
    }
}

fun Workspace.zip(outputs: List<Output>): File {
    val file = newFile("zip")
    ZipOutputStream(file.outputStream().buffered()).use { zip ->
        for (output in uniqueNames(outputs)) {
            zip.putNextEntry(ZipEntry(output.name))
            output.file.inputStream().use { it.copyTo(zip) }
            zip.closeEntry()
        }
    }
    return file
}
