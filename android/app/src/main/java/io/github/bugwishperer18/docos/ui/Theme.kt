package io.github.bugwishperer18.docos.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

// The same colours as static/app.css.
val PanelBlue = Color(0xFF2857B8)
val PanelBlueDark = Color(0xFF2350AB)
val Sun = Color(0xFFFFD667)

private val Light = lightColorScheme(
    primary = Color(0xFF2857B8), onPrimary = Color.White,
    primaryContainer = Color(0xFFEEF3FE), onPrimaryContainer = Color(0xFF141C2E),
    secondary = Color(0xFF2857B8), onSecondary = Color.White,
    secondaryContainer = Color(0xFFEEF3FE), onSecondaryContainer = Color(0xFF1D448F),
    tertiary = Color(0xFF17694A), onTertiary = Color.White,
    tertiaryContainer = Color(0xFFECF7F1), onTertiaryContainer = Color(0xFF17694A),
    background = Color.White, onBackground = Color(0xFF141C2E),
    surface = Color.White, onSurface = Color(0xFF141C2E),
    surfaceVariant = Color(0xFFF4F6FA), onSurfaceVariant = Color(0xFF56607A),
    surfaceContainerLowest = Color.White, surfaceContainerLow = Color.White, surfaceContainer = Color.White,
    surfaceContainerHigh = Color.White, surfaceContainerHighest = Color(0xFFF4F6FA),
    outline = Color(0xFF7C879E), outlineVariant = Color(0xFFE0E5EE),
    error = Color(0xFFB42318), onError = Color.White,
    errorContainer = Color(0xFFFFF1EF), onErrorContainer = Color(0xFFB42318),
)

private val Dark = darkColorScheme(
    primary = Color(0xFF94B5FF), onPrimary = Color(0xFF111A2E),
    primaryContainer = Color(0xFF1B2A4B), onPrimaryContainer = Color(0xFFEDF1F8),
    secondary = Color(0xFF94B5FF), onSecondary = Color(0xFF111A2E),
    secondaryContainer = Color(0xFF1B2A4B), onSecondaryContainer = Color(0xFF94B5FF),
    tertiary = Color(0xFF7FD6AD), onTertiary = Color(0xFF111A2E),
    tertiaryContainer = Color(0xFF14302A), onTertiaryContainer = Color(0xFF7FD6AD),
    background = Color(0xFF111A2E), onBackground = Color(0xFFEDF1F8),
    surface = Color(0xFF111A2E), onSurface = Color(0xFFEDF1F8),
    surfaceVariant = Color(0xFF17223A), onSurfaceVariant = Color(0xFFA9B4C9),
    surfaceContainerLowest = Color(0xFF111A2E), surfaceContainerLow = Color(0xFF111A2E), surfaceContainer = Color(0xFF17223A),
    surfaceContainerHigh = Color(0xFF17223A), surfaceContainerHighest = Color(0xFF1B2A4B),
    outline = Color(0xFF7787A8), outlineVariant = Color(0xFF26334F),
    error = Color(0xFFFF9D94), onError = Color(0xFF111A2E),
    errorContainer = Color(0xFF38201F), onErrorContainer = Color(0xFFFF9D94),
)

private val Type = Typography(
    headlineLarge = TextStyle(fontSize = 30.sp, lineHeight = 34.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.02).em),
    titleLarge = TextStyle(fontSize = 20.sp, lineHeight = 26.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.01).em),
    titleMedium = TextStyle(fontSize = 16.sp, lineHeight = 22.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 24.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    labelLarge = TextStyle(fontSize = 15.sp, lineHeight = 20.sp, fontWeight = FontWeight.SemiBold),
    bodySmall = TextStyle(fontSize = 13.sp, lineHeight = 18.sp),
)

private val Corners = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(6.dp),
    medium = RoundedCornerShape(8.dp),
    large = RoundedCornerShape(8.dp),
    extraLarge = RoundedCornerShape(8.dp),
)

@Composable
fun DocosTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light, typography = Type, shapes = Corners, content = content)
}
