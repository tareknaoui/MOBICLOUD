package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.domain.repository.PeerRepository
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Alimente [PeerAvailabilityEstimator] : un échantillon de la liste des pairs toutes les
 * [PeerAvailabilityEstimator.SAMPLE_PERIOD_MS], persisté après chaque échantillon.
 * Lancé une fois par le service P2P ; tourne jusqu'à l'annulation de sa coroutine.
 */
@Singleton
class PeerAvailabilitySampler @Inject constructor(
    private val peerRepository: PeerRepository,
    private val estimator: PeerAvailabilityEstimator,
    private val store: AvailabilityHistoryStore
) {
    suspend fun run(
        periodMs: Long = PeerAvailabilityEstimator.SAMPLE_PERIOD_MS,
        clockMs: () -> Long = System::currentTimeMillis
    ) {
        runCatching { store.load() }.getOrNull()?.let { estimator.restore(it, clockMs()) }
        while (currentCoroutineContext().isActive) {
            delay(periodMs)
            sampleOnce(clockMs())
        }
    }

    /** Un échantillon ; renvoie vrai s'il a été enregistré (voir [PeerAvailabilityEstimator.observe]). */
    suspend fun sampleOnce(nowMs: Long): Boolean {
        val recorded = estimator.observe(peerRepository.peers.value, nowMs)
        if (recorded) runCatching { store.save(estimator.snapshot()) }
        return recorded
    }
}
