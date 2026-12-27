package io.github.bugwishperer18.docos.ui

import android.os.Build
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat
import io.github.bugwishperer18.docos.R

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

/** What the site has beyond Material's colours, by the names in static/app.css. */
@Immutable
class SiteColors(val blue: Color, val blueDeep: Color, val action: Color, val lineStrong: Color, val warn: Color, val warnWash: Color)

private val LightSite = SiteColors(PanelBlue, Color(0xFF1D448F), Color(0xFF2857B8), Color(0xFFC3CCDC), Color(0xFF805300), Color(0xFFFFF6DF))
private val DarkSite = SiteColors(PanelBlueDark, Color(0xFF183A80), Color(0xFF3565CC), Color(0xFF3A4A6B), Color(0xFFF3C969), Color(0xFF33291A))
private val LocalSite = staticCompositionLocalOf { LightSite }

val site: SiteColors
    @Composable @ReadOnlyComposable get() = LocalSite.current

/** Quieter words on the blue. */
val OnBlueQuiet = Color(0xFFE3EBFF)

val Medium = FontWeight(550)

@OptIn(ExperimentalTextApi::class)
val InstrumentSans = FontFamily(
    listOf(FontWeight.Normal, FontWeight.Medium, Medium, FontWeight.SemiBold).map {
        Font(R.font.instrument_sans, it, variationSettings = FontVariation.Settings(FontVariation.weight(it.weight)))
    },
)

// The sizes of static/app.css, where 1rem is 16.
private fun text(size: Float, line: Float, weight: FontWeight = FontWeight.Normal, spacing: Float = 0f) =
    TextStyle(fontFamily = InstrumentSans, fontSize = size.sp, lineHeight = (size * line).sp, fontWeight = weight, letterSpacing = spacing.em)

private val Type = Typography(
    headlineLarge = text(33.6f, 1.06f, FontWeight.SemiBold, -0.025f),
    headlineSmall = text(24f, 1.2f, FontWeight.SemiBold, -0.015f),
    titleLarge = text(24f, 1.2f, FontWeight.SemiBold, -0.015f),
    titleMedium = text(19.2f, 1.25f, FontWeight.SemiBold, -0.01f),
    titleSmall = text(17f, 1.4f, Medium),
    bodyLarge = text(17f, 1.5f),
    bodyMedium = text(16f, 1.45f),
    bodySmall = text(15.2f, 1.45f),
    labelLarge = text(17f, 1.3f, FontWeight.SemiBold),
    labelMedium = text(15.2f, 1.4f, FontWeight.Medium),
)

private val Corners = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(6.dp),
    medium = RoundedCornerShape(6.dp),
    large = RoundedCornerShape(8.dp),
    extraLarge = RoundedCornerShape(8.dp),
)

/** Light or dark icons in the phone's own bars, to suit what is behind them. */
@Composable
fun SystemBars(blueTop: Boolean, blueBottom: Boolean = false) {
    val view = LocalView.current
    val dark = isSystemInDarkTheme()
    val window = LocalActivity.current?.window ?: return
    SideEffect {
        WindowCompat.getInsetsController(window, view).run {
            isAppearanceLightStatusBars = !dark && !blueTop
            isAppearanceLightNavigationBars = !dark && !blueBottom
        }
        // Android shades the bar behind its three buttons. Nothing scrolls under them on the blue page.
        if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = !blueBottom
        else @Suppress("DEPRECATION") {
            // The same shades that enableEdgeToEdge uses.
            window.navigationBarColor = if (blueBottom) 0 else if (dark) 0x801B1B1B.toInt() else 0xE6FFFFFF.toInt()
        }
    }
}

@Composable
fun DocosTheme(content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    CompositionLocalProvider(LocalSite provides if (dark) DarkSite else LightSite) {
        MaterialTheme(colorScheme = if (dark) Dark else Light, typography = Type, shapes = Corners, content = content)
    }
}
