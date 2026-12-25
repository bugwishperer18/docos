package io.github.bugwishperer18.docos

import android.app.Application
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import java.io.File

class DocosApp : Application() {
    override fun onCreate() {
        super.onCreate()
        PDFBoxResourceLoader.init(this)
        // Nothing outlives the visit it belongs to, even if Android stopped the app in the middle of a job.
        // A scan is the exception while the camera app is open. DocosModel picks it up again, or deletes it.
        if (!File(cacheDir, OPEN_SCAN).exists()) listOf("work", "share").forEach { File(cacheDir, it).deleteRecursively() }
    }
}
