package app.brookstream

/**
 * Private items: anything with an id starting [PREFIX] (a preview streamed from a server, say) keeps no
 * progress, no skips, no "finished" mark and no saved queue (PlaybackService), and isn't remembered by VideoActivity.
 */
object PrivateStream {
    const val PREFIX = "stream:"

    fun isPrivate(id: String?) = id?.startsWith(PREFIX) == true

    /**
     * Why the phone can't play a video file, judged from its file name, or null when it should play. With FFmpeg in the
     * player every common audio track works (DTS, TrueHD, AC3), and the phone decodes H.264, HEVC (10-bit too), VP9 and
     * AV1, so what's left is video it has no decoder for and disc layouts that aren't one playable file.
     */
    fun cantPlay(name: String): String? {
        val n = " " + name.replace(Regex("[._\\[\\]()-]"), " ") + " "
        fun has(re: String) = Regex(re, RegexOption.IGNORE_CASE).containsMatchIn(n)
        return when {
            has("\\b(vc ?1|wmv|asf)\\b") -> "VC-1/WMV video"
            has("\\bmpeg ?2\\b|\\bdvdr\\b|\\bdvd ?9\\b|\\bdvd ?5\\b|\\bvideo ts\\b") -> "MPEG-2 (DVD) video"
            has("\\b(iso|bdmv|bd ?25|bd ?50|complete (uhd )?bluray|m2ts)\\b") -> "a Blu-ray disc image"
            has("\\brmvb?\\b") -> "RealMedia video"
            // Dolby Vision with no HDR10 base layer (profile 5, most WEB "DV" releases) needs a Dolby decoder.
            has("\\b(dv|dovi|dolby ?vision)\\b") && !has("\\bhdr(10)?\\+?\\b") -> "Dolby Vision only (no HDR10)"
            else -> null
        }
    }
}
