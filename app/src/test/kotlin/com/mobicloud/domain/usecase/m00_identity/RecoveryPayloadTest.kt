package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.domain.models.EncryptionKeyMaterial
import io.mockk.every
import io.mockk.mockkStatic
import io.mockk.unmockkStatic
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class RecoveryPayloadTest {

    private val priv = ByteArray(67) { (it * 7).toByte() }
    private val pub = ByteArray(91) { (it * 3).toByte() }
    private val b64 = java.util.Base64.getEncoder()

    @Before
    fun setUp() {
        mockkStatic(Base64::class)
        every { Base64.encodeToString(any(), any()) } answers { b64.encodeToString(firstArg<ByteArray>()) }
        every { Base64.decode(any<String>(), any()) } answers { java.util.Base64.getDecoder().decode(firstArg<String>()) }
    }

    @After
    fun tearDown() = unmockkStatic(Base64::class)

    @Test
    fun `v2 - aller-retour, le catalogue peut contenir des barres verticales`() {
        val catalog = """[{"name":"a|b|c"}]"""
        val text = RecoveryPayload.encode(EncryptionKeyMaterial(priv, pub), catalog)
        assertTrue(text.startsWith("v2|"))
        val d = RecoveryPayload.decode(text)
        assertArrayEquals(priv, d.keys.privateKeyPkcs8)
        assertArrayEquals(pub, d.keys.publicKeyX509)
        assertEquals(catalog, d.catalogJson)
    }

    @Test
    fun `v2 sans catalogue`() {
        val d = RecoveryPayload.decode(RecoveryPayload.encode(EncryptionKeyMaterial(priv, pub)))
        assertArrayEquals(priv, d.keys.privateKeyPkcs8)
        assertNull(d.catalogJson)
    }

    @Test
    fun `v2 ne contient aucune clé d identité`() {
        val text = RecoveryPayload.encode(EncryptionKeyMaterial(priv, pub))
        assertEquals(3, text.split("|").size)
    }

    @Test
    fun `ancien format 4 parties - les deux premières (identité) sont ignorées`() {
        val text = "IDPRIV|IDPUB|${b64.encodeToString(priv)}|${b64.encodeToString(pub)}"
        val d = RecoveryPayload.decode(text)
        assertArrayEquals(priv, d.keys.privateKeyPkcs8)
        assertArrayEquals(pub, d.keys.publicKeyX509)
        assertNull(d.catalogJson)
    }

    @Test
    fun `ancien format 5 parties - catalogue repris`() {
        val text = "x|y|${b64.encodeToString(priv)}|${b64.encodeToString(pub)}|[]"
        assertEquals("[]", RecoveryPayload.decode(text).catalogJson)
    }

    @Test
    fun `contenus invalides refusés`() {
        for (bad in listOf("", "v2|", "v2|abc", "a|b|c", "a|b|!!!|???", "v2||")) {
            assertThrows(bad, IllegalArgumentException::class.java) { RecoveryPayload.decode(bad) }
        }
    }

    @Test
    fun `wipe efface la clé privée`() {
        val m = EncryptionKeyMaterial(priv.copyOf(), pub.copyOf())
        m.wipe()
        assertFalse(m.privateKeyPkcs8.any { it != 0.toByte() })
    }
}
