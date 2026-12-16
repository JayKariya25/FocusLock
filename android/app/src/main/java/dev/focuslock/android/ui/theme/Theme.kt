package dev.focuslock.android.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Same palette as the dashboard (Tailwind indigo / amber / emerald / slate).
val Indigo600 = Color(0xFF4F46E5)
val Indigo400 = Color(0xFF818CF8)
val Amber500 = Color(0xFFF59E0B)
val Emerald600 = Color(0xFF059669)
val Emerald400 = Color(0xFF34D399)
val Red600 = Color(0xFFDC2626)

private val Light = lightColorScheme(
    primary = Indigo600,
    onPrimary = Color.White,
    secondary = Amber500,
    tertiary = Emerald600,
    error = Red600,
    background = Color(0xFFF8FAFC),
    surface = Color.White,
    surfaceVariant = Color(0xFFF1F5F9),
    onSurfaceVariant = Color(0xFF475569),
)

private val Dark = darkColorScheme(
    primary = Indigo400,
    onPrimary = Color(0xFF1E1B4B),
    secondary = Amber500,
    tertiary = Emerald400,
    error = Color(0xFFF87171),
    background = Color(0xFF020617),
    surface = Color(0xFF0F172A),
    surfaceVariant = Color(0xFF1E293B),
    onSurfaceVariant = Color(0xFF94A3B8),
)

@Composable
fun FocusLockTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) Dark else Light, content = content)
}
