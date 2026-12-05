package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.domain.models.DiscoverySource
import com.mobicloud.domain.models.NodeIdentity
import com.mobicloud.domain.models.Peer
import com.mobicloud.domain.repository.PeerRepository
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PeerAvailabilityEstimatorTest {

    private val step = PeerAvailabilityEstimator.SAMPLE_PERIOD_MS
    private val margin = 1.0 - PeerAvailabilityEstimator.CHURN_MARGIN
    private val t0 = 1_800_000_000_000L          // instant arbitraire (2027)

    private fun peer(id: String, active: Boolean = true, ip: String? = "10.0.0.1") = Peer(
        identity = NodeIdentity(id, ByteArray(65), reliabilityScore = 1.0f),
        lastSeenTimestampMs = 0L,
        source = DiscoverySource.RELAY_HA,
        ipAddress = ip,
        port = if (ip != null) 9000 else null,
        isActive = active
    )

    @Test
    fun `sans historique - a priori de Laplace 0_5 moins la marge`() {
        val e = PeerAvailabilityEstimator()
        assertEquals(0.5 * margin, e.availability("inconnu", t0), 1e-12)
    }

    @Test
    fun `fraction observée avec a priori de Laplace`() {
        val e = PeerAvailabilityEstimator()
        // A joignable 6 fois sur 8 ; B toujours là (pour que chaque échantillon compte).
        repeat(8) { i ->
            val peers = listOf(peer("B")) + if (i < 6) listOf(peer("A")) else emptyList()
            assertTrue(e.observe(peers, t0 + i * step))
        }
        val now = t0 + 8 * step
        assertEquals(6L to 8L, e.counts("A", now))
        assertEquals((6 + 1.0) / (8 + 2.0) * margin, e.availability("A", now), 1e-12)
    }

    @Test
    fun `un historique parfait reste strictement sous 1`() {
        val e = PeerAvailabilityEstimator()
        repeat(7 * 96) { i -> e.observe(listOf(peer("A")), t0 + i * step) }
        val p = e.availability("A", t0 + 7 * 96 * step)
        assertEquals(PeerAvailabilityEstimator.MAX_AVAILABILITY * margin, p, 1e-12)
        assertTrue(p < 1.0)
        // Conséquence : avec k = 4, une seule parité ne suffit plus jamais.
        val d = ParityPolicy.minimalParity(List(20) { p }, k = 4)
        assertTrue("m = ${d.parity}", d.parity >= 2)
        assertTrue(d.targetMet)
    }

    @Test
    fun `un pair inactif ou sorti de la liste compte comme injoignable`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A"), peer("B"), peer("C")), t0)
        e.observe(listOf(peer("A"), peer("B", active = false)), t0 + step)   // C a disparu
        val now = t0 + 2 * step
        assertEquals(2L to 2L, e.counts("A", now))
        assertEquals(1L to 2L, e.counts("B", now))
        assertEquals(1L to 2L, e.counts("C", now))
    }

    @Test
    fun `échantillon ignoré quand aucun pair n est joignable (nœud local isolé)`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A")), t0)
        assertFalse(e.observe(emptyList(), t0 + step))
        assertFalse(e.observe(listOf(peer("A", active = false)), t0 + 2 * step))
        // Le nœud local (sans adresse) ne suffit pas à rendre l'échantillon valide.
        assertFalse(e.observe(listOf(peer("self", ip = null)), t0 + 3 * step))
        assertEquals(1L to 1L, e.counts("A", t0 + 4 * step))
    }

    @Test
    fun `les échantillons de plus de 7 jours sortent de la fenêtre`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A")), t0)
        e.observe(listOf(peer("A"), peer("B")), t0 + step)
        e.observe(listOf(peer("B")), t0 + 2 * step)                         // A absent
        val later = t0 + PeerAvailabilityEstimator.WINDOW_MS + 3600_000L
        e.observe(listOf(peer("A"), peer("B")), later)
        // Seul l'échantillon de `later` reste : les trois premiers ont plus de 7 jours.
        assertEquals(1L to 1L, e.counts("A", later))
    }

    @Test
    fun `un pair jamais vu joignable en 7 jours est oublié`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A"), peer("B")), t0)
        val later = t0 + PeerAvailabilityEstimator.WINDOW_MS + 3600_000L
        e.observe(listOf(peer("B")), later)
        assertFalse("A" in e.snapshot().peers)
        assertEquals(0L to 0L, e.counts("A", later))
        assertEquals(0.5 * margin, e.availability("A", later), 1e-12)
        // B, vu joignable, reste suivi.
        assertTrue("B" in e.snapshot().peers)
    }

    @Test
    fun `un pair vu une seule fois inactif n est pas suivi`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A"), peer("B", active = false)), t0)
        assertFalse("B" in e.snapshot().peers)
    }

    @Test
    fun `snapshot JSON puis restore redonne la même estimation`() {
        val e = PeerAvailabilityEstimator()
        repeat(10) { i -> e.observe(listOf(peer("B")) + if (i % 2 == 0) listOf(peer("A")) else emptyList(), t0 + i * step) }
        val json = Json.encodeToString(AvailabilitySnapshot.serializer(), e.snapshot())
        val restored = PeerAvailabilityEstimator()
        restored.restore(Json.decodeFromString(AvailabilitySnapshot.serializer(), json), t0 + 10 * step)
        val now = t0 + 10 * step
        assertEquals(e.counts("A", now), restored.counts("A", now))
        assertEquals(e.availability("A", now), restored.availability("A", now), 0.0)
    }

    @Test
    fun `restore fusionne avec les échantillons pris depuis le démarrage`() {
        val before = PeerAvailabilityEstimator()
        before.observe(listOf(peer("A")), t0)
        val saved = before.snapshot()

        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A")), t0 + 1000)          // même heure que l'échantillon sauvegardé
        e.restore(saved, t0 + 2000)
        assertEquals(2L to 2L, e.counts("A", t0 + 2000))
    }

    @Test
    fun `snapshot est une copie indépendante`() {
        val e = PeerAvailabilityEstimator()
        e.observe(listOf(peer("A")), t0)
        val snap = e.snapshot()
        e.observe(listOf(peer("A")), t0 + step)
        assertEquals(1, snap.peers.getValue("A").sumOf { it.total })
    }

    @Test
    fun `sampler - un échantillon est enregistré et persisté`() = runTest {
        val repo = mockk<PeerRepository>()
        every { repo.peers } returns MutableStateFlow(listOf(peer("A")))
        val store = object : AvailabilityHistoryStore {
            var saved: AvailabilitySnapshot? = null
            override suspend fun load(): AvailabilitySnapshot? = null
            override suspend fun save(snapshot: AvailabilitySnapshot) { saved = snapshot }
        }
        val estimator = PeerAvailabilityEstimator()
        val sampler = PeerAvailabilitySampler(repo, estimator, store)

        assertTrue(sampler.sampleOnce(t0))
        assertNotNull(store.saved)
        assertEquals(1L to 1L, estimator.counts("A", t0))
    }

    @Test
    fun `sampler - rien n est persisté quand l échantillon est ignoré`() = runTest {
        val repo = mockk<PeerRepository>()
        every { repo.peers } returns MutableStateFlow(emptyList())
        var saves = 0
        val store = object : AvailabilityHistoryStore {
            override suspend fun load(): AvailabilitySnapshot? = null
            override suspend fun save(snapshot: AvailabilitySnapshot) { saves++ }
        }
        val sampler = PeerAvailabilitySampler(repo, PeerAvailabilityEstimator(), store)
        assertFalse(sampler.sampleOnce(t0))
        assertEquals(0, saves)
    }
}
