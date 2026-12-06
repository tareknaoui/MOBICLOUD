package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.core.security.NodeIds
import com.mobicloud.domain.models.RevokeBlockMessage
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.RevokeRequestCheck.Rejection
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec
import java.security.spec.X509EncodedKeySpec

/**
 * Demandes de suppression (REVOKE_BLOCK) : avec de vraies clés P-256 et ECDSA, comme sur le
 * téléphone. Cas principal : un pair signe avec sa propre clé en annonçant l'identifiant d'un
 * autre — refusé.
 */
class RevokeRequestCheckTest {

    private val now = 1_800_000_000_000L
    private val blockId = "ab".repeat(32)

    private fun p256(): KeyPair = KeyPairGenerator.getInstance("EC")
        .apply { initialize(ECGenParameterSpec("secp256r1")) }
        .generateKeyPair()

    private fun sign(kp: KeyPair, data: ByteArray): ByteArray =
        Signature.getInstance("SHA256withECDSA").run { initSign(kp.private); update(data); sign() }

    private val verify: suspend (ByteArray, ByteArray, ByteArray) -> Boolean = { data, sig, key ->
        val pub = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(key))
        Signature.getInstance("SHA256withECDSA").run { initVerify(pub); update(data); verify(sig) }
    }

    private fun request(
        signer: KeyPair,
        claimedOwner: String = NodeIds.fromPublicKey(signer.public.encoded),
        ts: Long = now,
        id: String = blockId
    ) = RevokeBlockMessage(
        blockId = id,
        ownerNodeId = claimedOwner,
        ownerPublicKeyBytes = signer.public.encoded,
        signatureBytes = sign(signer, RevokeRequestCheck.signedPayload(id, ts)),
        timestampMs = ts
    )

    @Test
    fun `demande légitime du propriétaire acceptée`() = runTest {
        val owner = p256()
        val msg = request(owner)
        assertNull(RevokeRequestCheck.check(msg, now, verify))
        assertNull(RevokeRequestCheck.checkOwner(msg, NodeIds.fromPublicKey(owner.public.encoded)))
    }

    @Test
    fun `attaquant signant avec sa clé et annonçant l identifiant de la victime - refusé`() = runTest {
        val victim = p256()
        val attacker = p256()
        val victimId = NodeIds.fromPublicKey(victim.public.encoded)
        val forged = request(attacker, claimedOwner = victimId)

        // La signature est valide pour la clé fournie : c'est ce qui passait avant le correctif.
        assertTrue(verify(RevokeRequestCheck.signedPayload(blockId, now), forged.signatureBytes, forged.ownerPublicKeyBytes))
        // Le bloc appartient bien à la victime : le contrôle de propriété seul ne suffisait pas.
        assertNull(RevokeRequestCheck.checkOwner(forged, victimId))

        assertEquals(Rejection.OWNER_KEY_MISMATCH, RevokeRequestCheck.check(forged, now, verify))
    }

    @Test
    fun `attaquant annonçant la clé publique de la victime - signature refusée`() = runTest {
        val victim = p256()
        val attacker = p256()
        val good = request(attacker)
        val forged = good.copy(
            ownerNodeId = NodeIds.fromPublicKey(victim.public.encoded),
            ownerPublicKeyBytes = victim.public.encoded
        )
        assertEquals(Rejection.BAD_SIGNATURE, RevokeRequestCheck.check(forged, now, verify))
    }

    @Test
    fun `clé publique absente - refusée`() = runTest {
        val msg = request(p256()).copy(ownerPublicKeyBytes = byteArrayOf())
        assertEquals(Rejection.OWNER_KEY_MISMATCH, RevokeRequestCheck.check(msg, now, verify))
    }

    @Test
    fun `bloc d un autre propriétaire - refusé`() = runTest {
        val msg = request(p256())
        assertEquals(Rejection.NOT_OWNER, RevokeRequestCheck.checkOwner(msg, "0123456789abcdef"))
    }

    @Test
    fun `demande trop ancienne ou trop future - refusée`() = runTest {
        val kp = p256()
        assertEquals(Rejection.STALE, RevokeRequestCheck.check(request(kp, ts = now - 30_001), now, verify))
        assertEquals(Rejection.STALE, RevokeRequestCheck.check(request(kp, ts = now + 30_001), now, verify))
        assertNull(RevokeRequestCheck.check(request(kp, ts = now - 30_000), now, verify))
    }

    @Test
    fun `blockId mal formé - refusé`() = runTest {
        val msg = request(p256(), id = "AB".repeat(32))
        assertEquals(Rejection.BAD_BLOCK_ID, RevokeRequestCheck.check(msg, now, verify))
    }

    @Test
    fun `horodatage modifié après signature - refusé`() = runTest {
        val msg = request(p256()).copy(timestampMs = now + 1)
        assertEquals(Rejection.BAD_SIGNATURE, RevokeRequestCheck.check(msg, now, verify))
    }

    @Test
    fun `vérificateur qui lève une exception - refus sans propagation`() = runTest {
        val msg = request(p256())
        assertEquals(Rejection.BAD_SIGNATURE, RevokeRequestCheck.check(msg, now) { _, _, _ -> error("boom") })
    }

    @Test
    fun `NodeIds - 16 caractères hexadécimaux, stable, distinct par clé`() {
        val a = p256().public.encoded
        val id = NodeIds.fromPublicKey(a)
        assertTrue(Regex("^[0-9a-f]{16}$").matches(id))
        assertEquals(id, NodeIds.fromPublicKey(a.copyOf()))
        assertTrue(NodeIds.matches(id, a))
        assertFalse(NodeIds.matches(id, p256().public.encoded))
    }
}
