package com.mobicloud.domain.usecase.m06_m07_repair_migration

import android.util.Log
import com.mobicloud.data.p2p.relay.GossipRelayChannel
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.models.RepairManifestBatch
import com.mobicloud.domain.models.toRepairManifest
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.PeerRepository
import com.mobicloud.domain.repository.SecurityRepository
import kotlinx.coroutines.flow.first
import javax.inject.Inject
import javax.inject.Singleton

/** Remise des manifestes de réparation au Super-Pair (voir [AnnounceRepairManifestsUseCase]). */
interface RepairManifestAnnouncer {
    suspend fun announce(entries: List<CatalogEntry>)

    object NoOp : RepairManifestAnnouncer {
        override suspend fun announce(entries: List<CatalogEntry>) = Unit
    }
}

/**
 * Côté propriétaire : remet au Super-Pair courant les manifestes de réparation de ses fichiers
 * stockés en chiffrer-puis-encoder, pour qu'il puisse régénérer un fragment perdu en son absence
 * et sans clé ([RegenerateLostBlockUseCase]).
 *
 * Appelé après chaque upload, puis périodiquement et à chaque changement de Super-Pair
 * ([announceAll]) : le Super-Pair ne garde les manifestes qu'en mémoire, un nouveau Super-Pair
 * (rotation, failover) les reçoit ainsi sans état persistant. Les manifestes sont aussi gardés
 * localement, pour le cas où ce nœud devient lui-même Super-Pair.
 */
@Singleton
class AnnounceRepairManifestsUseCase @Inject constructor(
    private val securityRepository: SecurityRepository,
    private val peerRepository: PeerRepository,
    private val catalogRepository: CatalogRepository,
    private val store: RepairManifestStore,
    private val gossipRelayChannel: GossipRelayChannel
) : RepairManifestAnnouncer {

    override suspend fun announce(entries: List<CatalogEntry>) {
        runCatching {
            val ownerId = securityRepository.getIdentity().getOrThrow().nodeId
            val manifests = entries.mapNotNull { it.toRepairManifest(ownerId) }
            if (manifests.isEmpty()) return
            store.putAll(manifests)

            val superPeer = peerRepository.peers.value.firstOrNull {
                it.isSuperPair && it.isActive && it.identity.nodeId != ownerId
            } ?: return
            manifests.chunked(BATCH_SIZE).forEach { chunk ->
                gossipRelayChannel.sendRepairManifests(superPeer.identity.nodeId, RepairManifestBatch(chunk))
                    .getOrThrow()
            }
            Log.i(LOGTAG, "[REPAIR] ${manifests.size} manifeste(s) remis au SP ${superPeer.identity.nodeId.take(8)}")
        }.onFailure { Log.w(LOGTAG, "[REPAIR] Remise des manifestes échouée : ${it.message}") }
    }

    /** Ré-annonce tous les fichiers actifs du propriétaire (périodique, changement de SP). */
    suspend fun announceAll() {
        val entries = runCatching { catalogRepository.getActiveEntriesFlow().first() }.getOrElse { return }
        announce(entries)
    }

    private companion object {
        const val BATCH_SIZE = 200
        const val LOGTAG = "MobiCloud:Migrate"
    }
}
