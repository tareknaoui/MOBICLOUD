package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.models.EncryptionKeyMaterial
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.SecurityRepository
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.mockkStatic
import io.mockk.slot
import io.mockk.unmockkStatic
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * Export scellé par phrase de passe puis restauration (R1-3a / R2-10).
 *
 * - le code ne circule plus en clair ;
 * - il ne transporte que la paire de clés de chiffrement et le catalogue : l'identité du
 *   téléphone (Keystore matériel) n'est jamais exportée ni remplacée.
 */
class RecoveryCodeExportImportTest {

    private lateinit var securityRepository: SecurityRepository
    private lateinit var catalogRepository: CatalogRepository
    private lateinit var export: ExportIdentityUseCase
    private lateinit var import: ImportIdentityUseCase

    private val encPriv = byteArrayOf(1, 2, 3, 4, 5, 6, 7, 8)
    private val encPub = byteArrayOf(9, 10, 11, 12)
    private val pass = "une phrase assez longue".toCharArray()

    private val entry = CatalogEntry(
        fileHash = "f".repeat(64),
        ownerPubKeyHash = "o".repeat(64),
        versionClock = 1L,
        fragmentLocations = emptyList()
    )

    /** android.util.Base64 absent en JVM pure : délégué à java.util.Base64 selon les drapeaux. */
    private fun mockAndroidBase64() {
        mockkStatic(Base64::class)
        every { Base64.encodeToString(any(), any()) } answers {
            val urlSafe = secondArg<Int>() and Base64.URL_SAFE != 0
            (if (urlSafe) java.util.Base64.getUrlEncoder() else java.util.Base64.getEncoder())
                .encodeToString(firstArg<ByteArray>())
        }
        every { Base64.decode(any<String>(), any()) } answers {
            val urlSafe = secondArg<Int>() and Base64.URL_SAFE != 0
            (if (urlSafe) java.util.Base64.getUrlDecoder() else java.util.Base64.getDecoder())
                .decode(firstArg<String>())
        }
    }

    @Before
    fun setUp() {
        mockAndroidBase64()
        securityRepository = mockk()
        catalogRepository = mockk(relaxed = true)
        every { catalogRepository.getActiveEntriesFlow() } returns flowOf(listOf(entry))
        coEvery { catalogRepository.insertOwnerEntry(any()) } returns Result.success(Unit)
        coEvery { securityRepository.exportEncryptionKeys() } answers {
            Result.success(EncryptionKeyMaterial(encPriv.copyOf(), encPub.copyOf()))
        }
        coEvery { securityRepository.importEncryptionKeys(any()) } returns Result.success(Unit)

        export = ExportIdentityUseCase(securityRepository, catalogRepository)
        import = ImportIdentityUseCase(securityRepository, catalogRepository)
    }

    @After
    fun tearDown() = unmockkStatic(Base64::class)

    private fun captureImportedKeys(): io.mockk.CapturingSlot<EncryptionKeyMaterial> {
        val keys = slot<EncryptionKeyMaterial>()
        coEvery { securityRepository.importEncryptionKeys(capture(keys)) } answers {
            // copie : l'appelant efface la clé privée après l'import
            val m = keys.captured
            keys.captured = EncryptionKeyMaterial(m.privateKeyPkcs8.copyOf(), m.publicKeyX509.copyOf())
            Result.success(Unit)
        }
        return keys
    }

    @Test
    fun `le code exporté est scellé et ne contient plus la clé privée`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        assertTrue(code.startsWith(RecoveryCodeCipher.PREFIX))
        val raw = java.util.Base64.getUrlDecoder().decode(code.removePrefix(RecoveryCodeCipher.PREFIX))
        val privB64 = java.util.Base64.getEncoder().encodeToString(encPriv)
        assertFalse(String(raw, Charsets.ISO_8859_1).contains(privB64))
    }

    @Test
    fun `aller-retour - mêmes clés de chiffrement et catalogue restauré`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val keys = captureImportedKeys()

        val r = import(code, pass.copyOf()).getOrThrow()

        assertArrayEquals(encPriv, keys.captured.privateKeyPkcs8)
        assertArrayEquals(encPub, keys.captured.publicKeyX509)
        assertEquals(1, r.restoredCatalogEntries)
        coVerify(exactly = 1) { catalogRepository.insertOwnerEntry(entry) }
    }

    @Test
    fun `l export n efface pas la clé privée détenue par le dépôt avant usage`() = runTest {
        // La clé renvoyée par le dépôt est effacée après encodage : un second export doit encore
        // obtenir la vraie clé (le dépôt en renvoie une copie à chaque appel).
        val a = export(pass.copyOf()).getOrThrow()
        val b = export(pass.copyOf()).getOrThrow()
        val keys = captureImportedKeys()
        import(b, pass.copyOf()).getOrThrow()
        assertArrayEquals(encPriv, keys.captured.privateKeyPkcs8)
        assertFalse("sel et nonce aléatoires", a == b)
    }

    @Test
    fun `code scellé sans phrase - refusé avant tout import`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val r = import(code, null)
        assertTrue(r.exceptionOrNull() is PassphraseRequiredException)
        coVerify(exactly = 0) { securityRepository.importEncryptionKeys(any()) }
    }

    @Test
    fun `phrase fausse - refusée, aucune clé écrite`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val r = import(code, "une autre phrase longue".toCharArray())
        assertTrue(r.exceptionOrNull() is RecoveryCodeCipher.WrongPassphraseException)
        coVerify(exactly = 0) { securityRepository.importEncryptionKeys(any()) }
        coVerify(exactly = 0) { catalogRepository.insertOwnerEntry(any()) }
    }

    @Test
    fun `phrase trop courte - export refusé sans lire les clés`() = runTest {
        val r = export("court".toCharArray())
        assertTrue(r.exceptionOrNull() is RecoveryCodeCipher.WeakPassphraseException)
        coVerify(exactly = 0) { securityRepository.exportEncryptionKeys() }
    }

    @Test
    fun `clés refusées par le dépôt (paire incohérente) - échec, catalogue non touché`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        coEvery { securityRepository.importEncryptionKeys(any()) } returns
            Result.failure(IllegalArgumentException("les clés ne correspondent pas"))
        val r = import(code, pass.copyOf())
        assertTrue(r.isFailure)
        coVerify(exactly = 0) { catalogRepository.insertOwnerEntry(any()) }
    }

    @Test
    fun `ancien code en clair à 5 parties - seules les clés de chiffrement sont reprises`() = runTest {
        val b = java.util.Base64.getEncoder()
        val legacy = listOf(
            "IDENTITY_PRIV", "IDENTITY_PUB", b.encodeToString(encPriv), b.encodeToString(encPub),
            Json.encodeToString(listOf(entry))
        ).joinToString("|")
        val code = java.util.Base64.getUrlEncoder().encodeToString(legacy.toByteArray())
        val keys = captureImportedKeys()

        val r = import(code).getOrThrow()

        assertArrayEquals(encPriv, keys.captured.privateKeyPkcs8)
        assertArrayEquals(encPub, keys.captured.publicKeyX509)
        assertEquals(1, r.restoredCatalogEntries)
    }

    @Test
    fun `catalogue illisible - les clés restent restaurées`() = runTest {
        val b = java.util.Base64.getEncoder()
        val legacy = "a|b|${b.encodeToString(encPriv)}|${b.encodeToString(encPub)}|pas du json"
        val code = java.util.Base64.getUrlEncoder().encodeToString(legacy.toByteArray())
        val r = import(code).getOrThrow()
        assertEquals(0, r.restoredCatalogEntries)
        coVerify(exactly = 1) { securityRepository.importEncryptionKeys(any()) }
    }

    @Test
    fun `code illisible - refusé`() = runTest {
        val code = java.util.Base64.getUrlEncoder().encodeToString("pas|assez".toByteArray())
        assertTrue(import(code).isFailure)
        coVerify(exactly = 0) { securityRepository.importEncryptionKeys(any()) }
    }
}
