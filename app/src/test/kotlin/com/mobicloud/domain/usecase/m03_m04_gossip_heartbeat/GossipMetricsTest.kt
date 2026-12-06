package com.mobicloud.domain.usecase.m03_m04_gossip_heartbeat

import com.mobicloud.domain.usecase.m03_m04_gossip_heartbeat.GossipMetrics.Direction
import com.mobicloud.domain.usecase.m03_m04_gossip_heartbeat.GossipMetrics.Kind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class GossipMetricsTest {

    private fun fields(detail: String) =
        detail.split(';').associate { it.substringBefore('=') to it.substringAfter('=') }

    @Test
    fun `no window before activity nor before the window length`() {
        val m = GossipMetrics(windowMs = 60_000)
        assertNull(m.drainIfDue(1_000_000))
        m.round(1_000)
        assertNull(m.drainIfDue(60_999))
        val w = m.drainIfDue(61_000)!!
        assertEquals(1_000, w.startMs)
        assertEquals(1L, w.rounds)
        assertEquals("60000", fields(w.detail)["window_ms"])
    }

    @Test
    fun `counters are summed per kind and direction then reset`() {
        val m = GossipMetrics(windowMs = 10)
        m.message(Kind.BLOOM, Direction.TX, 100, nowMs = 0)
        m.message(Kind.BLOOM, Direction.TX, 120, nowMs = 1)
        m.message(Kind.DELTA_REQ, Direction.RX, 300, entries = 4, nowMs = 2)
        m.message(Kind.DELTA_RESP, Direction.TX, 50, entries = 1, nowMs = 3)
        m.inSync(4); m.antiEntropy(5); m.learned(6); m.learned(7)

        val w = m.drainIfDue(10)!!
        val f = fields(w.detail)
        assertEquals(570L, w.totalBytes)
        assertEquals("220", f["tx_bloom_b"]); assertEquals("2", f["tx_bloom_n"])
        assertEquals("300", f["rx_req_b"]); assertEquals("1", f["rx_req_n"])
        assertEquals("50", f["tx_resp_b"]); assertEquals("0", f["rx_bloom_n"])
        assertEquals("1", f["entries_tx"]); assertEquals("4", f["entries_rx"])
        assertEquals("1", f["in_sync"]); assertEquals("1", f["anti_entropy"]); assertEquals("2", f["learned"])

        assertNull("remis à zéro", m.drainIfDue(1_000))
        m.round(2_000)
        assertEquals("0", fields(m.drainIfDue(2_010)!!.detail)["tx_bloom_b"])
    }
}
