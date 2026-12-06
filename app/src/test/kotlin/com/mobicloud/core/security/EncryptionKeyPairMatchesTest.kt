package com.mobicloud.core.security

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.KeyPairGenerator
import java.security.spec.ECGenParameterSpec

/** Garde-fou de l'import des clés de chiffrement : la paire doit être cohérente. */
class EncryptionKeyPairMatchesTest {

    private fun p256() = KeyPairGenerator.getInstance("EC")
        .apply { initialize(ECGenParameterSpec("secp256r1")) }
        .generateKeyPair()

    @Test
    fun `paire cohérente acceptée`() {
        val kp = p256()
        assertTrue(encryptionKeyPairMatches(kp.private, kp.public.encoded))
    }

    @Test
    fun `clé publique d une autre paire refusée`() {
        val a = p256()
        val b = p256()
        assertFalse(encryptionKeyPairMatches(a.private, b.public.encoded))
    }

    @Test
    fun `clé publique illisible refusée sans exception`() {
        assertFalse(encryptionKeyPairMatches(p256().private, byteArrayOf(1, 2, 3)))
    }
}
