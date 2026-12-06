package com.mobicloud.domain.usecase.m10_election

import com.mobicloud.domain.models.ElectionMessageType
import com.mobicloud.domain.models.ElectionPayload
import com.mobicloud.domain.models.NodeIdentity
import com.mobicloud.domain.models.SuperPairElection
import com.mobicloud.domain.models.electionSignedBytes
import com.mobicloud.domain.repository.IElectionNetworkClient
import com.mobicloud.domain.repository.ITrustScoreProvider
import com.mobicloud.domain.repository.NodeSettingsRepository
import com.mobicloud.domain.repository.PeerRepository
import com.mobicloud.domain.repository.SecurityRepository
import com.mobicloud.domain.usecase.m11_join.MarkSelfAsSuperPairUseCase
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.firstOrNull
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.transformLatest
import kotlinx.coroutines.withTimeoutOrNull
import javax.inject.Inject

/**
 * UseCase implémentant le protocole d'élection Bully.
 *
 * Surveille de manière réactive l'absence de Super-Pair pendant 5 secondes
 * consécutives avant de déclencher le protocole (AC1 — monitoring réactif via StateFlow).
 *
 * Story 12.1 : [locationRepository] supprimé — le COORDINATOR ne transporte plus de GPS.
 * Le clusterId est attribué par JOIN_ACCEPT ou BullySolo (getClusterIdOnce()).
 */
class RunBullyElectionUseCase @Inject constructor(
    private val peerRepository: PeerRepository,
    private val securityRepository: SecurityRepository,
    private val trustScoreProvider: ITrustScoreProvider,
    private val networkClient: IElectionNetworkClient,
    private val electionStateManager: ElectionStateManager,
    private val nodeSettingsRepository: NodeSettingsRepository,
    private val markSelfAsSuperPairUseCase: MarkSelfAsSuperPairUseCase,
    private val defaultDispatcher: CoroutineDispatcher = Dispatchers.Default
) {
    companion object {
        // Réduit 20s→6s : la latence relay HA ≤ 5s, 6s suffit pour filtrer les
        // fausses détections SP-absent. Gain : convergence ~14s plus rapide en démo.
        const val MONITORING_WINDOW_MS = 6_000L
        // Réduit 45s→20s : le relay Render warm répond en < 5s, cold-start ≤ 40s.
        // Si aucun pair trouvé en 20s → solo bootstrap légitime (nœud vraiment isolé).
        const val SOLO_BOOTSTRAP_TIMEOUT_MS = 20_000L

        /** Attente d'un ALIVE ou d'un COORDINATOR après ELECTION (2 sauts de relais, cf. plus bas). */
        const val ALIVE_TIMEOUT_MS = 8_000L

        /**
         * T' du Bully : après un ALIVE, délai d'attente du COORDINATOR du nœud plus prioritaire.
         * Ce nœud ne lance sa propre élection qu'après sa fenêtre de surveillance
         * ([MONITORING_WINDOW_MS]), attend lui-même [ALIVE_TIMEOUT_MS], puis diffuse COORDINATOR
         * (un saut de relais, ≤ 5 s) : 6 + 8 + 5 ≈ 19 s, arrondi à 20 s.
         * Sans COORDINATOR dans ce délai (nœud parti entre-temps), l'élection est relancée.
         */
        const val COORDINATOR_TIMEOUT_MS = 20_000L

        /** Nombre maximal de tours ELECTION dans une même invocation (relances après T' compris). */
        const val MAX_ELECTION_ROUNDS = 3
    }

    operator fun invoke(): Flow<Result<SuperPairElection>> = flow {

        if (electionStateManager.isInCooldown()) {
            emit(Result.failure(Exception("Election aborted: Node is in cooldown.")))
            return@flow
        }

        val localIdentity = securityRepository.getIdentity().getOrElse { error ->
            emit(Result.failure(error))
            return@flow
        }

        // Race entre deux conditions de déclenchement :
        // 1. Bully classique : noSuperPeer + hasOtherKnownPeer stables pendant MONITORING_WINDOW_MS
        // 2. Solo bootstrap : aucun peer ni SP après SOLO_BOOTSTRAP_TIMEOUT_MS — fallback isolation totale
        // Rotation : un Super-Pair sortant retarde sa candidature pour laisser un autre membre
        // gagner ; seul, il reprend le rôle après ce délai. Le timeout de bootstrap solo est
        // rallongé d'autant, sinon il déclencherait la candidature avant la fin du retrait.
        val yieldDelay = if (electionStateManager.isInRotationYield()) {
            MandateRotationPolicy.ROTATION_CANDIDACY_DELAY_MS
        } else 0L
        val triggerReason = withTimeoutOrNull(SOLO_BOOTSTRAP_TIMEOUT_MS + yieldDelay) {
            peerRepository.peers
                .map { peers ->
                    val noSuperPeer = peers.none { it.isActive && it.isSuperPair }
                    val hasOtherKnownPeer = peers.any { it.identity.nodeId != localIdentity.nodeId }
                    noSuperPeer && hasOtherKnownPeer
                }
                .distinctUntilChanged()
                .transformLatest { shouldElect ->
                    if (shouldElect) {
                        delay(MONITORING_WINDOW_MS + yieldDelay)
                        emit(Unit)
                    }
                }
                .firstOrNull()
        }
        // Si null (timeout) : on est isolé. On vérifie qu'aucun SP n'est apparu et on procède.
        if (triggerReason == null && peerRepository.peers.value.any { it.isActive && it.isSuperPair }) {
            emit(Result.failure(Exception("Election aborted: SP appeared during solo bootstrap wait.")))
            return@flow
        }

        val activeSuperPair = peerRepository.peers.value.any { it.isActive && it.isSuperPair }
        if (activeSuperPair) {
            emit(Result.failure(Exception("Election aborted: An active Super-Pair appeared during the monitoring window.")))
            return@flow
        }
        val localScore = trustScoreProvider.getTrustScore(localIdentity.nodeId).toFloat()

        // Story 12.1 : clusterId attribué par JOIN_ACCEPT ou BullySolo — plus dérivé du SSID.
        // Si vide (première élection, jamais rejoint de cluster), génère un UUID pour créer
        // un nouveau cluster. Sans ça, MarkSelfAsSuperPairUseCase retourne prématurément
        // et la FSM reste en Undiscovered → résolution de conflit SP impossible.
        val localClusterId = nodeSettingsRepository.getClusterIdOnce()
            .ifBlank { java.util.UUID.randomUUID().toString() }

        // Term proposé : plus haut term de mandat connu pour ce cluster + 1 (Raft).
        // Il n'est enregistré comme mandat qu'en cas de victoire (beginMandate) : un
        // candidat battu garde le plus haut term réellement observé, sinon il rejetterait
        // ensuite le COORDINATOR légitime du Super-Pair en place.
        val candidateTerm = electionStateManager.nextCandidateTerm(localClusterId)

        var round = 0
        while (true) {
            round++
            val electionPayload = createPayload(localIdentity, localScore, ElectionMessageType.ELECTION, term = candidateTerm)
                .getOrElse { error ->
                    emit(Result.failure(error))
                    return@flow
                }
            networkClient.broadcastElectionMessage(electionPayload).getOrElse { error ->
                emit(Result.failure(Exception("Failed to broadcast ELECTION message", error)))
                return@flow
            }

            // 8s (au lieu de 3s) : l'élection cède à un nœud de meilleur score via un ALIVE qui exige
            // 2 sauts de relais (ELECTION aller + ALIVE retour). À 3s il fallait latence_relais < 1.5s ;
            // le relay Render dépasse souvent ça → le nœud de plus bas score timeout et s'auto-promeut
            // → vainqueur dépendant du timing, pas du score. 8s absorbe 2 sauts d'un relay warm (~2-3s).
            val higherAliveReceived = withTimeoutOrNull(ALIVE_TIMEOUT_MS) {
                networkClient.incomingMessages.firstOrNull { msg ->
                    when (msg.type) {
                        // Standard Bully : céder à un nœud de priorité supérieure.
                        ElectionMessageType.ALIVE -> isHigherPriority(
                            otherScore = msg.reliabilityScore,
                            otherId = msg.senderNodeId,
                            localScore = localScore,
                            localId = localIdentity.nodeId
                        )
                        // SP existant répond COORDINATOR à notre ELECTION (ProcessIncomingElectionEventUseCase
                        // l.80-87) : il s'affirme déjà leader → on cède sans attendre la fin du timeout.
                        // Sans ça : 7a0cd8ff ignore le COORDINATOR de a487f978, attend 3s, se déclare vainqueur
                        // → split-brain oscillant toutes les ~7s.
                        // Fencing : un COORDINATOR périmé (term < plus haut term connu du cluster)
                        // vient d'un Super-Pair remplacé → on ne lui cède pas.
                        ElectionMessageType.COORDINATOR -> msg.senderNodeId != localIdentity.nodeId &&
                            !electionStateManager.isStale(msg.clusterId, msg.term)
                        else -> false
                    }
                }
            }

            if (higherAliveReceived != null && higherAliveReceived.type == ElectionMessageType.COORDINATOR) {
                emit(Result.failure(Exception("Election lost to a higher scoring node: ${higherAliveReceived.senderNodeId}")))
                return@flow
            }
            if (higherAliveReceived != null) {
                // ALIVE : un nœud plus prioritaire prend la main. Bully : attendre son COORDINATOR
                // pendant T' ; s'il ne vient pas, ce nœud a disparu et l'élection est relancée.
                val coordinator = withTimeoutOrNull(COORDINATOR_TIMEOUT_MS) {
                    networkClient.incomingMessages.firstOrNull { msg ->
                        msg.type == ElectionMessageType.COORDINATOR &&
                            msg.senderNodeId != localIdentity.nodeId &&
                            !electionStateManager.isStale(msg.clusterId, msg.term)
                    }
                }
                if (coordinator != null) {
                    emit(Result.failure(Exception("Election lost to a higher scoring node: ${coordinator.senderNodeId}")))
                    return@flow
                }
                if (peerRepository.peers.value.any { it.isActive && it.isSuperPair }) {
                    emit(Result.failure(Exception("Election aborted: a Super-Pair appeared while waiting for COORDINATOR.")))
                    return@flow
                }
                if (round >= MAX_ELECTION_ROUNDS) {
                    emit(Result.failure(Exception(
                        "Election abandoned: no COORDINATOR from ${higherAliveReceived.senderNodeId} after $round rounds"
                    )))
                    return@flow
                }
                continue
            }
            // Aucun ALIVE ni COORDINATOR plus prioritaire : victoire.
            run {
                // Mandat enregistré AVANT la diffusion : un COORDINATOR concurrent reçu juste après
                // doit être comparé à notre term (voir ProcessIncomingElectionEventUseCase).
                electionStateManager.beginMandate(localClusterId, candidateTerm)
                val coordinatorPayload = createPayload(
                    localIdentity, localScore, ElectionMessageType.COORDINATOR, localClusterId, candidateTerm
                )
                    .getOrElse { error ->
                        electionStateManager.endMandate()
                        emit(Result.failure(error))
                        return@flow
                    }

                networkClient.broadcastElectionMessage(coordinatorPayload).getOrElse { error ->
                    electionStateManager.endMandate()
                    emit(Result.failure(Exception("Failed to broadcast COORDINATOR message", error)))
                    return@flow
                }

                peerRepository.registerOrUpdatePeer(
                    identity = localIdentity,
                    timestampMs = System.currentTimeMillis(),
                    isSuperPair = true
                )

                markSelfAsSuperPairUseCase.invoke(localClusterId)

                emit(Result.success(SuperPairElection(localIdentity)))
            }
            return@flow
        }

    }.flowOn(defaultDispatcher)

    private fun isHigherPriority(
        otherScore: Float,
        otherId: String,
        localScore: Float,
        localId: String
    ): Boolean {
        if (otherScore > localScore) return true
        if (otherScore < localScore) return false
        return otherId > localId
    }

    private suspend fun createPayload(
        identity: NodeIdentity,
        score: Float,
        type: ElectionMessageType,
        clusterId: String = "",
        term: Long = 0L
    ): Result<ElectionPayload> {
        val timestampMs = System.currentTimeMillis()
        val dataToSign = electionSignedBytes(type, identity.nodeId, score, clusterId, timestampMs, term)
        val signature = securityRepository.signData(dataToSign).getOrElse { error ->
            return Result.failure(Exception("Failed to sign election payload of type ${type.name}", error))
        }
        return Result.success(
            ElectionPayload(
                senderNodeId = identity.nodeId,
                type = type,
                reliabilityScore = score,
                signatureBytes = signature,
                clusterId = clusterId,
                timestampMs = timestampMs,
                term = term
            )
        )
    }
}
