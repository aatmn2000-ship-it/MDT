package com.institution.medmdt.user.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val ClinicalBlue = Color(0xFF1F6FEB)
private val Ink = Color(0xFF16212E)
private val MutedGrey = Color(0xFF62707F)
private val Surface = Color(0xFFF5F7FA)
private val ClinicalRed = Color(0xFFB42318)
private val ClinicalAmber = Color(0xFFB8860B)
private val ClinicalGreen = Color(0xFF1F9254)

val MdtColors = lightColorScheme(
    primary = ClinicalBlue,
    onPrimary = Color.White,
    background = Surface,
    surface = Color.White,
    onSurface = Ink,
    onSurfaceVariant = MutedGrey,
    error = ClinicalRed,
)

object MdtPalette {
    // Explicitly typed and qualified: `val Ok = Ok` resolved to the property
    // itself rather than the file-level private val (recursive type error).
    val Ok: Color = ClinicalGreen
    val Warning: Color = ClinicalAmber
    val Danger: Color = ClinicalRed
    val Muted: Color = MutedGrey
}

@Composable
fun MdtTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MdtColors,
        typography = Typography(),
        content = content,
    )
}
