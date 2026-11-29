package com.mobicloud.domain.usecase.m06_m07_repair_migration

import com.mobicloud.domain.models.BlockTransferMessage
import com.mobicloud.domain.models.DownloadedBlock
import com.mobicloud.domain.models.ErasureFragment
import com.mobicloud.domain.models.ErasureParameters
import com.mobicloud.domain.models.Peer
import com.mobicloud.domain.models.ResolvedBlockLocation
import com.mobicloud.domain.repository.BlockDownloader
import com.mobicloud.domain.repository.BlockSender
import com.mobicloud.domain.repository.DhtRepository
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.RegenerateFragmentsUseCase
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton

/** Issue d'une tentative de régénération d'un bloc perdu. */
sealed class RegenerationOutcome {
    /** Bloc régénéré et confirmé (ACK) par [destinationNodeId]. */
    data class Regenerated(val destinationNodeId: String) : RegenerationOutcome()
    /** Aucun manifeste : fichier inconnu ou ancien format, irréparable sans le propriétaire. */
    object NoManifest : RegenerationOutcome()
    /** Échec transitoire (moins de k fragments joignables, envoi échoué...) : à retenter. */
    data class Failed(val reason: String) : RegenerationOutcome()
}

/** Régénération d'un bloc dont plus aucun hôte n'est actif (voir [RegenerateLostBlockUseCase]). */
interface LostBlockRegenerator {
    /** Vrai si un manifeste couvre ce bloc (fichier réparable sans clé). */
    fun knows(blockId: String): Boolean

    suspend fun regenerate(lostBlockId: String, activePeers: List<Peer>, selfNodeId: String): RegenerationOutcome

    object Disabled : LostBlockRegenerator {
        override fun knows(blockId: String) = false
        override suspend fun regenerate(lostBlockId: String, activePeers: List<Peer>, selfNodeId: String) =
            RegenerationOutcome.NoManifest
    }
}

/**
 * Réparation déléguée **sans clé**, côté Super-Pair (chiffrer-puis-encoder).
 *
 * Quand plus aucun hôte actif ne détient un bloc, le Super-Pair :
 *  1. retrouve le fichier du bloc dans les manifestes de réparation remis par les propriétaires ;
 *  2. télécharge k autres fragments du même fichier auprès de leurs hôtes actifs (le téléchargeur
 *     vérifie déjà SHA-256 = blockId de chaque fragment) ;
 *  3. régénère le fragment perdu par Reed-Solomon ([RegenerateFragmentsUseCase]) : décodage du
 *     chiffré puis ré-encodage, sans jamais détenir K_F ni voir le clair ;
 *  4. vérifie que le SHA-256 du fragment régénéré égale le blockId perdu (un manifeste faux ou
 *     incohérent ne produit donc rien) ;
 *  5. l'envoie à un nouvel hôte, puis enregistre ce dernier dans la DHT après son ACK.
 *
 * Sous l'ancien ordre encoder-puis-chiffrer, cette réparation était impossible : chaque fragment
 * était chiffré avec une clé dérivée de K_F, que seul le propriétaire détient.
 */
@Singleton
class RegenerateLostBlockUseCase @Inject constructor(
    private val manifestStore: RepairManifestStore,
    private val dhtRepository: DhtRepository,
    private val blockDownloader: BlockDownloader,
    private val blockSender: BlockSender,
    private val regenerateFragments: RegenerateFragmentsUseCase
) : LostBlockRegenerator {

    override fun knows(blockId: String): Boolean = manifestStore.findByBlockId(blockId) != null

    override suspend fun regenerate(
        lostBlockId: String,
        activePeers: List<Peer>,
        selfNodeId: String
    ): RegenerationOutcome {
        val manifest = manifestStore.findByBlockId(lostBlockId) ?: return RegenerationOutcome.NoManifest
        val lost = manifest.fragments.first { it.blockId == lostBlockId }
        val activeById = activePeers.associateBy { it.identity.nodeId }

        // 2. k fragments survivants, chacun depuis l'un de ses hôtes actifs.
        val fetched = ArrayList<DownloadedBlock>(manifest.k)
        val fileHosts = HashSet<String>()
        for (sibling in manifest.fragments) {
            if (sibling.index == lost.index) continue
            val hosts = dhtRepository.findHostNodeIdsByBlockId(sibling.blockId).getOrElse { emptyList() }
            fileHosts += hosts
            if (fetched.size >= manifest.k) continue
            for (hostId in hosts.sortedBy { it == selfNodeId }) {
                val host = activeById[hostId] ?: continue
                val block = blockDownloader.downloadBlock(
                    ResolvedBlockLocation(
                        blockId = sibling.blockId,
                        fragmentIndex = sibling.index,
                        nodeId = hostId,
                        ipAddress = host.ipAddress ?: "",
                        port = host.port ?: 0,
                        reliabilityScore = host.identity.reliabilityScore
                    ),
                    FETCH_TIMEOUT_MS
                ).getOrNull()
                if (block != null && block.blockId == sibling.blockId) {
                    fetched += block
                    break
                }
            }
        }
        if (fetched.size < manifest.k) {
            return RegenerationOutcome.Failed("${fetched.size}/${manifest.k} fragments joignables")
        }
        val nonce = fetched.first().iv
        if (fetched.any { !it.iv.contentEquals(nonce) }) {
            return RegenerationOutcome.Failed("nonces divergents entre fragments")
        }

        // 3-4. Régénération sans clé et vérification par le contenu.
        val params = ErasureParameters(k = manifest.k, n = manifest.n)
        val regenerated = regenerateFragments(
            fetched.map {
                ErasureFragment(
                    index = it.fragmentIndex,
                    isParity = it.fragmentIndex >= manifest.k,
                    data = it.ciphertext,
                    originalFileSize = manifest.ciphertextSize
                )
            },
            params,
            setOf(lost.index)
        ).getOrElse { return RegenerationOutcome.Failed("décodage RS : ${it.message}") }
            .singleOrNull() ?: return RegenerationOutcome.Failed("fragment ${lost.index} non produit")
        if (sha256Hex(regenerated.data) != lostBlockId) {
            return RegenerationOutcome.Failed("SHA-256 du fragment régénéré ≠ blockId (manifeste incohérent)")
        }

        // 5. Nouvel hôte : actif, hors Super-Pair, de préférence sans autre fragment du fichier.
        val candidates = activePeers.filter { it.identity.nodeId != selfNodeId }
        val destination = candidates.firstOrNull { it.identity.nodeId !in fileHosts }
            ?: candidates.firstOrNull()
            ?: return RegenerationOutcome.Failed("aucun hôte de destination")
        blockSender.sendBlock(
            BlockTransferMessage(
                blockId = lostBlockId,
                ownerId = manifest.ownerId,
                fragmentIndex = lost.index,
                isParity = lost.index >= manifest.k,
                ciphertext = regenerated.data,
                iv = nonce,
                originalFileSize = manifest.ciphertextSize
            ),
            destination,
            SEND_TIMEOUT_MS
        ).getOrElse { return RegenerationOutcome.Failed("envoi vers ${destination.identity.nodeId.take(8)} : ${it.message}") }

        dhtRepository.insertEntry(
            lostBlockId,
            destination.identity.nodeId,
            destination.ipAddress ?: "",
            destination.port ?: 0
        )
        return RegenerationOutcome.Regenerated(destination.identity.nodeId)
    }

    private fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    companion object {
        const val FETCH_TIMEOUT_MS = 15_000L
        const val SEND_TIMEOUT_MS = 30_000L
    }
}
