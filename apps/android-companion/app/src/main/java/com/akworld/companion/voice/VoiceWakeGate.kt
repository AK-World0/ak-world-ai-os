package com.akworld.companion.voice

import java.util.Locale

/** Exact word boundaries; cross-script matching is restricted to the first three tokens. */
object VoiceWakeGate {
    private val sounds = mapOf(
        'ا' to "a",
        'آ' to "a",
        'ب' to "b",
        'پ' to "p",
        'ت' to "t",
        'ٹ' to "t",
        'ث' to "s",
        'ج' to "j",
        'چ' to "ch",
        'ح' to "h",
        'خ' to "kh",
        'د' to "d",
        'ڈ' to "d",
        'ذ' to "z",
        'ر' to "r",
        'ڑ' to "r",
        'ز' to "z",
        'ژ' to "z",
        'س' to "s",
        'ش' to "sh",
        'ص' to "s",
        'ض' to "z",
        'ط' to "t",
        'ظ' to "z",
        'ع' to "",
        'غ' to "gh",
        'ف' to "f",
        'ق' to "q",
        'ک' to "k",
        'گ' to "g",
        'ل' to "l",
        'م' to "m",
        'ن' to "n",
        'ں' to "n",
        'و' to "o",
        'ہ' to "h",
        'ھ' to "h",
        'ء' to "",
        'ی' to "i",
        'ے' to "e",
        'अ' to "a",
        'आ' to "a",
        'इ' to "i",
        'ई' to "i",
        'उ' to "u",
        'ऊ' to "u",
        'ए' to "e",
        'ऐ' to "e",
        'ओ' to "o",
        'औ' to "o",
        'क' to "k",
        'ख' to "kh",
        'ग' to "g",
        'घ' to "gh",
        'च' to "ch",
        'ज' to "j",
        'ट' to "t",
        'त' to "t",
        'द' to "d",
        'ड' to "d",
        'न' to "n",
        'प' to "p",
        'ब' to "b",
        'म' to "m",
        'य' to "y",
        'र' to "r",
        'ल' to "l",
        'व' to "v",
        'श' to "sh",
        'स' to "s",
        'ह' to "h",
        'ा' to "a",
        'ि' to "i",
        'ी' to "i",
        'ु' to "u",
        'ू' to "u",
        'े' to "e",
        'ै' to "e",
        'ो' to "o",
        'ौ' to "o",
        '्' to "",
        'ं' to "n"
    )
    private fun normalized(value: String): String = value.lowercase(Locale.ROOT)
        .replace(Regex("[^\\p{L}\\p{N}\\s]"), " ").replace(Regex("\\s+"), " ").trim()
    private fun key(value: String): String = normalized(buildString {
        for (char in value) append(sounds[char] ?: char.toString())
    }).replace(Regex("[aeiou\\s]"), "")

    fun addressed(text: String, configuredNames: List<String>): Boolean {
        val names = configuredNames.map(::normalized).filter { it.length >= 2 }
        val words = " " + normalized(text) + " "
        if (names.any { words.contains(" $it ") }) return true
        val opening = text.trim().split(Regex("\\s+")).take(3).map(::key)
        return names.any { val name = key(it); name.length >= 3 && opening.contains(name) }
    }
}
