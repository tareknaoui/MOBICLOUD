package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.domain.models.Peer
import kotlinx.serialization.Serializable
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Disponibilité observée de chaque pair, utilisée par [ParityPolicy] à la place du score
 * composite (0,4 × batterie + 0,4 × durée depuis le démarrage + 0,2 × réseau).
 *
 * Pourquoi : [ParityPolicy] traite la valeur qu'on lui donne comme la probabilité qu'un hôte
 * soit joignable. Le score composite n'en est pas une et vaut exactement 1 pour un téléphone
 * chargé, en Wi-Fi et allumé depuis 24 h : la politique concluait alors qu'un hôte ne tombe
 * jamais et choisissait une seule parité. La simulation de l'étape 5 (R2-1) montre que ce
 * score saturant fait perdre des fichiers, alors qu'une disponibilité observée sur une fenêtre
 * glissante de 7 jours avec un a priori de Laplace (modèle « hist ») tient la cible.
 *
 * Estimation, pour un pair vu joignable `on` fois sur `n` échantillons de la fenêtre :
 *
 *     p̂ = (on + 1) / (n + 2)               a priori de Laplace : 0,5 sans historique
 *     p  = min(p̂, [MAX_AVAILABILITY]) × (1 − [CHURN_MARGIN])
 *
 * - le plafond strictement sous 1 empêche qu'un historique parfait annule la redondance ;
 * - la marge couvre le départ d'un hôte pendant le délai de réparation (5 % de départs par
 *   jour et 12 h de délai : 1 − e^(−0,05 × 0,5) ≈ 0,025).
 *
 * Les échantillons sont pris toutes les [SAMPLE_PERIOD_MS] par [PeerAvailabilitySampler]
 * (« fraction du temps où le pair a été joignable ») et agrégés par heure : au plus
 * 168 compteurs par pair. Thread-safe.
 */
@Singleton
class PeerAvailabilityEstimator @Inject constructor() {

    companion object {
        /** Fenêtre glissante : 7 jours, comme le modèle « hist » de la simulation. */
        const val WINDOW_MS = 7L * 24 * 3600_000L

        /** Période d'échantillonnage : 15 min, le pas de la simulation. */
        const val SAMPLE_PERIOD_MS = 15L * 60_000L

        /** Plafond de la disponibilité estimée, strictement sous 1. */
        const val MAX_AVAILABILITY = 0.99

        /** Marge de churn : probabilité qu'un hôte parte pendant le délai de réparation. */
        const val CHURN_MARGIN = 0.025

        /** A priori de Laplace : Beta(1, 1). */
        private const val PRIOR_ONLINE = 1.0
        private const val PRIOR_TOTAL = 2.0

        private const val BUCKET_MS = 3600_000L
        private const val WINDOW_BUCKETS = WINDOW_MS / BUCKET_MS
    }

    private val lock = Any()

    /** nodeId → compteurs horaires, du plus ancien au plus récent. */
    private val history = HashMap<String, ArrayDeque<HourBucket>>()

    /**
     * Enregistre un échantillon pour tous les pairs suivis : joignable si présent et actif dans
     * [peers], injoignable sinon (y compris un pair sorti de la liste).
     *
     * L'échantillon est ignoré si aucun pair n'est joignable : c'est alors le nœud local qui est
     * isolé, et compter tous les autres absents fausserait leur disponibilité.
     *
     * @return vrai si l'échantillon a été enregistré.
     */
    fun observe(peers: List<Peer>, nowMs: Long): Boolean {
        val reachable = peers.filter { isReachable(it) }.mapTo(HashSet()) { it.identity.nodeId }
        if (reachable.isEmpty()) return false
        val bucket = nowMs / BUCKET_MS
        synchronized(lock) {
            val tracked = history.keys + peers.map { it.identity.nodeId }
            for (nodeId in tracked) {
                val buckets = history.getOrPut(nodeId) { ArrayDeque() }
                val last = buckets.lastOrNull()
                val current = if (last != null && last.hour == bucket) {
                    last
                } else {
                    HourBucket(bucket, 0, 0).also { buckets.addLast(it) }
                }
                current.total += 1
                if (nodeId in reachable) current.online += 1
            }
            prune(bucket)
        }
        return true
    }

    /** Disponibilité estimée de [nodeId] (voir l'en-tête), dans ]0, [MAX_AVAILABILITY]]. */
    fun availability(nodeId: String, nowMs: Long): Double {
        val (online, total) = counts(nodeId, nowMs)
        val raw = (online + PRIOR_ONLINE) / (total + PRIOR_TOTAL)
        return minOf(raw, MAX_AVAILABILITY) * (1.0 - CHURN_MARGIN)
    }

    /** Nombre d'échantillons « joignable » et total de [nodeId] dans la fenêtre. */
    fun counts(nodeId: String, nowMs: Long): Pair<Long, Long> {
        val oldest = nowMs / BUCKET_MS - WINDOW_BUCKETS
        synchronized(lock) {
            val buckets = history[nodeId] ?: return 0L to 0L
            var online = 0L
            var total = 0L
            for (b in buckets) {
                if (b.hour > oldest) {
                    online += b.online
                    total += b.total
                }
            }
            return online to total
        }
    }

    fun snapshot(): AvailabilitySnapshot = synchronized(lock) {
        AvailabilitySnapshot(
            peers = history.mapValues { (_, buckets) -> buckets.map { it.copy() } }
        )
    }

    /** Recharge un historique persisté ; les échantillons déjà pris depuis le démarrage sont conservés. */
    fun restore(snapshot: AvailabilitySnapshot, nowMs: Long) {
        synchronized(lock) {
            for ((nodeId, saved) in snapshot.peers) {
                val merged = (saved.map { it.copy() } + history[nodeId].orEmpty())
                    .groupBy { it.hour }
                    .map { (hour, bs) -> HourBucket(hour, bs.sumOf { it.online }, bs.sumOf { it.total }) }
                    .sortedBy { it.hour }
                history[nodeId] = ArrayDeque(merged)
            }
            prune(nowMs / BUCKET_MS)
        }
    }

    /**
     * Retire les compteurs sortis de la fenêtre, puis oublie les pairs qui n'ont pas été vus
     * joignables une seule fois dans la fenêtre : sans cela, un pair parti pour de bon
     * recevrait un échantillon « injoignable » à chaque relevé et resterait suivi à vie.
     * Un pair oublié qui revient repart de l'a priori.
     */
    private fun prune(currentBucket: Long) {
        val oldest = currentBucket - WINDOW_BUCKETS
        val it = history.entries.iterator()
        while (it.hasNext()) {
            val buckets = it.next().value
            while (buckets.isNotEmpty() && buckets.first().hour <= oldest) buckets.removeFirst()
            if (buckets.none { b -> b.online > 0 }) it.remove()
        }
    }

    /** Joignable : actif et avec une adresse. Le nœud local, s'il figure dans la liste, n'en a pas. */
    private fun isReachable(peer: Peer): Boolean =
        peer.isActive && peer.ipAddress != null && peer.port != null
}

@Serializable
data class HourBucket(
    /** Heure depuis l'époque Unix (ms / 3 600 000). */
    val hour: Long,
    var online: Int,
    var total: Int
)

@Serializable
data class AvailabilitySnapshot(
    val peers: Map<String, List<HourBucket>> = emptyMap()
)

/** Persistance de l'historique, pour qu'un redémarrage ne remette pas tous les pairs à 0,5. */
interface AvailabilityHistoryStore {
    suspend fun load(): AvailabilitySnapshot?
    suspend fun save(snapshot: AvailabilitySnapshot)
}
