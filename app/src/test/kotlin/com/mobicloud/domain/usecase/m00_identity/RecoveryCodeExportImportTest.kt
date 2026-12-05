package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.NodeIdentity
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.IdentityRepository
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
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * Export scellé par phrase de passe puis import (R1-3a / R2-10 : le code de récupération
 * contient les clés privées et ne doit plus circuler en clair).
 */
class RecoveryCodeExportImportTest {

    private lateinit var securityRepository: SecurityRepository
    private lateinit var identityRepository: IdentityRepository
    private lateinit var catalogRepository: CatalogRepository
    private lateinit var export: ExportIdentityUseCase
    private lateinit var import: ImportIdentityUseCase

    private val keys = "idPriv|idPub|encPriv|encPub"
    private val pass = "une phrase assez longue".toCharArray()
    private val restored = NodeIdentity("restored", byteArrayOf(1, 2, 3), 1.0f)

    private fun b64(s: String) =
        java.util.Base64.getUrlEncoder().encodeToString(s.toByteArray(Charsets.UTF_8))

    private fun unb64(s: String) =
        String(java.util.Base64.getUrlDecoder().decode(s), Charsets.UTF_8)

    @Before
    fun setUp() {
        // android.util.Base64 absent en JVM pure : délégué à java.util.Base64 (URL-safe).
        mockkStatic(Base64::class)
        every { Base64.encodeToString(any(), any()) } answers {
            java.util.Base64.getUrlEncoder().encodeToString(firstArg<ByteArray>())
        }
        every { Base64.decode(any<String>(), any()) } answers {
            java.util.Base64.getUrlDecoder().decode(firstArg<String>())
        }

        securityRepository = mockk()
        identityRepository = mockk()
        catalogRepository = mockk(relaxed = true)
        every { catalogRepository.getActiveEntriesFlow() } returns flowOf(emptyList())
        coEvery { securityRepository.exportRecoveryCode() } returns Result.success(b64(keys))
        coEvery { securityRepository.importFromRecoveryCode(any()) } returns Result.success(restored)
        coEvery { identityRepository.peekIdentity() } returns Result.success(null)
        coEvery { identityRepository.restoreIdentity(any()) } returns Result.success(Unit)

        export = ExportIdentityUseCase(securityRepository, catalogRepository)
        import = ImportIdentityUseCase(securityRepository, identityRepository, catalogRepository)
    }

    @After
    fun tearDown() = unmockkStatic(Base64::class)

    @Test
    fun `le code exporté est scellé et ne contient plus les clés`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        assertTrue(code.startsWith(RecoveryCodeCipher.PREFIX))
        val body = code.removePrefix(RecoveryCodeCipher.PREFIX)
        val raw = String(java.util.Base64.getUrlDecoder().decode(body), Charsets.ISO_8859_1)
        assertFalse("clé privée en clair dans le code", raw.contains("idPriv"))
        assertFalse(raw.contains("encPriv"))
    }

    @Test
    fun `aller-retour - l import retrouve exactement les clés exportées`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val passed = slot<String>()
        coEvery { securityRepository.importFromRecoveryCode(capture(passed)) } returns Result.success(restored)

        val r = import(code, pass.copyOf())

        assertTrue(r.exceptionOrNull()?.toString(), r.isSuccess)
        assertEquals(keys, unb64(passed.captured))
        coVerify(exactly = 1) { identityRepository.restoreIdentity(restored) }
    }

    @Test
    fun `code scellé sans phrase - refusé avant tout import`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val r = import(code, null)
        assertTrue(r.exceptionOrNull() is PassphraseRequiredException)
        coVerify(exactly = 0) { securityRepository.importFromRecoveryCode(any()) }
        coVerify(exactly = 0) { identityRepository.restoreIdentity(any()) }
    }

    @Test
    fun `phrase fausse - refusée, aucune clé écrite`() = runTest {
        val code = export(pass.copyOf()).getOrThrow()
        val r = import(code, "une autre phrase longue".toCharArray())
        assertTrue(r.exceptionOrNull() is RecoveryCodeCipher.WrongPassphraseException)
        coVerify(exactly = 0) { securityRepository.importFromRecoveryCode(any()) }
        coVerify(exactly = 0) { identityRepository.restoreIdentity(any()) }
    }

    @Test
    fun `phrase trop courte - export refusé sans lire les clés`() = runTest {
        val r = export("court".toCharArray())
        assertTrue(r.exceptionOrNull() is RecoveryCodeCipher.WeakPassphraseException)
        coVerify(exactly = 0) { securityRepository.exportRecoveryCode() }
    }

    @Test
    fun `ancien code en clair toujours accepté sans phrase`() = runTest {
        val legacy = b64("$keys|[]")
        val passed = slot<String>()
        coEvery { securityRepository.importFromRecoveryCode(capture(passed)) } returns Result.success(restored)

        val r = import(legacy)

        assertTrue(r.isSuccess)
        assertEquals(keys, unb64(passed.captured))
    }
}
