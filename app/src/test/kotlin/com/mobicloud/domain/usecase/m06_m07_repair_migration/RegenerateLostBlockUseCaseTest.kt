package com.mobicloud.domain.usecase.m06_m07_repair_migration

import com.mobicloud.core.erasure.PureKotlinErasureCodec
import com.mobicloud.core.security.FileEnvelopeCipher
import com.mobicloud.domain.models.BlockAckMessage
import com.mobicloud.domain.models.BlockTransferMessage
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.models.DiscoverySource
import com.mobicloud.domain.models.DownloadedBlock
import com.mobicloud.domain.models.EncryptedBundle
import com.mobicloud.domain.models.ErasureParameters
import com.mobicloud.domain.models.FragmentLocation
import com.mobicloud.domain.models.NodeIdentity
import com.mobicloud.domain.models.Peer
import com.mobicloud.domain.models.ResolvedBlockLocation
import com.mobicloud.domain.models.toRepairManifest
import com.mobicloud.domain.repository.BlockDownloader
import com.mobicloud.domain.repository.BlockSender
import com.mobicloud.domain.repository.DhtRepository
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.DecodeErasureFragmentsUseCase
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.EncodeErasureFragmentsUseCase
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.EncryptThenEncodeUseCase
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.RegenerateFragmentsUseCase
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.mockk
import io.mockk.slot
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.spec.ECGenParameterSpec
import kotlin.random.Random

/**
 * Réparation déléguée sans clé : le Super-Pair régénère un fragment dont plus aucun hôte n'est
 * actif, à partir de k autres fragments et du manifeste remis par le propriétaire. Le use case
 * n'a accès à aucune clé (aucun SecurityRepository) : la propriété est vérifiée par construction.
 */
class RegenerateLostBlockUseCaseTest {

    private val codec = PureKotlinErasureCodec()
    private val encoder = EncodeErasureFragmentsUseCase(codec)
    private val params = ErasureParameters(k = 4, n = 2)
    private val self = "superpeer"

    private lateinit var bundle: EncryptedBundle
    private lateinit var entry: CatalogEntry
    private lateinit var store: RepairManifestStore
    private lateinit var dht: DhtRepository
    private lateinit var downloader: BlockDownloader
    private lateinit var sender: BlockSender
    private val hostOf = (0..5).associateWith { "host$it" }

    private fun sha256Hex(b: ByteArray) =
        MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    private fun peer(id: String) = Peer(
        identity = NodeIdentity(id, ByteArray(65), reliabilityScore = 0.9f),
        lastSeenTimestampMs = 0L, source = DiscoverySource.REMOTE_FIREBASE,
        ipAddress = "10.0.0.${id.length}", port = 9000, isActive = true
    )

    private fun blockIdOf(index: Int) = sha256Hex(bundle.encryptedFragments.first { it.index == index }.ciphertext)

    @Before
    fun setUp() = runTest {
        val owner = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }.generateKeyPair()
        val plaintext = Random(42).nextBytes(9_999)
        bundle = EncryptThenEncodeUseCase(FileEnvelopeCipher(), encoder)(plaintext, owner.public.encoded, params, sha256Hex(plaintext)).getOrThrow()
        entry = CatalogEntry(
            fileHash = sha256Hex(plaintext), ownerPubKeyHash = "o", versionClock = 1L,
            fragmentLocations = bundle.encryptedFragments.map { FragmentLocation(it.index, sha256Hex(it.ciphertext), listOf(hostOf.getValue(it.index))) },
            wrappedMasterKey = bundle.wrappedFileMasterKey, originalFileSize = plaintext.size.toLong(),
            k = params.k, n = params.n, cipherScheme = bundle.cipherScheme
        )
        store = RepairManifestStore().apply { putAll(listOf(entry.toRepairManifest("owner-node")!!)) }

        dht = mockk()
        for (f in bundle.encryptedFragments) {
            coEvery { dht.findHostNodeIdsByBlockId(sha256Hex(f.ciphertext)) } returns Result.success(listOf(hostOf.getValue(f.index)))
        }
        coEvery { dht.insertEntry(any(), any(), any(), any()) } returns Result.success(Unit)

        downloader = mockk()
        val location = slot<ResolvedBlockLocation>()
        coEvery { downloader.downloadBlock(capture(location), any()) } answers {
            val f = bundle.encryptedFragments.first { sha256Hex(it.ciphertext) == location.captured.blockId }
            Result.success(DownloadedBlock(location.captured.blockId, f.index, f.isParity, f.ciphertext, f.iv))
        }
        sender = mockk()
        coEvery { sender.sendBlock(any(), any(), any()) } returns Result.success(mockk<BlockAckMessage>())
    }

    private fun useCase(store: RepairManifestStore = this.store) = RegenerateLostBlockUseCase(
        store, dht, downloader, sender,
        RegenerateFragmentsUseCase(DecodeErasureFragmentsUseCase(codec), encoder)
    )

    /** Pairs actifs : Super-Pair, hôtes des fragments sauf [down], et un pair libre "spare". */
    private fun activePeers(vararg down: Int) =
        listOf(peer(self), peer("spare")) + (0..5).filter { it !in down }.map { peer(hostOf.getValue(it)) }

    @Test
    fun `the super-peer regenerates a lost fragment without any key and hands it to a new host`() = runTest {
        val lost = blockIdOf(2)
        val sent = slot<BlockTransferMessage>()
        val dest = slot<Peer>()
        coEvery { sender.sendBlock(capture(sent), capture(dest), any()) } returns Result.success(mockk())

        val outcome = useCase().regenerate(lost, activePeers(2), self)

        assertEquals(RegenerationOutcome.Regenerated("spare"), outcome)
        assertEquals("spare", dest.captured.identity.nodeId)
        val original = bundle.encryptedFragments.first { it.index == 2 }
        assertArrayEquals("octet pour octet", original.ciphertext, sent.captured.ciphertext)
        assertEquals(lost, sent.captured.blockId)
        assertEquals("owner-node", sent.captured.ownerId)
        assertEquals(2, sent.captured.fragmentIndex)
        assertFalse(sent.captured.isParity)
        assertArrayEquals("nonce du fichier", original.iv, sent.captured.iv)
        assertEquals(original.originalFileSize, sent.captured.originalFileSize)
        coVerify(exactly = 1) { dht.insertEntry(lost, "spare", any(), any()) }
    }

    @Test
    fun `a lost parity fragment is regenerated too`() = runTest {
        val outcome = useCase().regenerate(blockIdOf(5), activePeers(5), self)
        assertTrue(outcome is RegenerationOutcome.Regenerated)
    }

    @Test
    fun `with fewer than k reachable fragments nothing is sent`() = runTest {
        // 3 hôtes tombés : 2, 4, 5 → seuls 0, 1, 3 restent, moins que k = 4.
        val outcome = useCase().regenerate(blockIdOf(2), activePeers(2, 4, 5), self)

        assertTrue(outcome is RegenerationOutcome.Failed)
        coVerify(exactly = 0) { sender.sendBlock(any(), any(), any()) }
    }

    @Test
    fun `a manifest that does not match the stored fragments produces no block`() = runTest {
        // Taille de chiffré fausse : le fragment recalculé n'a pas le SHA-256 attendu.
        val forged = entry.toRepairManifest("owner-node")!!.let { it.copy(ciphertextSize = it.ciphertextSize / 2) }
        val outcome = useCase(RepairManifestStore().apply { putAll(listOf(forged)) })
            .regenerate(blockIdOf(2), activePeers(2), self)

        assertTrue(outcome is RegenerationOutcome.Failed)
        coVerify(exactly = 0) { sender.sendBlock(any(), any(), any()) }
    }

    @Test
    fun `a block without manifest is reported as such`() = runTest {
        assertEquals(RegenerationOutcome.NoManifest, useCase().regenerate("f".repeat(64), activePeers(), self))
    }

    @Test
    fun `files in the old format have no repair manifest`() {
        assertNull(entry.copy(cipherScheme = 0).toRepairManifest("owner-node"))
        assertNull(entry.copy(fragmentLocations = entry.fragmentLocations.drop(1)).toRepairManifest("owner-node"))
    }
}
