package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.domain.models.ErasureParameters
import com.mobicloud.domain.models.Peer
import com.mobicloud.domain.repository.PeerRepository
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withTimeout
import javax.inject.Inject
import kotlin.math.ln
import kotlin.random.Random

/**
 * Erreurs métier typées retournées par [SelectOptimalPeersUseCase].
 * Permettent à l'appelant de distinguer les cas d'échec et d'afficher un message ciblé.
 */
sealed class PeerSelectionException(message: String) : Exception(message) {
    /** paramètre baseK invalide (zéro ou négatif). */
    class InvalidBaseK(baseK: Int) :
        PeerSelectionException("baseK doit être > 0, reçu : $baseK")

    /** Pas assez de nœuds capables de stocker un fragment. */
    class InsufficientCapableNodes(required: Int, available: Int) :
        PeerSelectionException(
            "Pas assez de nœuds avec suffisamment d'espace libre. " +
            "Requis : $required, Disponibles : $available"
        )

    /** Impossible d'assurer la moindre redondance (n>=1) avec les nœuds présents. */
    class InsufficientRedundancyNodes(available: Int, baseK: Int) :
        PeerSelectionException(
            "Impossible d'assurer une redondance minimale : $available nœud(s) capable(s) " +
            "disponible(s), K=$baseK requis + au moins 1 nœud de parité."
        )

    /** Le Flow de pairs n'a pas émis dans le délai imparti. */
    class PeerFlowTimeout :
        PeerSelectionException("Timeout : aucune liste de pairs reçue dans les 5 secondes.")

    /** Cible de disponibilité hors d'atteinte avec les hôtes présents (mode refus uniquement). */
    class AvailabilityTargetNotMet(val estimated: Double, val target: Double) :
        PeerSelectionException(
            "Disponibilité estimée ${"%.4f".format(estimated)} sous la cible ${"%.4f".format(target)} : " +
            "pas assez d'hôtes assez disponibles."
        )
}

data class OptimalPeersResult(
    val params: ErasureParameters,
    val selectedPeers: List<Peer>,
    /** Disponibilité estimée du fichier (voir [ParityPolicy]) ; null si inconnue. */
    val estimatedAvailability: Double? = null,
    /** Faux si la cible n'a pas pu être atteinte (trop peu d'hôtes ou plafond de surcoût). */
    val availabilityTargetMet: Boolean = true
)

/**
 * Choix des hôtes et de la parité d'un fichier.
 *
 * - Probabilité de chaque hôte : disponibilité observée ([PeerAvailabilityEstimator]), et non
 *   plus le score composite batterie / uptime / réseau, qui n'est pas une probabilité et
 *   sature à 1 (une seule parité, pertes de fichiers : simulation de l'étape 5).
 * - Placement : tirage pondéré par la disponibilité (Efraimidis–Spirakis) au lieu des
 *   k + m hôtes les mieux classés, qui recevaient un fragment de chaque fichier (R2-9 :
 *   charge de 1,00 fragment par fichier sur le premier). Si ce tirage manque la cible alors
 *   que les mieux classés l'atteignent, on garde les mieux classés : la disponibilité prime.
 * - Cible non atteinte : meilleur effort signalé par [OptimalPeersResult.availabilityTargetMet],
 *   ou refus ([PeerSelectionException.AvailabilityTargetNotMet]) si `refuseBelowTarget`.
 */
class SelectOptimalPeersUseCase @Inject constructor(
    private val peerRepository: PeerRepository,
    private val availabilityEstimator: PeerAvailabilityEstimator
) {
    companion object {
        private const val PEER_FLOW_TIMEOUT_MS = 5_000L
    }

    /** Disponibilité visée par fichier (voir [ParityPolicy]). */
    internal var targetAvailability: Double = ParityPolicy.DEFAULT_TARGET_AVAILABILITY

    /** Source d'aléa du placement (remplaçable en test). */
    internal var random: Random = Random.Default

    /** Horloge (remplaçable en test). */
    internal var clockMs: () -> Long = System::currentTimeMillis

    suspend operator fun invoke(
        fileSizeBytes: Long,
        baseK: Int = ParityPolicy.DEFAULT_K,
        // MODE TEST UNIQUEMENT : autorise un meme pair a recevoir plusieurs fragments
        // (round-robin) si le nombre de pairs est insuffisant pour une distribution 1:1.
        // CASSE la garantie de redondance Reed-Solomon -- si un pair a 2 fragments et meurt,
        // 2 fragments perdus, reconstruction impossible. Default false = production stricte.
        allowDuplicatePeers: Boolean = false,
        // Vrai : échoue (AvailabilityTargetNotMet) plutôt que d'envoyer sous la cible.
        refuseBelowTarget: Boolean = false
    ): Result<OptimalPeersResult> = runCatching {
        // k = ParityPolicy.DEFAULT_K (4, valeur du mémoire) ; il faut au moins k + 1 hôtes.
        // Déféré 3 : guard baseK <= 0 → division par zéro évitée
        if (baseK <= 0) throw PeerSelectionException.InvalidBaseK(baseK)
        if (fileSizeBytes < 0L) throw IllegalArgumentException("fileSizeBytes ne peut pas être négatif, reçu : $fileSizeBytes")

        // Déféré 1 : timeout sur peers.first() pour ne pas bloquer indéfiniment
        // [P12-Fix] Attraper aussi NoSuchElementException : si le Flow se complète sans émettre,
        // first() lève NoSuchElementException, non couverte par le catch TimeoutCancellationException.
        val activePeers = try {
            withTimeout(PEER_FLOW_TIMEOUT_MS) {
                peerRepository.peers.first()
            }.filter { it.isActive }
        } catch (e: kotlinx.coroutines.TimeoutCancellationException) {
            throw PeerSelectionException.PeerFlowTimeout()
        } catch (e: NoSuchElementException) {
            throw PeerSelectionException.PeerFlowTimeout()
        }

        // BUG-FIX 2026-05-09 : Bully peut ajouter le nœud LOCAL dans peerRepository (pour
        // marquer isSuperPair=true localement) avec ipAddress=null/port=null car ces champs
        // ne sont pas connus du use-case Bully. De meme, un COORDINATOR recu d'un pair distant
        // ne mettait pas a jour son IP. Resultat : des pairs sans IP/port se retrouvaient dans
        // peerRepository et SelectOptimalPeers les choisissait pour la distribution -> sendBlock
        // tentait de se connecter a "null:null" et le fragment restait coince.
        // Filtrage defensif ici : un pair sans IP ou port n'est pas distribuable, on l'exclut.
        val reachablePeers = activePeers.filter { it.ipAddress != null && it.port != null }

        // [P9-Fix] Fichier vide → fragmentSize=0 → blocs vides envoyés à l'erasure coding.
        if (fileSizeBytes == 0L) throw IllegalArgumentException("fileSizeBytes ne peut pas être zéro : fichier vide")

        // Taille approximative d'un fragment
        // [P10-Fix] Éviter l'overflow de (fileSizeBytes + baseK - 1) si fileSizeBytes ≈ Long.MAX_VALUE.
        val fragmentSize = if (fileSizeBytes > Long.MAX_VALUE - baseK + 1) {
            fileSizeBytes / baseK
        } else {
            (fileSizeBytes + baseK - 1) / baseK
        }

        // Filtrer selon la capacité :
        // - Les pairs avec freeStorageBytes > 0 sont filtrés normalement (Marge 100 Mo + taille fragment).
        // - Les pairs avec freeStorageBytes == 0 ont une capacité INCONNUE (anciens peers sans le champ)
        //   → on les inclut de façon optimiste pour ne pas les exclure pendant la montée de version.
        val MIN_FREE_BYTES = 100L * 1024 * 1024
        val requiredSpace = fragmentSize + MIN_FREE_BYTES

        val capablePeers = reachablePeers.filter {
            it.freeStorageBytes == 0L || it.freeStorageBytes >= requiredSpace
        }
        
        // Déféré 4 : exception typée au lieu d'IllegalStateException générique
        // En mode allowDuplicatePeers, on accepte des qu'on a >= 1 pair (round-robin compense).
        val minRequired = if (allowDuplicatePeers) 1 else baseK
        if (capablePeers.size < minRequired) {
            throw PeerSelectionException.InsufficientCapableNodes(
                required = minRequired,
                available = capablePeers.size
            )
        }
        
        // Disponibilité observée de chaque hôte candidat (voir PeerAvailabilityEstimator).
        val now = clockMs()
        val availability = capablePeers.associate {
            it.identity.nodeId to availabilityEstimator.availability(it.identity.nodeId, now)
        }
        fun p(peer: Peer): Double = availability.getValue(peer.identity.nodeId)

        // Ordre « mieux classés d'abord » (égalités départagées par nodeId : déterministe).
        val sortedPeers = capablePeers.sortedWith(
            compareByDescending<Peer> { p(it) }.thenBy { it.identity.nodeId }
        )

        // Parité dérivée d'une disponibilité cible (voir ParityPolicy) au lieu des anciens
        // seuils 0.5 / 0.8 sur le maillon faible : plus petit m tel que
        // P(au moins K des K+m hôtes joignables) ≥ targetAvailability, avec les disponibilités
        // des hôtes qui seront choisis, et un surcoût borné à ×3 (m ≤ 2K).
        val availableNodes = sortedPeers.size
        val maxParity = ParityPolicy.defaultMaxParity(baseK)
        fun decide(order: List<Peer>) = ParityPolicy.minimalParity(
            rankedScores = order.map { p(it) },
            k = baseK,
            target = targetAvailability,
            maxParity = maxParity
        )

        val (order, decision) = when {
            availableNodes > baseK -> {
                val best = decide(sortedPeers)
                val spreadOrder = weightedRandomOrder(capablePeers, ::p)
                val spread = decide(spreadOrder)
                // Le tirage pondéré est retenu s'il atteint la cible ; sinon les mieux classés.
                if (spread.targetMet || !best.targetMet && spread.estimatedAvailability >= best.estimatedAvailability) {
                    spreadOrder to spread
                } else {
                    sortedPeers to best
                }
            }
            // Mode test : les fragments sont répartis en round-robin ; on évalue la même
            // répartition (estimation optimiste, deux fragments sur un pair ne sont pas indépendants).
            allowDuplicatePeers -> {
                val slots = List(baseK + maxParity) { i -> sortedPeers[i % availableNodes] }
                slots to decide(slots)
            }
            else -> throw PeerSelectionException.InsufficientRedundancyNodes(
                available = availableNodes,
                baseK = baseK
            )
        }
        if (refuseBelowTarget && !decision.targetMet) {
            throw PeerSelectionException.AvailabilityTargetNotMet(
                estimated = decision.estimatedAvailability,
                target = targetAvailability
            )
        }
        val finalN = decision.parity

        // Sélection finale. En mode duplication, `order` est déjà la répartition round-robin
        // (ATTENTION : 2 fragments sur le même pair = perte simultanée si ce pair tombe).
        val totalFragments = baseK + finalN
        val finalSelectedPeers = order.take(totalFragments)
        val finalParams = ErasureParameters(k = baseK, n = finalN)

        OptimalPeersResult(
            params = finalParams,
            selectedPeers = finalSelectedPeers,
            estimatedAvailability = decision.estimatedAvailability,
            availabilityTargetMet = decision.targetMet
        )
    }

    /**
     * Ordre aléatoire sans remise où un hôte de poids w passe devant avec une probabilité
     * proportionnelle à w (Efraimidis–Spirakis : clé ln(u) / w, triée décroissante).
     */
    private fun weightedRandomOrder(peers: List<Peer>, weight: (Peer) -> Double): List<Peer> =
        peers.map { peer ->
            val u = 1.0 - random.nextDouble()           // dans ]0, 1]
            peer to ln(u) / weight(peer).coerceAtLeast(1e-9)
        }.sortedByDescending { it.second }.map { it.first }
}
