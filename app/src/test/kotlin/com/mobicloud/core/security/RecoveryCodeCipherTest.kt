package com.mobicloud.core.security

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

class RecoveryCodeCipherTest {

    private val pass = "correct horse battery staple".toCharArray()
    private val payload = "identityPriv|identityPub|encPriv|encPub|[]".toByteArray()

    /** Itérations réduites : la dérivation complète est couverte par un test dédié. */
    private val fast = 1_000

    private fun jvmPbkdf2(pass: String, salt: ByteArray, iterations: Int, bytes: Int): ByteArray =
        SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
            .generateSecret(PBEKeySpec(pass.toCharArray(), salt, iterations, bytes * 8)).encoded

    @Test
    fun `PBKDF2 maison identique à celui de la JVM`() {
        val salt = ByteArray(16) { it.toByte() }
        for ((pw, iterations, bytes) in listOf(
            Triple("passwd", 1, 64),                         // plusieurs blocs
            Triple("correct horse battery staple", 1_000, 32),
            Triple("phrase accentuée — été ✓", 2_000, 32),   // UTF-8 multi-octets
            Triple("x", 7, 33)                                // longueur non multiple de 32
        )) {
            val mine = RecoveryCodeCipher.pbkdf2HmacSha256(pw.toByteArray(Charsets.UTF_8), salt, iterations, bytes)
            assertArrayEquals("$pw / $iterations / $bytes", jvmPbkdf2(pw, salt, iterations, bytes), mine)
        }
    }

    @Test
    fun `PBKDF2 - vecteur de test RFC 7914 section 11`() {
        val dk = RecoveryCodeCipher.pbkdf2HmacSha256("passwd".toByteArray(), "salt".toByteArray(), 1, 64)
        val expected = "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc" +
            "49ca9cccf179b645991664b39d77ef317c71b845b1e30bd509112041d3a19783"
        assertEquals(expected, dk.joinToString("") { "%02x".format(it) })
    }

    @Test
    fun `aller-retour avec les itérations par défaut`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass)
        assertArrayEquals(payload, RecoveryCodeCipher.open(sealed, pass))
    }

    @Test
    fun `le code scellé ne contient pas la charge en clair`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        val text = String(sealed, Charsets.ISO_8859_1)
        assertFalse(text.contains("identityPriv"))
        assertFalse(text.contains("encPriv"))
    }

    @Test
    fun `deux exports du même contenu diffèrent (sel et nonce aléatoires)`() {
        val a = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        val b = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        assertFalse(a.contentEquals(b))
    }

    @Test
    fun `phrase fausse refusée`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        assertThrows(RecoveryCodeCipher.WrongPassphraseException::class.java) {
            RecoveryCodeCipher.open(sealed, "wrong horse battery staple".toCharArray())
        }
    }

    @Test
    fun `toute modification d un octet est détectée`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        // En-tête (sel, nonce) et chiffré : tout est authentifié. On saute la version (octet 0)
        // et le nombre d'itérations (1..4), contrôlés à part.
        for (i in 5 until sealed.size) {
            val tampered = sealed.copyOf().also { it[i] = (it[i].toInt() xor 0x01).toByte() }
            assertThrows("octet $i", RecoveryCodeCipher.WrongPassphraseException::class.java) {
                RecoveryCodeCipher.open(tampered, pass)
            }
        }
    }

    @Test
    fun `nombre d itérations modifié - refusé`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        val tampered = sealed.copyOf().also { it[4] = (it[4].toInt() xor 0x01).toByte() }
        assertThrows(RecoveryCodeCipher.WrongPassphraseException::class.java) {
            RecoveryCodeCipher.open(tampered, pass)
        }
    }

    @Test
    fun `version inconnue ou code tronqué - refusés`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        val v9 = sealed.copyOf().also { it[0] = 9 }
        assertThrows(IllegalArgumentException::class.java) { RecoveryCodeCipher.open(v9, pass) }
        assertThrows(IllegalArgumentException::class.java) {
            RecoveryCodeCipher.open(sealed.copyOf(40), pass)
        }
    }

    @Test
    fun `nombre d itérations démesuré refusé sans calcul`() {
        val sealed = RecoveryCodeCipher.seal(payload, pass, iterations = fast)
        val huge = sealed.copyOf().also { it[1] = 0x7F }      // ≈ 2·10⁹ itérations
        val e = assertThrows(IllegalArgumentException::class.java) { RecoveryCodeCipher.open(huge, pass) }
        assertFalse(e is RecoveryCodeCipher.WrongPassphraseException)
    }

    @Test
    fun `phrases faibles refusées à l export`() {
        for (weak in listOf("", "court", "123456789", "aaaaaaaaaaaa")) {
            assertThrows(weak, RecoveryCodeCipher.WeakPassphraseException::class.java) {
                RecoveryCodeCipher.seal(payload, weak.toCharArray(), iterations = fast)
            }
        }
        // 10 caractères variés : accepté.
        RecoveryCodeCipher.seal(payload, "0123456789".toCharArray(), iterations = fast)
    }

    @Test
    fun `aléa injecté - sel et nonce viennent bien du générateur`() {
        val fixed = object : SecureRandom() {
            override fun nextBytes(bytes: ByteArray) = bytes.fill(7)
        }
        val a = RecoveryCodeCipher.seal(payload, pass, random = fixed, iterations = fast)
        val b = RecoveryCodeCipher.seal(payload, pass, random = fixed, iterations = fast)
        assertArrayEquals("même aléa, même code", a, b)
        assertNotEquals(a.toList(), RecoveryCodeCipher.seal(payload, pass, iterations = fast).toList())
        assertTrue(RecoveryCodeCipher.open(a, pass).contentEquals(payload))
    }
}
