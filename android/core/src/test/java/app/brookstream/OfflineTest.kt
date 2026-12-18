package app.brookstream

import org.junit.Assert.*
import org.junit.Test

class OfflineTest {
    private val now = 1800000000L
    @Test fun playedAndOldEpisodesLeave() {
        val fresh = Candidate("new","a",now)
        val old = Candidate("old","b",now-15*86400)
        assertEquals(listOf("new"), selectOffline(listOf(fresh,old, fresh.copy(id="done", done=true, queue=0)),now,6))
        assertEquals(emptyList<String>(),selectOffline(listOf(fresh),now,0))
    }
    @Test fun queueThenPartialThenVariety() {
        val rows = listOf(Candidate("new","a",now), Candidate("second","a",now-1), Candidate("other","b",now-5),
            Candidate("playing","c",1,started=now-1),Candidate("queue","d",1,queue=0))
        assertEquals(listOf("queue","playing","new","other"),selectOffline(rows,now,4))
    }

    @Test fun resumeMustMatchExactRevisionLength() {
        checkRange("bytes 45-99/100",45,100)
        assertThrows(java.io.IOException::class.java) { checkRange("bytes 40-99/100",45,100) }
        assertThrows(java.io.IOException::class.java) { checkRange("bytes 45-101/102",45,100) }
    }
}
