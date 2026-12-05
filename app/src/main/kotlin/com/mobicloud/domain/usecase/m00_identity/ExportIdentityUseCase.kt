package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.SecurityRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Code de récupération : paire de clés de chiffrement et catalogue ([RecoveryPayload]),
 * **scellés par une phrase de passe** ([RecoveryCodeCipher]). Le code obtenu (préfixe `MC2.`)
 * ne révèle rien sans la phrase.
 *
 * L'identité n'est pas exportée : elle est dans le Keystore matériel et n'en sort pas. Le
 * nouveau téléphone garde la sienne et retrouve l'accès aux fichiers par la clé de chiffrement.
 */
@Singleton
class ExportIdentityUseCase @Inject constructor(
    private val securityRepository: SecurityRepository,
    private val catalogRepository: CatalogRepository
) {
    suspend operator fun invoke(passphrase: CharArray): Result<String> {
        try {
            RecoveryCodeCipher.requireValidPassphrase(passphrase)
        } catch (e: RecoveryCodeCipher.WeakPassphraseException) {
            return Result.failure(e)
        }
        val keys = securityRepository.exportEncryptionKeys()
            .getOrElse { return Result.failure(it) }
        val entries: List<CatalogEntry> = runCatching {
            catalogRepository.getActiveEntriesFlow().first()
        }.getOrDefault(emptyList())

        val payload = RecoveryPayload.encode(keys, Json.encodeToString(entries)).toByteArray(Charsets.UTF_8)
        keys.wipe()
        return runCatching {
            val sealed = withContext(Dispatchers.Default) {
                RecoveryCodeCipher.seal(payload, passphrase)        // PBKDF2 : ~1 s, hors thread UI
            }
            RecoveryCodeCipher.PREFIX + Base64.encodeToString(sealed, Base64.URL_SAFE or Base64.NO_WRAP)
        }.also { payload.fill(0) }
    }
}
