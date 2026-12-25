package io.github.bugwishperer18.docos

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.material3.Surface
import io.github.bugwishperer18.docos.ui.DocosTheme
import io.github.bugwishperer18.docos.ui.HomeScreen
import io.github.bugwishperer18.docos.ui.ToolScreen

class MainActivity : ComponentActivity() {
    private val model: DocosModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) model.receive(intent) else model.comeBack()
        setContent {
            DocosTheme {
                Surface {
                    val tool = model.tool
                    if (tool == null) HomeScreen(model) else ToolScreen(model, tool)
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        model.receive(intent)
    }
}
